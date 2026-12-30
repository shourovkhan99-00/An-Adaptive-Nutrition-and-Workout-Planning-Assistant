"""
Built-in data for NutriFit.

FOODS: two small datasets that ship with the project are merged into one table
  * core/data/global_foods.csv      - globally common foods
  * core/data/bangladeshi_foods.csv - Bangladeshi foods (with Bengali names)
  The big public datasets (USDA FoodData Central SR Legacy and FoodNetBD) are loaded with
  `python manage.py import_foods` (see core/management/commands/import_foods.py).
EXERCISES: the exercise library (injury rules live in exercise_rules.py).

Everything is safe to run repeatedly (update_or_create by name).

CSV columns: values are PER SERVING and are converted to per-100 g when loaded:
  name, name_bn, serving, serving_g, calories, protein_g, carbs_g, fat_g, category, diet, meals
"""
import csv
from pathlib import Path

from .models import Exercise, Food, FoodPortion

DATA_DIR = Path(__file__).resolve().parent / "data"
SOURCE_FILES = [
    ("global", DATA_DIR / "global_foods.csv"),
    ("bd", DATA_DIR / "bangladeshi_foods.csv"),
]
BUILTIN_SOURCES = [src for src, _ in SOURCE_FILES]
MEALS = {"breakfast", "lunch", "dinner", "snack"}
CATEGORIES = {"protein", "dairy", "carb", "vegetable", "fruit", "fat", "snack", "meal"}
DIETS = {"vegan", "vegetarian", "any"}


def read_food_csv(path, source):
    """Read one CSV into clean dicts (nutrition per 100 g). Raises ValueError naming the bad row."""
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for n, r in enumerate(csv.DictReader(fh), start=2):
            name = (r.get("name") or "").strip()
            if not name:
                continue
            where = f"{Path(path).name} row {n} ({name})"
            try:
                serving_g = float(r["serving_g"])
                if serving_g <= 0:
                    raise ValueError("serving_g must be above 0")
                k = 100.0 / serving_g
                row = dict(
                    name=name,
                    name_bn=(r.get("name_bn") or "").strip(),
                    serving=(r.get("serving") or "1 serving").strip(),
                    serving_g=serving_g,
                    calories=round(float(r["calories"]) * k, 1),
                    protein_g=round(float(r.get("protein_g") or 0) * k, 1),
                    carbs_g=round(float(r.get("carbs_g") or 0) * k, 1),
                    fat_g=round(float(r.get("fat_g") or 0) * k, 1),
                    category=(r.get("category") or "snack").strip(),
                    diet=(r.get("diet") or "any").strip(),
                    meals=[m for m in (r.get("meals") or "").split("|") if m],
                    source=source,
                )
            except (KeyError, ValueError) as exc:
                raise ValueError(f"{where}: {exc}")
            if row["category"] not in CATEGORIES:
                raise ValueError(f"{where}: bad category {row['category']!r}")
            if row["diet"] not in DIETS:
                raise ValueError(f"{where}: bad diet {row['diet']!r}")
            if not row["meals"]:
                row["meals"] = sorted(MEALS)
            if not set(row["meals"]) <= MEALS:
                raise ValueError(f"{where}: bad meals {row['meals']}")
            rows.append(row)
    return rows


def merged_foods():
    """Merge the datasets. Same name (ignoring case) -> the later file (Bangladeshi) wins."""
    merged = {}
    for source, path in SOURCE_FILES:
        for row in read_food_csv(path, source):
            merged[row["name"].lower()] = row
    return list(merged.values())


# name, muscle, equipment, difficulty, MET, timed, tip
EXERCISES = [
    # chest
    ("Push-ups", "chest", "bodyweight", "beginner", 3.8, False, "Body in a straight line, chest to just above the floor."),
    ("Incline push-ups", "chest", "bodyweight", "beginner", 3.5, False, "Hands on a bench or sofa edge: an easier push-up."),
    ("Dumbbell bench press", "chest", "dumbbell", "beginner", 4.5, False, "Lower slowly, press up without locking elbows hard."),
    ("Barbell bench press", "chest", "barbell", "intermediate", 5.0, False, "Feet planted, shoulder blades pinched together."),
    ("Incline dumbbell press", "chest", "dumbbell", "intermediate", 4.5, False, "Bench at about 30 degrees to hit the upper chest."),
    ("Cable fly", "chest", "machine", "intermediate", 4.0, False, "Slight bend in elbows, squeeze at the middle."),
    ("Chest dips", "chest", "bodyweight", "advanced", 5.0, False, "Lean forward slightly and go down only as far as is comfortable."),
    # back
    ("Dumbbell row", "back", "dumbbell", "beginner", 4.5, False, "Pull the elbow to your hip, keep the back flat."),
    ("Lat pulldown", "back", "machine", "beginner", 4.0, False, "Pull the bar to the upper chest, do not lean far back."),
    ("Seated cable row", "back", "machine", "beginner", 4.0, False, "Sit tall and squeeze shoulder blades together."),
    ("Inverted row", "back", "bodyweight", "beginner", 4.0, False, "Use a sturdy table or low bar, body straight."),
    ("Barbell row", "back", "barbell", "intermediate", 5.0, False, "Hinge at the hips, pull the bar to the lower ribs."),
    ("Pull-ups", "back", "bodyweight", "advanced", 5.0, False, "Start from a full hang, chin over the bar."),
    ("Deadlift", "back", "barbell", "advanced", 6.0, False, "Bar close to the shins, push the floor away, neutral spine."),
    # legs
    ("Bodyweight squat", "legs", "bodyweight", "beginner", 4.0, False, "Sit back and down, knees track over toes."),
    ("Goblet squat", "legs", "dumbbell", "beginner", 4.5, False, "Hold one dumbbell at the chest, keep the torso upright."),
    ("Lunges", "legs", "bodyweight", "beginner", 4.0, False, "Long step, back knee hovers over the floor."),
    ("Glute bridge", "legs", "bodyweight", "beginner", 3.5, False, "Drive through the heels and squeeze at the top."),
    ("Leg press", "legs", "machine", "beginner", 5.0, False, "Do not lock the knees at the top."),
    ("Calf raises", "legs", "bodyweight", "beginner", 3.0, False, "Pause at the top, slow lowering."),
    ("Barbell back squat", "legs", "barbell", "intermediate", 6.0, False, "Brace the core, hit at least parallel depth."),
    ("Romanian deadlift", "legs", "barbell", "intermediate", 5.5, False, "Push hips back, feel the hamstring stretch."),
    ("Leg curl", "legs", "machine", "intermediate", 4.0, False, "Control the lowering phase."),
    ("Bulgarian split squat", "legs", "dumbbell", "advanced", 5.5, False, "Rear foot on a bench, most weight on the front leg."),
    # shoulders
    ("Dumbbell shoulder press", "shoulders", "dumbbell", "beginner", 4.5, False, "Press straight up, ribs down."),
    ("Lateral raises", "shoulders", "dumbbell", "beginner", 3.5, False, "Lead with the elbows, stop at shoulder height."),
    ("Pike push-ups", "shoulders", "bodyweight", "intermediate", 4.5, False, "Hips high, head moves between the hands."),
    ("Overhead press", "shoulders", "barbell", "intermediate", 5.0, False, "Squeeze glutes so the lower back stays neutral."),
    ("Face pulls", "shoulders", "machine", "intermediate", 3.5, False, "Pull to the face, elbows high, good for posture."),
    ("Arnold press", "shoulders", "dumbbell", "advanced", 5.0, False, "Rotate the palms as you press."),
    # arms
    ("Biceps curl", "arms", "dumbbell", "beginner", 3.5, False, "Keep elbows pinned to your sides."),
    ("Hammer curl", "arms", "dumbbell", "beginner", 3.5, False, "Neutral grip, no swinging."),
    ("Bench dips", "arms", "bodyweight", "beginner", 3.8, False, "Hands on a bench, keep your back close to it."),
    ("Triceps pushdown", "arms", "machine", "beginner", 3.5, False, "Elbows fixed, fully straighten at the bottom."),
    ("Close-grip push-ups", "arms", "bodyweight", "intermediate", 4.0, False, "Hands under the chest, elbows brush the ribs."),
    ("Barbell curl", "arms", "barbell", "intermediate", 4.0, False, "Control the weight down, no leaning back."),
    ("Skull crushers", "arms", "barbell", "intermediate", 4.0, False, "Lower toward the forehead, elbows pointing up."),
    # core
    ("Plank", "core", "bodyweight", "beginner", 3.0, True, "Reps = seconds held. Straight line from head to heels."),
    ("Crunches", "core", "bodyweight", "beginner", 3.0, False, "Lift the shoulder blades only, do not pull on the neck."),
    ("Dead bug", "core", "bodyweight", "beginner", 3.0, False, "Keep the lower back pressed into the floor."),
    ("Russian twists", "core", "bodyweight", "beginner", 3.5, False, "Rotate from the ribcage, feet lifted if you can."),
    ("Leg raises", "core", "bodyweight", "intermediate", 3.5, False, "Lower slowly without arching the back."),
    ("Mountain climbers", "core", "bodyweight", "intermediate", 6.0, False, "Reps = total steps. Hips level, fast feet."),
    ("Hanging leg raises", "core", "bodyweight", "advanced", 4.0, False, "Avoid swinging, lift with the abs."),
    # cardio
    ("Brisk walking", "cardio", "bodyweight", "beginner", 3.8, False, "Pace where you can talk but not sing."),
    ("Jogging", "cardio", "bodyweight", "beginner", 7.0, False, "Easy conversational pace."),
    ("Cycling", "cardio", "machine", "beginner", 7.5, False, "Steady moderate effort."),
    ("Stair climbing", "cardio", "bodyweight", "beginner", 8.0, False, "Use the full foot, keep a steady rhythm."),
    ("Swimming", "cardio", "bodyweight", "intermediate", 8.0, False, "Easy continuous laps."),
    ("Rowing machine", "cardio", "machine", "intermediate", 7.0, False, "Legs, then back, then arms."),
    ("Jump rope", "cardio", "bodyweight", "intermediate", 11.0, False, "Small hops, wrists do the turning."),
    ("HIIT intervals", "cardio", "bodyweight", "advanced", 10.0, False, "30 s hard, 30 s easy, repeat."),
    # added for injury-friendly plans
    ("Machine chest press", "chest", "machine", "beginner", 4.0, False, "Handles at mid-chest height, press smoothly."),
    ("Pec deck fly", "chest", "machine", "beginner", 3.5, False, "Elbows slightly bent, squeeze in the middle."),
    ("Chest-supported machine row", "back", "machine", "beginner", 4.0, False, "Chest on the pad so the lower back stays relaxed."),
    ("Superman hold", "back", "bodyweight", "beginner", 3.0, True, "Reps = seconds. Lift arms and legs a little, look at the floor."),
    ("Hip thrust", "legs", "bodyweight", "beginner", 4.0, False, "Upper back on a bench, drive the hips up, squeeze the glutes."),
    ("Side-lying leg raise", "legs", "bodyweight", "beginner", 3.0, False, "Lie on your side, lift the top leg slowly, no swinging."),
    ("Seated calf raise", "legs", "machine", "beginner", 3.0, False, "Pause at the top, lower slowly."),
    ("Seated leg extension", "legs", "machine", "beginner", 3.5, False, "Straighten the knee smoothly, do not slam the weight."),
    ("Lying straight-leg raise", "legs", "bodyweight", "beginner", 3.0, False, "Lie on your back, lift one straight leg to knee height."),
    ("Front raise", "shoulders", "dumbbell", "beginner", 3.5, False, "Lift to eye level with light weights."),
    ("Dumbbell shrugs", "shoulders", "dumbbell", "beginner", 3.5, False, "Lift shoulders straight up, no rolling."),
    ("Wrist curl", "arms", "dumbbell", "beginner", 3.0, False, "Forearm on your thigh, curl the weight with the wrist only."),
    ("Bird dog", "core", "bodyweight", "beginner", 3.0, False, "On all fours, extend opposite arm and leg, keep the hips level."),
    ("Pallof press", "core", "machine", "beginner", 3.0, False, "Press the handle away from the chest and resist the twist."),
]


def seed_foods():
    rows = merged_foods()
    for row in rows:
        food, _ = Food.objects.update_or_create(
            owner=None,
            name=row["name"],
            source=row["source"],
            defaults=dict(
                name_bn=row["name_bn"],
                calories=row["calories"],
                protein_g=row["protein_g"],
                carbs_g=row["carbs_g"],
                fat_g=row["fat_g"],
                category=row["category"],
                diet=row["diet"],
                meal_types=",".join(row["meals"]),
            ),
        )
        food.portions.all().delete()
        FoodPortion.objects.create(food=food, label=row["serving"], grams=row["serving_g"], is_default=True)

    # Remove built-in foods that are no longer in the CSV files (keep any that are in someone's history).
    keep = {r["name"] for r in rows}
    stale = Food.objects.filter(owner__isnull=True, source__in=BUILTIN_SOURCES).exclude(name__in=keep)
    stale.filter(meal_items__isnull=True).delete()


def seed_exercises():
    for name, muscle, equip, diff, met, timed, tip in EXERCISES:
        Exercise.objects.update_or_create(
            name=name,
            defaults=dict(
                muscle_group=muscle, equipment=equip, difficulty=diff, met=met, timed=timed, tips=tip
            ),
        )


def seed():
    seed_foods()
    seed_exercises()


def seed_builtin():
    """Refresh the built-in foods and exercises. Runs after every `migrate`.

    It only touches the built-in datasets (sources "global" and "bd") and the exercise library.
    Foods you import (USDA, FoodNetBD) and foods users add are never changed here.
    """
    seed_foods()
    seed_exercises()
