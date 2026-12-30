import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Step 3 of 3: drop the old columns and turn MealLog into MealItem."""

    dependencies = [("core", "0004_convert_food_data")]

    operations = [
        migrations.AlterModelOptions("meallog", options={"ordering": ["id"]}),
        migrations.RemoveField("meallog", "user"),
        migrations.RemoveField("meallog", "meal_type"),
        migrations.RemoveField("meallog", "date"),
        migrations.RemoveField("meallog", "servings"),
        migrations.AlterField(
            "meallog",
            "meal",
            models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE, related_name="items", to="core.meal"
            ),
        ),
        migrations.AlterField(
            "meallog",
            "food",
            models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE, related_name="meal_items", to="core.food"
            ),
        ),
        migrations.RenameModel("MealLog", "MealItem"),
        migrations.RemoveField("food", "serving"),
    ]
