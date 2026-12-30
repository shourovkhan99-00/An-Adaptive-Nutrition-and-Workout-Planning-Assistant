import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

MEAL_TYPES = [("breakfast", "Breakfast"), ("lunch", "Lunch"), ("dinner", "Dinner"), ("snack", "Snack")]


class Migration(migrations.Migration):
    """Step 1 of 3: add the new columns and tables (nothing is removed yet)."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("core", "0002_injuries_and_food_source"),
    ]

    operations = [
        # ---- Food: per-100 g values, Bengali name, source ids -------------------------------
        migrations.AlterField("food", "name", models.CharField(max_length=255)),
        migrations.AddField(
            "food",
            "name_bn",
            models.CharField(blank=True, default="", max_length=255, verbose_name="Bengali name"),
        ),
        migrations.AlterField("food", "category", models.CharField(blank=True, default="snack", max_length=100)),
        migrations.AlterField(
            "food",
            "diet",
            models.CharField(
                choices=[
                    ("vegan", "Vegan"),
                    ("vegetarian", "Vegetarian"),
                    ("any", "Contains meat / fish (or not classified)"),
                ],
                default="any",
                max_length=12,
            ),
        ),
        migrations.AlterField(
            "food",
            "source",
            models.CharField(
                choices=[
                    ("global", "Built-in global foods"),
                    ("bd", "Built-in Bangladeshi foods"),
                    ("usda", "USDA FoodData Central (SR Legacy)"),
                    ("foodnetbd", "FoodNetBD"),
                    ("custom", "Added by user"),
                ],
                default="global",
                max_length=12,
            ),
        ),
        migrations.AddField(
            "food",
            "external_id",
            models.CharField(
                blank=True,
                default="",
                help_text="Id in the original dataset (used by import_foods).",
                max_length=40,
            ),
        ),
        migrations.AlterField(
            "food",
            "calories",
            models.FloatField(help_text="kcal per 100 g", validators=[django.core.validators.MinValueValidator(0)]),
        ),
        migrations.AlterField(
            "food",
            "protein_g",
            models.FloatField(
                default=0, help_text="g per 100 g", validators=[django.core.validators.MinValueValidator(0)]
            ),
        ),
        migrations.AlterField(
            "food",
            "carbs_g",
            models.FloatField(
                default=0, help_text="g per 100 g", validators=[django.core.validators.MinValueValidator(0)]
            ),
        ),
        migrations.AlterField(
            "food",
            "fat_g",
            models.FloatField(
                default=0, help_text="g per 100 g", validators=[django.core.validators.MinValueValidator(0)]
            ),
        ),
        migrations.AddConstraint(
            "food",
            models.UniqueConstraint(
                condition=models.Q(("external_id", ""), _negated=True),
                fields=("source", "external_id"),
                name="unique_food_per_source_id",
            ),
        ),
        # ---- new tables ---------------------------------------------------------------------
        migrations.CreateModel(
            name="FoodPortion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("label", models.CharField(max_length=120)),
                ("grams", models.FloatField(validators=[django.core.validators.MinValueValidator(0.1)])),
                ("is_default", models.BooleanField(default=False)),
                (
                    "food",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="portions", to="core.food"
                    ),
                ),
            ],
            options={"ordering": ["-is_default", "grams", "id"]},
        ),
        migrations.CreateModel(
            name="Meal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(blank=True, max_length=120)),
                ("meal_type", models.CharField(choices=MEAL_TYPES, default="lunch", max_length=10)),
                ("date", models.DateField(default=django.utils.timezone.localdate)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="meals",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": ["-date", "created_at"]},
        ),
        # ---- old MealLog rows get the columns the new MealItem needs ------------------------
        migrations.AddField(
            "meallog",
            "meal",
            models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="items",
                to="core.meal",
            ),
        ),
        migrations.AddField("meallog", "quantity", models.FloatField(default=1)),
        migrations.AddField("meallog", "unit_label", models.CharField(blank=True, default="", max_length=80)),
        migrations.AddField("meallog", "grams", models.FloatField(default=0)),
        migrations.AddField("meallog", "calories", models.FloatField(default=0)),
        migrations.AddField("meallog", "protein", models.FloatField(default=0)),
        migrations.AddField("meallog", "carbs", models.FloatField(default=0)),
        migrations.AddField("meallog", "fat", models.FloatField(default=0)),
    ]
