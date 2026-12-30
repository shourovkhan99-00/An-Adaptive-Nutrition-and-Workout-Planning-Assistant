from django.contrib import admin

from .models import (
    AdaptationLog,
    Exercise,
    Food,
    FoodPortion,
    Meal,
    MealItem,
    Profile,
    WeightEntry,
    WorkoutLog,
)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "goal", "weight_kg", "calorie_adjustment", "last_adapted")


class FoodPortionInline(admin.TabularInline):
    model = FoodPortion
    extra = 0


@admin.register(Food)
class FoodAdmin(admin.ModelAdmin):
    list_display = ("name", "name_bn", "calories", "protein_g", "carbs_g", "fat_g", "source", "diet", "owner")
    list_filter = ("source", "diet")
    search_fields = ("name", "name_bn")
    inlines = [FoodPortionInline]


class MealItemInline(admin.TabularInline):
    model = MealItem
    extra = 0


@admin.register(Meal)
class MealAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "meal_type", "date")
    list_filter = ("meal_type",)
    inlines = [MealItemInline]


@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ("name", "muscle_group", "equipment", "difficulty")
    list_filter = ("muscle_group", "equipment", "difficulty")
    search_fields = ("name",)


admin.site.register(WorkoutLog)
admin.site.register(WeightEntry)
admin.site.register(AdaptationLog)
