from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from . import adaptive, exercise_rules
from .models import Exercise, Food, Profile, WorkoutLog

User = get_user_model()


def date_widget():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=False, help_text="Optional")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data.get("email", "")
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    injuries = forms.MultipleChoiceField(
        label="Mark your injuries, pain, or physical limitations.",
        choices=exercise_rules.INJURY_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    rest_days = forms.MultipleChoiceField(
        label="Rest days",
        choices=adaptive.WEEKDAY_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = Profile
        fields = [
            "age",
            "sex",
            "height_cm",
            "weight_kg",
            "goal",
            "experience",
            "equipment",
            "days_per_week",
        ]  # "injuries" and "rest_days" are separate multi-choice fields declared above
        labels = {
            "sex": "Sex",
            "height_cm": "Height(cm)",
            "weight_kg": "Weight(kg)",
            "goal": "Goal",
            "experience": "Fitness level",
            "equipment": "Equipment",
            "days_per_week": "Workout days per week",
        }
        widgets = {
            "height_cm": forms.NumberInput(attrs={"step": "0.1"}),
            "weight_kg": forms.NumberInput(attrs={"step": "0.1"}),
        }

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")      # no colon after the labels
        super().__init__(*args, **kwargs)
        for name in ("age", "sex", "height_cm", "weight_kg"):
            self.fields[name].required = True
        if self.instance and self.instance.pk:
            self.initial["injuries"] = exercise_rules.parse_injuries(self.instance.injuries)
            self.initial["rest_days"] = [str(d) for d in adaptive.parse_rest_days(self.instance.rest_days)]

    def clean_rest_days(self):
        days = self.cleaned_data.get("rest_days", [])
        if len(days) >= 7:
            raise forms.ValidationError("Leave at least one day free for training, or untick everything.")
        return days

    def save(self, commit=True):
        profile = super().save(commit=False)
        profile.injuries = ",".join(self.cleaned_data.get("injuries", []))
        profile.rest_days = ",".join(sorted(self.cleaned_data.get("rest_days", []), key=int))
        if commit:
            profile.save()
        return profile


class CustomFoodForm(forms.ModelForm):
    """A food the user adds themselves. Nutrition is entered per 100 g, like the built-in foods."""

    serving_label = forms.CharField(
        label="Serving name", max_length=60, initial="1 serving", required=False,
        help_text="For example: 1 bowl, 1 piece, 1 cup.",
    )
    serving_g = forms.FloatField(
        label="Serving size (g)", min_value=1, max_value=5000, required=False,
        widget=forms.NumberInput(attrs={"step": "1"}),
        help_text="How many grams one serving weighs. Leave empty to use grams only.",
    )

    class Meta:
        model = Food
        fields = ["name", "name_bn", "calories", "protein_g", "carbs_g", "fat_g", "diet"]
        labels = {
            "name": "Food name",
            "name_bn": "Bengali name (optional)",
            "calories": "Calories per 100 g (kcal)",
            "protein_g": "Protein per 100 g (g)",
            "carbs_g": "Carbs per 100 g (g)",
            "fat_g": "Fat per 100 g (g)",
            "diet": "Diet type",
        }


class ExerciseChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.get_muscle_group_display()} - {obj.name}"


class WorkoutLogForm(forms.ModelForm):
    exercise = ExerciseChoice(queryset=Exercise.objects.order_by("muscle_group", "name"))

    def __init__(self, *args, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        if profile is not None and profile.injuries:
            safe_ids = [e.pk for e in adaptive.safe_exercises(profile)]
            self.fields["exercise"].queryset = Exercise.objects.filter(pk__in=safe_ids).order_by("muscle_group", "name")

    class Meta:
        model = WorkoutLog
        fields = ["exercise", "date", "sets", "reps", "weight_kg", "duration_min", "notes"]
        labels = {
            "reps": "Reps (seconds for timed moves like plank)",
            "weight_kg": "Weight (kg, 0 for bodyweight)",
            "duration_min": "Duration (minutes, required for cardio)",
        }
        widgets = {
            "date": date_widget(),
            "weight_kg": forms.NumberInput(attrs={"step": "0.5", "min": "0"}),
        }

    def clean(self):
        data = super().clean()
        exercise = data.get("exercise")
        if exercise is None:
            return data
        if exercise.is_cardio:
            if not data.get("duration_min"):
                self.add_error("duration_min", "Enter how many minutes you did.")
        else:
            if not data.get("sets"):
                self.add_error("sets", "Enter at least 1 set.")
            if not data.get("reps"):
                self.add_error("reps", "Enter at least 1 rep.")
        return data


class WeightForm(forms.Form):
    date = forms.DateField(widget=date_widget(), initial=timezone.localdate)
    weight_kg = forms.FloatField(
        label="Weight (kg)",
        min_value=30,
        max_value=300,
        widget=forms.NumberInput(attrs={"step": "0.1"}),
    )

    def clean_date(self):
        d = self.cleaned_data["date"]
        if d > timezone.localdate():
            raise forms.ValidationError("The date cannot be in the future.")
        return d
