from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

MEAL_TYPES = [
    ("breakfast", "Breakfast"),
    ("lunch", "Lunch"),
    ("dinner", "Dinner"),
    ("snack", "Snack"),
]


class Profile(models.Model):
    """Body stats + preferences. Everything adaptive is derived from this."""

    SEX_CHOICES = [("M", "Male"), ("F", "Female")]
    ACTIVITY_CHOICES = [
        ("sedentary", "Sedentary (little or no exercise)"),
        ("light", "Light (exercise 1-3 days/week)"),
        ("moderate", "Moderate (exercise 3-5 days/week)"),
        ("active", "Very active (exercise 6-7 days/week)"),
    ]
    GOAL_CHOICES = [
        ("lose", "Lose fat"),
        ("maintain", "Maintain weight"),
        ("gain", "Build muscle / gain weight"),
    ]
    EXPERIENCE_CHOICES = [
        ("beginner", "Beginner"),
        ("intermediate", "Intermediate"),
        ("advanced", "Advanced"),
    ]
    EQUIPMENT_CHOICES = [
        ("gym", "Full gym"),
        ("home", "Home (dumbbells + bodyweight)"),
        ("bodyweight", "Bodyweight only"),
    ]
    DIET_CHOICES = [
        ("any", "No restriction"),
        ("vegetarian", "Vegetarian"),
        ("vegan", "Vegan"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    age = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(14), MaxValueValidator(90)]
    )
    sex = models.CharField(max_length=1, choices=SEX_CHOICES, blank=True)
    height_cm = models.FloatField(
        null=True, blank=True, validators=[MinValueValidator(120), MaxValueValidator(230)]
    )
    weight_kg = models.FloatField(
        null=True, blank=True, validators=[MinValueValidator(30), MaxValueValidator(300)]
    )
    activity_level = models.CharField(max_length=12, choices=ACTIVITY_CHOICES, default="light")
    goal = models.CharField(max_length=10, choices=GOAL_CHOICES, default="maintain")
    experience = models.CharField(max_length=12, choices=EXPERIENCE_CHOICES, default="beginner")
    equipment = models.CharField(max_length=12, choices=EQUIPMENT_CHOICES, default="gym")
    diet = models.CharField(max_length=12, choices=DIET_CHOICES, default="any")
    days_per_week = models.PositiveSmallIntegerField(
        default=3, choices=[(n, f"{n} days / week") for n in range(2, 7)]
    )
    # Restrictions: comma separated injury keys, e.g. "knee,lower_back" (see exercise_rules.py).
    injuries = models.CharField(max_length=120, blank=True, default="")
    # Rest days chosen by the user: comma separated weekday numbers, Monday = 0 ... Sunday = 6 (e.g. "5,6").
    rest_days = models.CharField(max_length=20, blank=True, default="")

    # Adaptive state: how far the calorie target has been nudged from the formula.
    calorie_adjustment = models.IntegerField(default=0)
    last_adapted = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"Profile of {self.user}"

    @property
    def is_complete(self):
        return all([self.age, self.sex, self.height_cm, self.weight_kg])


class Food(models.Model):
    """One food. All nutrition values are per 100 g; serving sizes live in FoodPortion."""

    DIET_CHOICES = [
        ("vegan", "Vegan"),
        ("vegetarian", "Vegetarian"),
        ("any", "Contains meat / fish (or not classified)"),
    ]
    SOURCE_CHOICES = [
        ("global", "Built-in global foods"),
        ("bd", "Built-in Bangladeshi foods"),
        ("usda", "USDA FoodData Central (SR Legacy)"),
        ("foodnetbd", "FoodNetBD"),
        ("custom", "Added by user"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="custom_foods",
        help_text="Empty for built-in foods; set for foods a user created.",
    )
    name = models.CharField(max_length=255)
    name_bn = models.CharField("Bengali name", max_length=255, blank=True, default="")
    calories = models.FloatField(validators=[MinValueValidator(0)], help_text="kcal per 100 g")
    protein_g = models.FloatField(default=0, validators=[MinValueValidator(0)], help_text="g per 100 g")
    carbs_g = models.FloatField(default=0, validators=[MinValueValidator(0)], help_text="g per 100 g")
    fat_g = models.FloatField(default=0, validators=[MinValueValidator(0)], help_text="g per 100 g")
    category = models.CharField(max_length=100, blank=True, default="snack")
    diet = models.CharField(max_length=12, choices=DIET_CHOICES, default="any")
    meal_types = models.CharField(
        max_length=60,
        default="breakfast,lunch,dinner,snack",
        help_text="Comma separated meals this food suits.",
    )
    source = models.CharField(max_length=12, choices=SOURCE_CHOICES, default="global")
    external_id = models.CharField(
        max_length=40, blank=True, default="", help_text="Id in the original dataset (used by import_foods)."
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "external_id"],
                condition=~models.Q(external_id=""),
                name="unique_food_per_source_id",
            )
        ]

    def __str__(self):
        tag = {"bd": " [BD]", "foodnetbd": " [BD]", "custom": " [mine]"}.get(self.source, "")
        return f"{self.name}{tag} - {self.calories:g} kcal/100 g"

    def meal_list(self):
        return [m for m in self.meal_types.split(",") if m]

    @property
    def is_bangladeshi(self):
        return self.source in ("bd", "foodnetbd")

    def default_portion(self):
        """The portion shown first (uses prefetch_related('portions') when available)."""
        portions = list(self.portions.all())
        for p in portions:
            if p.is_default:
                return p
        return portions[0] if portions else None

    @property
    def serving_g(self):
        p = self.default_portion()
        return p.grams if p else 100.0

    @property
    def serving_label(self):
        p = self.default_portion()
        return p.label if p else "100 g"

    def nutrition_for(self, grams):
        """Nutrition of `grams` of this food."""
        k = grams / 100.0
        return {
            "calories": self.calories * k,
            "protein": self.protein_g * k,
            "carbs": self.carbs_g * k,
            "fat": self.fat_g * k,
        }


class FoodPortion(models.Model):
    """A named serving size for a food, e.g. '1 cup' = 158 g."""

    food = models.ForeignKey(Food, on_delete=models.CASCADE, related_name="portions")
    label = models.CharField(max_length=120)
    grams = models.FloatField(validators=[MinValueValidator(0.1)])
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "grams", "id"]

    def __str__(self):
        return f"{self.label} ({self.grams:g} g)"


class Meal(models.Model):
    """A meal the user saved: one or more foods eaten together."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="meals")
    name = models.CharField(max_length=120, blank=True)
    meal_type = models.CharField(max_length=10, choices=MEAL_TYPES, default="lunch")
    date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "created_at"]

    def __str__(self):
        return f"{self.user} - {self.title} on {self.date}"

    @property
    def title(self):
        return self.name or self.get_meal_type_display()

    def totals(self):
        items = list(self.items.all())
        return {
            "calories": int(round(sum(i.calories for i in items))),
            "protein": int(round(sum(i.protein for i in items))),
            "carbs": int(round(sum(i.carbs for i in items))),
            "fat": int(round(sum(i.fat for i in items))),
        }


class MealItem(models.Model):
    """One food inside a meal. The nutrition is stored at save time so history never changes."""

    meal = models.ForeignKey(Meal, on_delete=models.CASCADE, related_name="items")
    food = models.ForeignKey(Food, on_delete=models.CASCADE, related_name="meal_items")
    quantity = models.FloatField(default=1)
    unit_label = models.CharField(max_length=80, blank=True, default="")
    grams = models.FloatField(default=0)
    calories = models.FloatField(default=0)
    protein = models.FloatField(default=0)
    carbs = models.FloatField(default=0)
    fat = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.food.name} {self.grams:g} g"


class Exercise(models.Model):
    MUSCLE_CHOICES = [
        ("chest", "Chest"),
        ("back", "Back"),
        ("legs", "Legs"),
        ("shoulders", "Shoulders"),
        ("arms", "Arms"),
        ("core", "Core"),
        ("cardio", "Cardio"),
    ]
    EQUIPMENT_CHOICES = [
        ("bodyweight", "Bodyweight"),
        ("dumbbell", "Dumbbells"),
        ("barbell", "Barbell"),
        ("machine", "Machine"),
    ]
    DIFFICULTY_CHOICES = [
        ("beginner", "Beginner"),
        ("intermediate", "Intermediate"),
        ("advanced", "Advanced"),
    ]

    name = models.CharField(max_length=100, unique=True)
    muscle_group = models.CharField(max_length=10, choices=MUSCLE_CHOICES)
    equipment = models.CharField(max_length=12, choices=EQUIPMENT_CHOICES, default="bodyweight")
    difficulty = models.CharField(max_length=12, choices=DIFFICULTY_CHOICES, default="beginner")
    met = models.FloatField(default=4.5, help_text="Metabolic equivalent, used to estimate calories.")
    timed = models.BooleanField(default=False, help_text="'Reps' are seconds held (e.g. plank).")
    tips = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["muscle_group", "name"]

    def __str__(self):
        return self.name

    @property
    def is_cardio(self):
        return self.muscle_group == "cardio"


class WorkoutLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="workout_logs"
    )
    exercise = models.ForeignKey(Exercise, on_delete=models.CASCADE, related_name="logs")
    date = models.DateField(default=timezone.localdate)
    sets = models.PositiveSmallIntegerField(default=3, validators=[MaxValueValidator(30)])
    reps = models.PositiveSmallIntegerField(default=10, validators=[MaxValueValidator(500)])
    weight_kg = models.FloatField(default=0, validators=[MinValueValidator(0), MaxValueValidator(500)])
    duration_min = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(600)])
    notes = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.user} - {self.exercise.name} on {self.date}"

    def minutes(self):
        if self.duration_min:
            return self.duration_min
        return 0 if self.exercise.is_cardio else self.sets * 2.5

    def calories(self, weight_kg=70):
        """Estimated kcal burned: MET x 3.5 x kg / 200 per minute."""
        return self.exercise.met * 3.5 * (weight_kg or 70) / 200 * self.minutes()


class WeightEntry(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="weight_entries"
    )
    date = models.DateField(default=timezone.localdate)
    weight_kg = models.FloatField(validators=[MinValueValidator(30), MaxValueValidator(300)])

    class Meta:
        ordering = ["date"]
        unique_together = [("user", "date")]

    def __str__(self):
        return f"{self.user} {self.weight_kg:g} kg on {self.date}"


class AdaptationLog(models.Model):
    """History of the weekly check-ins that adjusted the calorie target."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="adaptations"
    )
    date = models.DateField(default=timezone.localdate)
    weekly_change_kg = models.FloatField()
    old_adjustment = models.IntegerField()
    new_adjustment = models.IntegerField()
    message = models.CharField(max_length=300)

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.user} adaptation on {self.date}"
