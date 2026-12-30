"""
Food search and meal building.

The browser shows live totals while you build a meal, but those numbers are only a preview.
When you press "Save meal" the browser sends just WHICH foods, HOW MUCH and in WHICH unit.
`build_meal()` below re-reads every food from the database, converts the amount to grams and
recomputes calories, protein, carbs and fat. Those server-side numbers are what get saved.
"""
import math
from datetime import date as date_type

from django.db import transaction
from django.db.models import Case, IntegerField, Q, Value, When
from django.db.models.functions import Length
from django.utils import timezone
from django.utils.dateparse import parse_date

from . import adaptive
from .models import MEAL_TYPES, Food, Meal, MealItem

SEARCH_LIMIT = 25
MAX_TERMS = 6
MAX_ITEMS = 30
MAX_GRAMS = 5000.0
MAX_SERVINGS = 50.0
BANGLADESHI_SOURCES = ("bd", "foodnetbd")
MEAL_TYPE_KEYS = [k for k, _ in MEAL_TYPES]


class MealError(ValueError):
    """A problem with the submitted meal; the message is shown to the user."""


# --------------------------------------------------------------------------
# search
# --------------------------------------------------------------------------
def search_foods(user, query, diet="any", limit=SEARCH_LIMIT):
    """Find foods by English or Bengali name. Returns (foods, total_matches).

    Every word must appear in the English or Bengali name. Bangladeshi foods come first,
    then foods that start with the first word, then shorter names.
    """
    terms = (query or "").split()[:MAX_TERMS]
    if not terms:
        return [], 0
    qs = adaptive.foods_for(user, diet)
    for term in terms:
        qs = qs.filter(Q(name__icontains=term) | Q(name_bn__icontains=term))
    total = qs.count()
    qs = qs.annotate(
        source_rank=Case(
            When(source__in=BANGLADESHI_SOURCES, then=Value(0)),
            When(source="custom", then=Value(1)),
            When(source="global", then=Value(2)),
            default=Value(3),
            output_field=IntegerField(),
        ),
        starts_rank=Case(
            When(Q(name__istartswith=terms[0]) | Q(name_bn__istartswith=terms[0]), then=Value(0)),
            default=Value(1),
            output_field=IntegerField(),
        ),
        name_len=Length("name"),
    ).order_by("source_rank", "starts_rank", "name_len", "name")
    return list(qs[:limit]), total


def serialize_food(food):
    portions = list(food.portions.all())
    default = food.default_portion()
    return {
        "id": food.pk,
        "name": food.name,
        "name_bn": food.name_bn,
        "bangladeshi": food.is_bangladeshi,
        "source": food.source,
        "category": food.category,
        "calories": round(food.calories, 1),
        "protein": round(food.protein_g, 1),
        "carbs": round(food.carbs_g, 1),
        "fat": round(food.fat_g, 1),
        "portions": [{"id": p.pk, "label": p.label, "grams": p.grams} for p in portions],
        "default_portion": default.pk if default else None,
    }


# --------------------------------------------------------------------------
# building and saving a meal
# --------------------------------------------------------------------------
def _number(value, what):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise MealError(f"{what} must be a number.")
    if not math.isfinite(number) or number <= 0:
        raise MealError(f"{what} must be more than 0.")
    return number


def build_meal(user, payload):
    """Validate a submitted meal and recompute all nutrition on the server.

    Returns a dict: name, meal_type, date, items (list of dicts) and totals.
    Raises MealError with a readable message for anything wrong.
    """
    if not isinstance(payload, dict):
        raise MealError("The meal could not be read. Please try again.")

    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise MealError("Add at least one food to your meal.")
    if len(raw_items) > MAX_ITEMS:
        raise MealError(f"A meal can have at most {MAX_ITEMS} foods.")

    meal_type = payload.get("meal_type") or "lunch"
    if meal_type not in MEAL_TYPE_KEYS:
        raise MealError("Choose a valid meal type.")

    day = timezone.localdate()
    if payload.get("date"):
        try:
            day = parse_date(str(payload["date"]))
        except ValueError:
            day = None
        if not isinstance(day, date_type):
            raise MealError("The date is not valid.")
        if day > timezone.localdate():
            raise MealError("The date cannot be in the future.")

    name = str(payload.get("name") or "").strip()[:120]

    # Load every food in one query. Only built-in foods and the user's own foods are allowed.
    try:
        ids = {int(i["food"]) for i in raw_items}
    except (TypeError, ValueError, KeyError):
        raise MealError("One of the foods could not be read. Please remove it and add it again.")
    foods = {
        f.pk: f
        for f in Food.objects.filter(pk__in=ids)
        .filter(Q(owner__isnull=True) | Q(owner=user))
        .prefetch_related("portions")
    }

    items = []
    for n, raw in enumerate(raw_items, start=1):
        food = foods.get(int(raw["food"]))
        if food is None:
            raise MealError(f"Food #{n} is no longer available. Please remove it and search again.")
        quantity = _number(raw.get("quantity"), f"The amount for {food.name}")
        unit = str(raw.get("unit", "g"))
        if unit == "g":
            grams, label = quantity, "g"
            if grams > MAX_GRAMS:
                raise MealError(f"{food.name}: the amount is too large (maximum {MAX_GRAMS:g} g).")
        else:
            portion = next((p for p in food.portions.all() if str(p.pk) == unit), None)
            if portion is None:
                raise MealError(f"{food.name}: the chosen serving size is not valid.")
            if quantity > MAX_SERVINGS:
                raise MealError(f"{food.name}: too many servings (maximum {MAX_SERVINGS:g}).")
            grams, label = quantity * portion.grams, portion.label
            if grams > MAX_GRAMS:
                raise MealError(f"{food.name}: the amount is too large (maximum {MAX_GRAMS:g} g).")
        nutrition = food.nutrition_for(grams)
        items.append(
            {
                "food": food,
                "quantity": round(quantity, 2),
                "unit_label": label,
                "grams": round(grams, 1),
                "calories": round(nutrition["calories"], 1),
                "protein": round(nutrition["protein"], 1),
                "carbs": round(nutrition["carbs"], 1),
                "fat": round(nutrition["fat"], 1),
            }
        )

    totals = {k: round(sum(i[k] for i in items), 1) for k in ("calories", "protein", "carbs", "fat")}
    return {"name": name, "meal_type": meal_type, "date": day, "items": items, "totals": totals}


@transaction.atomic
def save_meal(user, payload):
    """Validate, recompute and store a meal. Returns (meal, totals)."""
    data = build_meal(user, payload)
    meal = Meal.objects.create(user=user, name=data["name"], meal_type=data["meal_type"], date=data["date"])
    MealItem.objects.bulk_create(
        [
            MealItem(
                meal=meal,
                food=i["food"],
                quantity=i["quantity"],
                unit_label=i["unit_label"],
                grams=i["grams"],
                calories=i["calories"],
                protein=i["protein"],
                carbs=i["carbs"],
                fat=i["fat"],
            )
            for i in data["items"]
        ]
    )
    return meal, data["totals"]


def default_meal_type(now=None):
    hour = (now or timezone.localtime()).hour
    if hour < 11:
        return "breakfast"
    if hour < 16:
        return "lunch"
    if hour < 21:
        return "dinner"
    return "snack"
