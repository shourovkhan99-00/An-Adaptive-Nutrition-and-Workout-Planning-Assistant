"""
Loaders for the two big public food datasets.

* USDA FoodData Central, SR Legacy (about 7,400 foods, CSV download)
    https://fdc.nal.usda.gov/download-datasets  ->  "SR Legacy" -> CSV
  Point the command at the unzipped folder or at the .zip itself.

* FoodNetBD (Bangladeshi foods with Bengali names), supplied as a CSV file.
  The column names are matched flexibly (see FOODNETBD_COLUMNS). All nutrient values are read
  as "per 100 g", which is how food composition tables are normally published.

Both importers are idempotent: running them again updates the same foods instead of adding copies.
"""
import csv
import hashlib
import io
import re
import zipfile
from pathlib import Path

from django.db import transaction

from .models import Food, FoodPortion

# USDA nutrient ids (stable across FoodData Central releases)
N_ENERGY_KCAL, N_PROTEIN, N_FAT, N_CARBS = "1008", "1003", "1004", "1005"
N_ENERGY_ATWATER = ("2047", "2048")       # used only when 1008 is missing
MAX_PORTIONS = 8


class ImportErrorMessage(Exception):
    """A problem with the input files, with a message that tells the user what to fix."""


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def to_float(value, default=0.0):
    """Tolerant number parser: '12.5', '12,5', ' 3 ', 'tr', '-', '' -> float."""
    if value is None:
        return default
    text = str(value).strip().replace(",", ".")
    try:
        number = float(text)
    except ValueError:
        return default
    return number if number >= 0 else default


def infer_diet(category):
    """Best-effort diet class from a food group name. Unknown -> 'any' (hidden from vegetarians)."""
    c = (category or "").lower()
    meat_words = (
        "meat", "poultry", "beef", "pork", "lamb", "veal", "game", "fish", "shellfish", "finfish", "seafood",
        "prawn", "shrimp", "sausage", "chicken", "mutton", "fat", "oil", "soup", "sauce", "gravy", "fast food",
        "restaurant", "meals", "entree", "baby", "american indian", "dish", "curry", "biryani", "mixed",
    )
    vegetarian_words = ("dairy", "egg", "milk", "baked", "sweet", "snack", "beverage", "breakfast cereal",
                        "confection", "dessert", "bread", "sugar")
    vegan_words = ("fruit", "vegetable", "legume", "pulse", "cereal", "grain", "pasta", "nut", "seed",
                   "spice", "herb", "root", "tuber", "leafy")
    if any(w in c for w in meat_words):
        return "any"
    if any(w in c for w in vegetarian_words):
        return "vegetarian"
    if any(w in c for w in vegan_words):
        return "vegan"
    return "any"


def _open_source(path):
    """Return a function open_csv(filename) for a folder or a .zip of CSV files."""
    path = Path(path)
    if path.is_dir():
        def open_csv(name, required=True):
            candidates = [path / name] + list(path.rglob(name))
            for c in candidates:
                if c.is_file():
                    return csv.DictReader(open(c, newline="", encoding="utf-8-sig"))
            if required:
                raise ImportErrorMessage(f"{name} was not found in {path}")
            return None
        return open_csv
    if path.is_file() and path.suffix.lower() == ".zip":
        archive = zipfile.ZipFile(path)
        names = {Path(n).name: n for n in archive.namelist() if n.lower().endswith(".csv")}

        def open_csv(name, required=True):
            if name not in names:
                if required:
                    raise ImportErrorMessage(f"{name} was not found inside {path.name}")
                return None
            return csv.DictReader(io.TextIOWrapper(archive.open(names[name]), encoding="utf-8-sig", newline=""))
        return open_csv
    raise ImportErrorMessage(f"{path} is not a folder or a .zip file.")


# --------------------------------------------------------------------------
# USDA FoodData Central: SR Legacy
# --------------------------------------------------------------------------
def import_usda(path, limit=None):
    """Import USDA SR Legacy foods. Returns (foods_imported, portions_imported)."""
    open_csv = _open_source(path)

    categories = {}
    reader = open_csv("food_category.csv", required=False)
    if reader is not None:
        for row in reader:
            text = (row.get("description") or "").strip()
            categories[(row.get("id") or "").strip()] = text
            categories.setdefault((row.get("code") or "").strip(), text)

    units = {}
    reader = open_csv("measure_unit.csv", required=False)
    if reader is not None:
        units = {(r.get("id") or "").strip(): (r.get("name") or "").strip() for r in reader}

    wanted = {N_ENERGY_KCAL, N_PROTEIN, N_FAT, N_CARBS, *N_ENERGY_ATWATER}
    nutrients = {}
    for row in open_csv("food_nutrient.csv"):
        nid = (row.get("nutrient_id") or "").strip()
        if nid in wanted:
            nutrients.setdefault((row.get("fdc_id") or "").strip(), {})[nid] = to_float(row.get("amount"))

    portions = {}
    reader = open_csv("food_portion.csv", required=False)
    if reader is not None:
        for row in reader:
            grams = to_float(row.get("gram_weight"))
            if grams <= 0:
                continue
            amount = to_float(row.get("amount"), 1.0) or 1.0
            text = (row.get("modifier") or row.get("portion_description") or "").strip()
            if not text:
                unit = units.get((row.get("measure_unit_id") or "").strip(), "")
                text = "" if unit.lower() in ("", "undetermined") else unit
            label = f"{amount:g} {text}".strip() if text else f"{amount:g} serving"
            seq = int(to_float(row.get("seq_num"), 999))
            portions.setdefault((row.get("fdc_id") or "").strip(), []).append((seq, label[:120], grams))

    foods = 0
    portion_count = 0
    with transaction.atomic():
        for row in open_csv("food.csv"):
            data_type = (row.get("data_type") or "sr_legacy_food").strip()
            if data_type != "sr_legacy_food":
                continue
            fdc_id = (row.get("fdc_id") or "").strip()
            name = (row.get("description") or "").strip()
            n = nutrients.get(fdc_id)
            if not fdc_id or not name or not n:
                continue
            kcal = n.get(N_ENERGY_KCAL) or next((n[k] for k in N_ENERGY_ATWATER if n.get(k)), None)
            protein, fat, carbs = n.get(N_PROTEIN, 0.0), n.get(N_FAT, 0.0), n.get(N_CARBS, 0.0)
            if kcal is None:
                kcal = protein * 4 + carbs * 4 + fat * 9
            category = categories.get((row.get("food_category_id") or "").strip(), "")
            food, _ = Food.objects.update_or_create(
                source="usda",
                external_id=fdc_id,
                defaults=dict(
                    owner=None,
                    name=name[:255],
                    calories=round(kcal, 1),
                    protein_g=round(protein, 1),
                    carbs_g=round(carbs, 1),
                    fat_g=round(fat, 1),
                    category=(category or "USDA")[:100],
                    diet=infer_diet(category),
                ),
            )
            food.portions.all().delete()
            seen = set()
            chosen = []
            for _, label, grams in sorted(portions.get(fdc_id, [])):
                if label not in seen:
                    seen.add(label)
                    chosen.append((label, grams))
            for i, (label, grams) in enumerate(chosen[:MAX_PORTIONS]):
                FoodPortion.objects.create(food=food, label=label, grams=grams, is_default=(i == 0))
                portion_count += 1
            foods += 1
            if limit and foods >= limit:
                break
    if foods == 0:
        raise ImportErrorMessage(
            "No SR Legacy foods were found. Check that you downloaded the SR Legacy CSV files "
            "(food.csv, food_nutrient.csv, ...)."
        )
    return foods, portion_count


# --------------------------------------------------------------------------
# FoodNetBD (CSV)
# --------------------------------------------------------------------------
def _norm(header):
    return re.sub(r"[^a-z0-9ঀ-৿]", "", (header or "").lower())


FOODNETBD_COLUMNS = {
    "name": ["name", "foodname", "englishname", "nameen", "nameenglish", "food", "fooditem", "item", "description"],
    "name_bn": ["bengaliname", "banglaname", "namebn", "namebangla", "namebengali", "bnname", "bangla", "bengali", "banglafoodname"],
    "calories": ["energykcal", "calories", "calorie", "kcal", "energy", "energykcalper100g", "energyinkcal"],
    "protein": ["protein", "proteing", "proteinper100g", "proteinsg"],
    "carbs": ["carbohydrate", "carbohydrates", "carbs", "carb", "carbohydrateg", "cho", "carbohydratebydifference"],
    "fat": ["fat", "totalfat", "fatg", "lipid", "fats", "totallipid"],
    "category": ["category", "foodgroup", "group", "foodcategory", "type"],
    "id": ["id", "foodid", "code", "foodcode", "serial", "sl", "slno"],
}


def _read_rows(path):
    path = Path(path)
    if not path.is_file():
        raise ImportErrorMessage(f"{path} was not found.")
    if path.suffix.lower() in (".xlsx", ".xls"):
        raise ImportErrorMessage(
            "Please save the FoodNetBD file as CSV (in Excel: File > Save As > CSV UTF-8) and run the command again."
        )
    text = path.read_text(encoding="utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return csv.DictReader(io.StringIO(text), dialect=dialect)


def import_foodnetbd(path, limit=None):
    """Import a FoodNetBD CSV. Returns the number of foods imported."""
    reader = _read_rows(path)
    headers = reader.fieldnames or []
    lookup = {}
    for field, aliases in FOODNETBD_COLUMNS.items():
        for header in headers:
            if _norm(header) in aliases and field not in lookup:
                lookup[field] = header
    missing = [f for f in ("name", "calories") if f not in lookup]
    if missing:
        raise ImportErrorMessage(
            "Could not find the column(s) for: " + ", ".join(missing) + ". The file's columns are: "
            + ", ".join(headers)
            + ". Rename them (for example 'name' and 'energy_kcal') or add the name to FOODNETBD_COLUMNS in core/importers.py."
        )

    def get(row, field):
        return row.get(lookup[field]) if field in lookup else None

    count = 0
    with transaction.atomic():
        for n, row in enumerate(reader, start=2):
            name = (get(row, "name") or "").strip()
            if not name:
                continue
            ident = (get(row, "id") or "").strip() or hashlib.md5(name.lower().encode("utf-8")).hexdigest()[:12]
            category = (get(row, "category") or "").strip()
            Food.objects.update_or_create(
                source="foodnetbd",
                external_id=ident[:40],
                defaults=dict(
                    owner=None,
                    name=name[:255],
                    name_bn=(get(row, "name_bn") or "").strip()[:255],
                    calories=round(to_float(get(row, "calories")), 1),
                    protein_g=round(to_float(get(row, "protein")), 1),
                    carbs_g=round(to_float(get(row, "carbs")), 1),
                    fat_g=round(to_float(get(row, "fat")), 1),
                    category=(category or "FoodNetBD")[:100],
                    diet=infer_diet(category),
                ),
            )
            count += 1
            if limit and count >= limit:
                break
    if count == 0:
        raise ImportErrorMessage("The file has no food rows.")
    return count
