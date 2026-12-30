"""
Step 2 of 3: convert existing data to the new design.

* Food values were "per serving"; they become "per 100 g" and the old serving text
  becomes the food's default FoodPortion (grams read from text such as "1 cup (158 g)",
  or 100 g when the text has no weight, which keeps the numbers unchanged).
* Every old MealLog row (one food) is attached to a Meal (one per user, date and meal type)
  and gets its grams and a saved copy of the nutrition it had.
"""
import re

from django.db import migrations

GRAMS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:g|ml)\b", re.IGNORECASE)


def grams_from_text(text):
    found = GRAMS_RE.findall(text or "")
    if found:
        value = float(found[0])
        if value > 0:
            return value
    return 100.0


def forwards(apps, schema_editor):
    Food = apps.get_model("core", "Food")
    FoodPortion = apps.get_model("core", "FoodPortion")
    Meal = apps.get_model("core", "Meal")
    MealLog = apps.get_model("core", "MealLog")

    serving_g = {f.pk: grams_from_text(f.serving) for f in Food.objects.all()}

    # 1) logs first, while the food values are still "per serving"
    meals = {}
    for log in MealLog.objects.select_related("food").order_by("id"):
        food = log.food
        key = (log.user_id, log.date, log.meal_type)
        if key not in meals:
            meals[key] = Meal.objects.create(user_id=log.user_id, meal_type=log.meal_type, date=log.date, name="")
        log.meal = meals[key]
        log.quantity = log.servings
        log.unit_label = food.serving or "serving"
        log.grams = round(log.servings * serving_g[food.pk], 2)
        log.calories = food.calories * log.servings
        log.protein = food.protein_g * log.servings
        log.carbs = food.carbs_g * log.servings
        log.fat = food.fat_g * log.servings
        log.save()

    # 2) then the foods themselves
    for food in Food.objects.all():
        g = serving_g[food.pk]
        factor = 100.0 / g
        FoodPortion.objects.create(food=food, label=(food.serving or "1 serving"), grams=g, is_default=True)
        food.calories = round(food.calories * factor, 1)
        food.protein_g = round(food.protein_g * factor, 1)
        food.carbs_g = round(food.carbs_g * factor, 1)
        food.fat_g = round(food.fat_g * factor, 1)
        food.save()


class Migration(migrations.Migration):
    dependencies = [("core", "0003_meal_builder_schema")]

    operations = [
        # Going backwards is not supported: the old per-serving numbers cannot be rebuilt exactly.
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
