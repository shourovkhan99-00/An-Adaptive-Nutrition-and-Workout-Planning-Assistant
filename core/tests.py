from datetime import date, timedelta

from django.contrib.auth import get_user_model
from unittest import mock
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import adaptive
from .models import (AdaptationLog, Exercise, Food, FoodPortion, Meal, MealItem, Profile, WeightEntry,
                     WorkoutLog)

User = get_user_model()

PROTECTED = ["dashboard", "profile", "meal_log", "workouts", "progress"]


def make_user(username="sam", goal="lose", **profile_kwargs):
    user = User.objects.create_user(username, password="pass12345")
    data = dict(age=30, sex="M", height_cm=175, weight_kg=85, activity_level="light",
                goal=goal, experience="beginner", equipment="gym", diet="any", days_per_week=3)
    data.update(profile_kwargs)
    Profile.objects.update_or_create(user=user, defaults=data)
    return user


class AuthTests(TestCase):
    def test_internal_pages_redirect_to_login(self):
        for name in PROTECTED:
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302, name)
            self.assertIn(reverse("login"), resp["Location"], name)

    def test_login_page_is_public(self):
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
        self.assertEqual(self.client.get(reverse("signup")).status_code, 200)

    def test_signup_logs_in_and_sends_to_profile(self):
        resp = self.client.post(reverse("signup"), {
            "username": "newbie", "password1": "Str0ngPass!9", "password2": "Str0ngPass!9",
        })
        self.assertRedirects(resp, reverse("profile"))
        # incomplete profile: dashboard bounces to the profile form
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("profile"))

    def test_login_and_logout(self):
        make_user()
        resp = self.client.post(reverse("login"), {"username": "sam", "password": "pass12345"})
        self.assertRedirects(resp, reverse("dashboard"))
        self.client.post(reverse("logout"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)


class PageTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def test_all_pages_render(self):
        for name in PROTECTED:
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 200, name)

    def test_profile_completion_creates_weight_entry(self):
        user = User.objects.create_user("fresh", password="pass12345")
        self.client.force_login(user)
        resp = self.client.post(reverse("profile"), {
            "age": 25, "sex": "F", "height_cm": 165, "weight_kg": 60, "activity_level": "moderate",
            "goal": "gain", "experience": "intermediate", "equipment": "home",
            "days_per_week": 4, "diet": "vegetarian",
        })
        self.assertRedirects(resp, reverse("dashboard"))
        self.assertEqual(WeightEntry.objects.filter(user=user).count(), 1)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_custom_food(self):
        resp = self.client.post(reverse("custom_food_add"), {
            "name": "Mom's khichuri", "name_bn": "মায়ের খিচুড়ি", "serving_label": "1 bowl", "serving_g": 250,
            "calories": 120, "protein_g": 4.4, "carbs_g": 20, "fat_g": 2.4, "diet": "vegetarian",
        })
        self.assertEqual(resp.status_code, 302)
        food = Food.objects.get(name="Mom's khichuri")
        self.assertEqual(food.owner, self.user)
        self.assertEqual(food.source, "custom")
        self.assertEqual(food.default_portion().grams, 250)

    def test_workout_logging(self):
        ex = Exercise.objects.get(name="Push-ups")
        resp = self.client.post(reverse("workouts"), {
            "exercise": ex.pk, "date": timezone.localdate().isoformat(), "sets": 3, "reps": 12,
            "weight_kg": 0, "duration_min": 0, "notes": "",
        })
        self.assertRedirects(resp, reverse("workouts"))
        self.assertEqual(WorkoutLog.objects.filter(user=self.user).count(), 1)

    def test_cardio_requires_duration(self):
        ex = Exercise.objects.get(name="Jogging")
        resp = self.client.post(reverse("workouts"), {
            "exercise": ex.pk, "date": timezone.localdate().isoformat(), "sets": 1, "reps": 1,
            "weight_kg": 0, "duration_min": 0, "notes": "",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(WorkoutLog.objects.count(), 0)

    def test_weight_logging_updates_profile(self):
        resp = self.client.post(reverse("progress"), {
            "date": timezone.localdate().isoformat(), "weight_kg": 83.4,
        })
        self.assertRedirects(resp, reverse("progress"))
        self.user.profile.refresh_from_db()
        self.assertAlmostEqual(self.user.profile.weight_kg, 83.4)

    def test_prefilled_log_link(self):
        ex = Exercise.objects.get(name="Goblet squat")
        page = self.client.get(reverse("workouts"), {"ex": ex.pk, "sets": 3, "reps": 12, "weight": 10})
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context["form"].initial["exercise"], ex.pk)
        self.assertEqual(page.context["form"].initial["weight_kg"], 10.0)


class AdaptiveTests(TestCase):
    def test_calorie_math(self):
        user = make_user(goal="maintain", activity_level="sedentary")
        p = user.profile
        # Mifflin-St Jeor: 10*85 + 6.25*175 - 5*30 + 5 = 1798.75
        self.assertAlmostEqual(adaptive.calc_bmr(p), 1798.75)
        self.assertAlmostEqual(adaptive.calc_tdee(p), 1798.75 * 1.2)
        m = adaptive.macro_targets(p)
        self.assertEqual(m["protein"], round(85 * 1.6))
        self.assertEqual(m["calories"], 2160)

    def test_goal_changes_target(self):
        lose = adaptive.target_calories(make_user("a", goal="lose").profile)
        keep = adaptive.target_calories(make_user("b", goal="maintain").profile)
        gain = adaptive.target_calories(make_user("c", goal="gain").profile)
        self.assertLess(lose, keep)
        self.assertLess(keep, gain)

    def test_weekly_adaptation_when_weight_stalls(self):
        user = make_user(goal="lose")
        today = timezone.localdate()
        for i, d in enumerate([14, 10, 7, 3, 0]):
            WeightEntry.objects.create(user=user, date=today - timedelta(days=d), weight_kg=85.0)
        before = adaptive.target_calories(user.profile)
        log = adaptive.maybe_adapt(user.profile)
        self.assertIsNotNone(log)
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.calorie_adjustment, -150)
        self.assertLess(adaptive.target_calories(user.profile), before)
        # only once per week
        self.assertIsNone(adaptive.maybe_adapt(user.profile))
        self.assertEqual(AdaptationLog.objects.filter(user=user).count(), 1)

    def test_no_adaptation_when_on_track(self):
        user = make_user(goal="lose")
        today = timezone.localdate()
        for d, w in [(14, 86.0), (7, 85.5), (0, 85.0)]:
            WeightEntry.objects.create(user=user, date=today - timedelta(days=d), weight_kg=w)
        adaptive.maybe_adapt(user.profile)
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.calorie_adjustment, 0)

    def test_no_adaptation_without_enough_data(self):
        user = make_user()
        WeightEntry.objects.create(user=user, date=timezone.localdate(), weight_kg=85)
        self.assertIsNone(adaptive.maybe_adapt(user.profile))

    def test_floor_on_calories(self):
        user = make_user("tiny", goal="lose", sex="F", weight_kg=45, height_cm=150, age=40,
                         activity_level="sedentary")
        self.assertGreaterEqual(adaptive.target_calories(user.profile), 1200)

    def test_plan_respects_days_equipment_and_diet(self):
        for days in range(2, 7):
            user = make_user(f"u{days}", days_per_week=days, equipment="bodyweight", experience="intermediate")
            plan = adaptive.build_weekly_plan(user, user.profile)
            self.assertEqual(len(plan), days)
            for day in plan:
                self.assertTrue(day["items"], day["name"])
                for item in day["items"]:
                    self.assertEqual(item["exercise"].equipment, "bodyweight")

    def test_progression_suggests_more_weight(self):
        user = make_user()
        ex = Exercise.objects.get(name="Goblet squat")
        log = WorkoutLog.objects.create(user=user, exercise=ex, sets=3, reps=12, weight_kg=20)
        hint = adaptive.progression(ex, log, 10, 12)
        self.assertEqual(hint["weight"], 25.0)  # legs jump by 5 kg
        low = WorkoutLog.objects.create(user=user, exercise=ex, sets=3, reps=6, weight_kg=20)
        self.assertEqual(adaptive.progression(ex, low, 10, 12)["weight"], 19.0)

    def test_meal_plan_near_target_and_diet_safe(self):
        user = make_user(diet="vegan")
        target = adaptive.target_calories(user.profile)
        plan = adaptive.build_meal_plan(user, user.profile, timezone.localdate())
        total = sum(m["calories"] for m in plan)
        self.assertTrue(0.75 * target <= total <= 1.3 * target, (total, target))
        for meal in plan:
            for item in meal["items"]:
                self.assertEqual(item["food"].diet, "vegan")

    def test_seed_is_loaded(self):
        self.assertGreater(Food.objects.filter(owner=None).count(), 40)
        self.assertGreater(Exercise.objects.count(), 40)


# ----------------------------------------------------------------------------
# Injury restrictions
# ----------------------------------------------------------------------------
from . import exercise_rules
from .seed import merged_foods, read_food_csv, SOURCE_FILES


class InjuryRuleTests(TestCase):
    def test_every_exercise_has_a_rule(self):
        for ex in Exercise.objects.all():
            self.assertIsNotNone(exercise_rules.joints_stressed(ex.name), f"no rule for {ex.name}")

    def test_rules_only_use_known_body_parts(self):
        for ex in Exercise.objects.all():
            self.assertTrue(exercise_rules.joints_stressed(ex.name) <= set(exercise_rules.INJURY_KEYS), ex.name)

    def test_knee_injury_removes_knee_exercises(self):
        for name in ("Bodyweight squat", "Lunges", "Jogging", "Leg press", "Leg curl", "Jump rope"):
            self.assertFalse(exercise_rules.is_safe(name, ["knee"]), name)
        for name in ("Glute bridge", "Hip thrust", "Calf raises", "Cycling", "Brisk walking", "Biceps curl"):
            self.assertTrue(exercise_rules.is_safe(name, ["knee"]), name)

    def test_unknown_exercise_hidden_when_injured_but_fine_otherwise(self):
        self.assertTrue(exercise_rules.is_safe("Brand new move", []))
        self.assertFalse(exercise_rules.is_safe("Brand new move", ["knee"]))

    def test_parse_injuries_ignores_junk(self):
        self.assertEqual(exercise_rules.parse_injuries("knee,,bogus,hip"), ["knee", "hip"])
        self.assertEqual(exercise_rules.parse_injuries(""), [])

    def test_plan_never_contains_an_unsafe_exercise_for_any_single_injury(self):
        for injury in exercise_rules.INJURY_KEYS:
            for days in (2, 3, 4, 5, 6):
                user = make_user(f"{injury}{days}", injuries=injury, days_per_week=days, experience="advanced")
                plan = adaptive.build_weekly_plan(user, user.profile)
                self.assertEqual(len(plan), days)
                for day in plan:
                    self.assertTrue(day["items"] or day["cardio"], f"{injury}/{days}: {day['name']} is empty")
                    for item in day["items"]:
                        self.assertTrue(exercise_rules.is_safe(item["exercise"].name, [injury]),
                                        f"{item['exercise'].name} is unsafe for {injury}")
                    if day["cardio"]:
                        self.assertTrue(exercise_rules.is_safe(day["cardio"]["exercise"].name, [injury]))

    def test_plan_is_safe_for_every_pair_of_injuries(self):
        keys = exercise_rules.INJURY_KEYS
        n = 0
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                n += 1
                user = make_user(f"p{n}", injuries=f"{a},{b}", days_per_week=5)
                for day in adaptive.build_weekly_plan(user, user.profile):
                    for item in day["items"]:
                        self.assertTrue(exercise_rules.is_safe(item["exercise"].name, [a, b]))
                    if day["cardio"]:
                        self.assertTrue(exercise_rules.is_safe(day["cardio"]["exercise"].name, [a, b]))

    def test_no_injury_plan_is_unchanged_by_rules(self):
        user = make_user("healthy", days_per_week=4, experience="advanced")
        names = {i["exercise"].name for d in adaptive.build_weekly_plan(user, user.profile) for i in d["items"]}
        self.assertTrue(any(exercise_rules.joints_stressed(n) for n in names))

    def test_profile_form_saves_and_shows_injuries(self):
        user = make_user("hurt")
        self.client.force_login(user)
        data = {"age": 30, "sex": "M", "height_cm": 175, "weight_kg": 85, "activity_level": "light",
                "goal": "lose", "experience": "beginner", "equipment": "gym", "days_per_week": 3,
                "diet": "any", "injuries": ["knee", "wrist"]}
        self.assertRedirects(self.client.post(reverse("profile"), data), reverse("dashboard"))
        user.profile.refresh_from_db()
        self.assertEqual(sorted(user.profile.injuries.split(",")), ["knee", "wrist"])
        page = self.client.get(reverse("profile"))
        self.assertContains(page, "Restrictions")
        self.assertContains(page, 'value="knee" id="id_injuries_0" checked')
        self.assertContains(page, 'value="wrist" id="id_injuries_4" checked')
        self.assertNotContains(page, 'value="hip" id="id_injuries_5" checked')
        # clearing all boxes clears the injuries
        data.pop("injuries")
        self.client.post(reverse("profile"), data)
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.injuries, "")

    def test_workouts_page_and_log_form_respect_injuries(self):
        user = make_user("kneepain", injuries="knee")
        self.client.force_login(user)
        page = self.client.get(reverse("workouts"))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "Injury note")
        choices = [e.name for e in page.context["form"].fields["exercise"].queryset]
        self.assertIn("Glute bridge", choices)
        self.assertNotIn("Lunges", choices)
        lunges = Exercise.objects.get(name="Lunges")
        resp = self.client.post(reverse("workouts"), {
            "exercise": lunges.pk, "date": timezone.localdate().isoformat(), "sets": 3, "reps": 10,
            "weight_kg": 0, "duration_min": 0, "notes": ""})
        self.assertEqual(resp.status_code, 200)       # rejected: not a valid choice
        self.assertEqual(WorkoutLog.objects.filter(user=user).count(), 0)


class FoodDatasetTests(TestCase):
    def test_two_datasets_are_merged_into_one_table(self):
        foods = Food.objects.filter(owner__isnull=True)
        self.assertGreater(foods.filter(source="global").count(), 40)
        self.assertGreater(foods.filter(source="bd").count(), 30)
        self.assertTrue(foods.filter(name="Ilish (hilsa) curry", source="bd").exists())
        self.assertTrue(foods.filter(name="Chicken breast, grilled", source="global").exists())
        names = [f.name.lower() for f in foods]
        self.assertEqual(len(names), len(set(names)), "duplicate food names after merge")

    def test_bangladeshi_dataset_wins_on_same_name(self):
        g = {r["name"].lower() for r in read_food_csv(SOURCE_FILES[0][1], "global")}
        b = {r["name"].lower(): r for r in read_food_csv(SOURCE_FILES[1][1], "bd")}
        merged = {r["name"].lower(): r for r in merged_foods()}
        for name in g & set(b):
            self.assertEqual(merged[name]["source"], "bd")

    def test_csv_values_are_sane(self):
        for r in merged_foods():
            self.assertGreaterEqual(r["calories"], 0, r["name"])
            kcal_from_macros = r["protein_g"] * 4 + r["carbs_g"] * 4 + r["fat_g"] * 9
            if r["calories"] > 40:
                self.assertLess(abs(kcal_from_macros - r["calories"]) / r["calories"], 0.35,
                                f"{r['name']}: macros {kcal_from_macros:.0f} vs {r['calories']} kcal")

    def test_dashboard_has_no_weight_card(self):
        user = make_user("nowt")
        self.client.force_login(user)
        page = self.client.get(reverse("dashboard"))
        self.assertNotContains(page, "<h3>Weight</h3>")
        self.assertNotContains(page, "Update weight")


# ----------------------------------------------------------------------------
# Meal builder
# ----------------------------------------------------------------------------
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError

from . import importers, meals as meal_service


def post_json(client, url, payload):
    return client.post(url, data=json.dumps(payload), content_type="application/json")


class FoodModelTests(TestCase):
    def test_builtin_foods_are_per_100g_with_a_serving_portion(self):
        rice = Food.objects.get(name="White rice, cooked")
        # 1 cup (158 g) = 205 kcal  ->  about 129.7 kcal per 100 g
        self.assertAlmostEqual(rice.calories, 129.7, places=1)
        portion = rice.default_portion()
        self.assertEqual(portion.grams, 158)
        self.assertAlmostEqual(rice.nutrition_for(portion.grams)["calories"], 205, delta=1)

    def test_every_builtin_food_has_a_default_portion_and_bengali_names_exist(self):
        for food in Food.objects.filter(owner__isnull=True):
            self.assertIsNotNone(food.default_portion(), food.name)
        self.assertTrue(Food.objects.filter(source="bd").exclude(name_bn="").count() >= 40)


class MealBuilderTests(TestCase):
    def setUp(self):
        self.user = make_user("builder", diet="any")
        self.client.force_login(self.user)
        self.rice = Food.objects.get(name="Bhat (boiled rice)")
        self.dal = Food.objects.get(name="Dal (lentil curry)")
        self.today = timezone.localdate().isoformat()

    def payload(self, items, **extra):
        data = {"name": "Lunch at home", "meal_type": "lunch", "date": self.today, "items": items}
        data.update(extra)
        return data

    # ---- search
    def test_search_english_and_bengali(self):
        en = self.client.get(reverse("food_search"), {"q": "ilish"}).json()
        self.assertTrue(any("Ilish" in r["name"] for r in en["results"]))
        bn = self.client.get(reverse("food_search"), {"q": "ডাল"}).json()
        names = [r["name"] for r in bn["results"]]
        self.assertIn("Dal (lentil curry)", names)
        self.assertEqual(self.client.get(reverse("food_search"), {"q": ""}).json()["results"], [])

    def test_search_lists_bangladeshi_foods_first_and_needs_all_words(self):
        data = self.client.get(reverse("food_search"), {"q": "rice"}).json()
        flags = [r["bangladeshi"] for r in data["results"]]
        self.assertIn(True, flags)
        self.assertEqual(flags, sorted(flags, reverse=True), "Bangladeshi foods must come first")
        narrow = self.client.get(reverse("food_search"), {"q": "rice brown"}).json()
        self.assertTrue(all("rice" in r["name"].lower() and "brown" in r["name"].lower() for r in narrow["results"]))

    def test_search_result_shape(self):
        r = self.client.get(reverse("food_search"), {"q": "bhat"}).json()["results"][0]
        for key in ("id", "name", "name_bn", "calories", "protein", "carbs", "fat", "portions", "default_portion"):
            self.assertIn(key, r)

    def test_search_hides_other_users_custom_foods(self):
        other = make_user("someone")
        Food.objects.create(owner=other, name="Secret stew", calories=100, source="custom")
        found = self.client.get(reverse("food_search"), {"q": "secret"}).json()
        self.assertEqual(found["count"], 0)

    def test_search_respects_vegan_diet(self):
        self.user.profile.diet = "vegan"
        self.user.profile.save()
        names = [r["name"] for r in self.client.get(reverse("food_search"), {"q": "curry"}).json()["results"]]
        self.assertNotIn("Chicken curry", names)

    def test_search_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("food_search"), {"q": "rice"}).status_code, 302)

    # ---- saving
    def test_save_multi_food_meal_with_servings_and_grams(self):
        portion = self.rice.default_portion()
        resp = post_json(self.client, reverse("meal_save"), self.payload([
            {"food": self.rice.pk, "quantity": 2, "unit": str(portion.pk)},   # 2 servings
            {"food": self.dal.pk, "quantity": 150, "unit": "g"},              # 150 grams
        ]))
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertTrue(body["ok"])
        meal = Meal.objects.get(user=self.user)
        self.assertEqual(meal.name, "Lunch at home")
        items = {i.food_id: i for i in meal.items.all()}
        self.assertEqual(len(items), 2)
        self.assertAlmostEqual(items[self.rice.pk].grams, 2 * portion.grams, places=1)
        self.assertAlmostEqual(items[self.dal.pk].calories, self.dal.calories * 1.5, places=0)
        expected = items[self.rice.pk].calories + items[self.dal.pk].calories
        self.assertAlmostEqual(body["totals"]["calories"], expected, places=1)

    def test_server_recalculates_and_ignores_client_totals(self):
        resp = post_json(self.client, reverse("meal_save"), self.payload(
            [{"food": self.rice.pk, "quantity": 100, "unit": "g", "calories": 1, "protein": 999}],
            totals={"calories": 1}, calories=1))
        self.assertEqual(resp.status_code, 200)
        item = MealItem.objects.get()
        self.assertAlmostEqual(item.calories, self.rice.calories, places=1)
        self.assertAlmostEqual(item.protein, self.rice.protein_g, places=1)
        self.assertAlmostEqual(resp.json()["totals"]["calories"], self.rice.calories, places=1)

    def test_invalid_meals_are_rejected_and_nothing_is_saved(self):
        portion = self.rice.default_portion()
        other_food = Food.objects.create(owner=make_user("x1"), name="Private", calories=50, source="custom")
        bad = [
            self.payload([]),                                                              # empty
            self.payload([{"food": self.rice.pk, "quantity": 0, "unit": "g"}]),             # zero
            self.payload([{"food": self.rice.pk, "quantity": -5, "unit": "g"}]),            # negative
            self.payload([{"food": self.rice.pk, "quantity": "abc", "unit": "g"}]),         # not a number
            self.payload([{"food": self.rice.pk, "quantity": "nan", "unit": "g"}]),         # nan
            self.payload([{"food": self.rice.pk, "quantity": 99999, "unit": "g"}]),         # too big
            self.payload([{"food": self.rice.pk, "quantity": 99, "unit": str(portion.pk)}]),  # too many servings
            self.payload([{"food": self.rice.pk, "quantity": 1, "unit": "999999"}]),        # bad portion
            self.payload([{"food": self.dal.pk, "quantity": 1, "unit": str(portion.pk)}]),  # portion of another food
            self.payload([{"food": 99999999, "quantity": 1, "unit": "g"}]),                 # unknown food
            self.payload([{"food": other_food.pk, "quantity": 1, "unit": "g"}]),            # someone else's food
            self.payload([{"food": self.rice.pk, "quantity": 1, "unit": "g"}], meal_type="brunch"),
            self.payload([{"food": self.rice.pk, "quantity": 1, "unit": "g"}], date="not-a-date"),
            self.payload([{"food": self.rice.pk, "quantity": 1, "unit": "g"}], date="2999-01-01"),
            self.payload([{"quantity": 1, "unit": "g"}]),                                   # no food id
            self.payload([{"food": self.rice.pk, "quantity": 1, "unit": "g"}] * 31),        # too many foods
        ]
        for payload in bad:
            resp = post_json(self.client, reverse("meal_save"), payload)
            self.assertEqual(resp.status_code, 400, payload)
            self.assertFalse(resp.json()["ok"])
            self.assertTrue(resp.json()["error"])
        self.assertEqual(Meal.objects.count(), 0)
        self.assertEqual(MealItem.objects.count(), 0)
        resp = self.client.post(reverse("meal_save"), data="{not json", content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_save_needs_login_and_csrf(self):
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        resp = post_json(strict, reverse("meal_save"), self.payload([{"food": self.rice.pk, "quantity": 1, "unit": "g"}]))
        self.assertEqual(resp.status_code, 403)
        self.client.logout()
        resp = post_json(self.client, reverse("meal_save"), self.payload([{"food": self.rice.pk, "quantity": 1, "unit": "g"}]))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Meal.objects.count(), 0)

    def test_pages_render_and_history_shows_saved_meal(self):
        post_json(self.client, reverse("meal_save"), self.payload([
            {"food": self.rice.pk, "quantity": 1, "unit": str(self.rice.default_portion().pk)}]))
        log_page = self.client.get(reverse("meal_log"))
        self.assertContains(log_page, "Find a food")
        self.assertContains(log_page, "Search in English or Bengali")
        self.assertContains(log_page, "meal_builder.js")
        history = log_page
        self.assertContains(history, "Meal history")
        self.assertContains(history, "Lunch at home")
        self.assertContains(history, "Bhat (boiled rice)")
        self.assertContains(history, "ভাত")
        dash = self.client.get(reverse("dashboard"))
        self.assertContains(dash, "Meal History")
        self.assertContains(dash, "Workouts this week")
        self.assertContains(dash, "Lunch at home")

    def test_meals_history_page_is_removed(self):
        from django.urls import NoReverseMatch
        with self.assertRaises(NoReverseMatch):
            reverse("meals")
        self.assertEqual(self.client.get("/meals/").status_code, 404)
        self.assertNotContains(self.client.get(reverse("dashboard")), "Meal history")

    def test_meal_log_history_by_date_and_redirect(self):
        resp = post_json(self.client, reverse("meal_save"), self.payload([{"food": self.rice.pk, "quantity": 100, "unit": "g"}]))
        self.assertIn(reverse("meal_log"), resp.json()["redirect"])
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        page = self.client.get(reverse("meal_log"), {"date": yesterday})
        self.assertEqual(page.context["meals"], [])
        self.assertContains(page, "No meals saved for this day")
        future = self.client.get(reverse("meal_log"), {"date": "2999-01-01"})
        self.assertTrue(future.context["is_today"])

    def test_dashboard_totals_include_saved_meals(self):
        post_json(self.client, reverse("meal_save"), self.payload([{"food": self.rice.pk, "quantity": 200, "unit": "g"}]))
        ctx = self.client.get(reverse("dashboard")).context
        self.assertEqual(ctx["eaten"]["calories"], round(self.rice.calories * 2))

    def test_delete_meal_only_for_owner(self):
        post_json(self.client, reverse("meal_save"), self.payload([{"food": self.rice.pk, "quantity": 100, "unit": "g"}]))
        meal = Meal.objects.get()
        other = make_user("intruder")
        self.client.force_login(other)
        self.assertEqual(self.client.post(reverse("meal_delete", args=[meal.pk])).status_code, 404)
        self.client.force_login(self.user)
        self.client.post(reverse("meal_delete", args=[meal.pk]))
        self.assertEqual(Meal.objects.count(), 0)
        self.assertEqual(MealItem.objects.count(), 0)

    def test_quick_add_from_suggestions(self):
        page = self.client.get(reverse("meal_log"))
        self.assertNotContains(page, "Suggested meal plan")
        self.assertNotIn("meal_plan", page.context)
        r = page.context["suggestions"][0]
        resp = self.client.post(reverse("meal_quick_add"), {
            "food": r["food"].pk, "grams": r["grams"], "meal_type": "snack", "date": self.today})
        self.assertEqual(resp.status_code, 302)
        saved = MealItem.objects.get()
        self.assertEqual(saved.meal.meal_type, "snack")
        bad = self.client.post(reverse("meal_quick_add"), {"food": "zzz", "grams": "x", "meal_type": "lunch"})
        self.assertEqual(bad.status_code, 302)
        self.assertEqual(MealItem.objects.count(), 1)

    def test_suggestions_only_use_curated_foods(self):
        Food.objects.create(owner=None, source="usda", external_id="1", name="Weird imported item", calories=100, protein_g=40)
        rows = adaptive.suggest_foods(self.user, self.user.profile, {"calories": 900, "protein": 100})
        self.assertTrue(rows)
        self.assertNotIn("Weird imported item", [r["food"].name for r in rows])

    def test_custom_food_can_be_searched_and_saved(self):
        self.client.post(reverse("custom_food_add"), {"name": "Ammu's pitha", "serving_label": "1 piece",
                         "serving_g": 50, "calories": 200, "protein_g": 3, "carbs_g": 40, "fat_g": 4, "diet": "vegetarian"})
        found = self.client.get(reverse("food_search"), {"q": "ammu"}).json()["results"]
        self.assertEqual(len(found), 1)
        resp = post_json(self.client, reverse("meal_save"), self.payload([
            {"food": found[0]["id"], "quantity": 2, "unit": str(found[0]["default_portion"])}]))
        self.assertEqual(resp.status_code, 200)
        self.assertAlmostEqual(resp.json()["totals"]["calories"], 200, places=0)   # 100 g = 2 pieces


# ----------------------------------------------------------------------------
# Importers (small sample files in the real USDA / FoodNetBD layout)
# ----------------------------------------------------------------------------
USDA_FILES = {
    "food.csv": "fdc_id,data_type,description,food_category_id,publication_date\n"
                "100,sr_legacy_food,\"Rice, white, long-grain, cooked\",20,2019-04-01\n"
                "101,sr_legacy_food,\"Chicken, broilers, breast, roasted\",5,2019-04-01\n"
                "102,sr_legacy_food,\"Milk, whole\",1,2019-04-01\n"
                "103,sr_legacy_food,\"No nutrient food\",1,2019-04-01\n"
                "999,branded_food,\"Ignored branded item\",1,2019-04-01\n",
    "food_category.csv": "id,code,description\n1,0100,Dairy and Egg Products\n5,0500,Poultry Products\n"
                         "20,2000,Cereal Grains and Pasta\n",
    "food_nutrient.csv": "id,fdc_id,nutrient_id,amount\n"
                         "1,100,1008,130\n2,100,1003,2.7\n3,100,1004,0.3\n4,100,1005,28.2\n"
                         "5,101,1008,165\n6,101,1003,31\n7,101,1004,3.6\n8,101,1005,0\n"
                         "9,102,2047,61\n10,102,1003,3.2\n11,102,1004,3.3\n12,102,1005,4.8\n"
                         "13,999,1008,500\n",
    "measure_unit.csv": "id,name\n1,undetermined\n2,cup\n",
    "food_portion.csv": "id,fdc_id,seq_num,amount,measure_unit_id,portion_description,modifier,gram_weight\n"
                        "1,100,1,1,1,,cup,158\n2,100,2,1,2,,,100\n3,101,1,1,1,,\"breast, bone and skin removed\",172\n"
                        "4,101,2,1,1,,zero weight,0\n5,102,1,1,2,,,244\n",
}


class ImporterTests(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def usda_dir(self, files=USDA_FILES):
        folder = self.tmp / "usda"
        folder.mkdir(exist_ok=True)
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8")
        return folder

    def test_usda_import_from_folder(self):
        foods, portions = importers.import_usda(self.usda_dir())
        self.assertEqual(foods, 3)                                    # branded + no-nutrient skipped
        rice = Food.objects.get(source="usda", external_id="100")
        self.assertEqual((rice.calories, rice.protein_g, rice.carbs_g, rice.fat_g), (130, 2.7, 28.2, 0.3))
        self.assertEqual(rice.category, "Cereal Grains and Pasta")
        self.assertEqual(rice.diet, "vegan")
        self.assertEqual(Food.objects.get(external_id="101", source="usda").diet, "any")
        self.assertEqual(Food.objects.get(external_id="102", source="usda").diet, "vegetarian")
        labels = [p.label for p in rice.portions.all()]
        self.assertEqual(labels[0], "1 cup")                          # default first
        self.assertEqual(rice.default_portion().grams, 158)
        self.assertEqual(Food.objects.get(external_id="102", source="usda").calories, 61)   # Atwater fallback
        chicken = Food.objects.get(external_id="101", source="usda")
        self.assertEqual(chicken.portions.count(), 1)                 # the 0 g portion was dropped
        self.assertFalse(Food.objects.filter(name__icontains="branded").exists())

    def test_usda_import_from_zip_and_is_idempotent(self):
        archive = self.tmp / "sr.zip"
        with zipfile.ZipFile(archive, "w") as z:
            for name, text in USDA_FILES.items():
                z.writestr(f"FoodData_Central_sr_legacy_food_csv/{name}", text)
        importers.import_usda(archive)
        before = Food.objects.filter(source="usda").count()
        importers.import_usda(archive)
        self.assertEqual(Food.objects.filter(source="usda").count(), before)
        self.assertEqual(FoodPortion.objects.filter(food__source="usda").count(), 3)

    def test_usda_import_errors_are_readable(self):
        with self.assertRaises(importers.ImportErrorMessage):
            importers.import_usda(self.tmp / "nope")
        empty = self.tmp / "empty"
        empty.mkdir()
        with self.assertRaisesMessage(importers.ImportErrorMessage, "food_nutrient.csv"):
            files = dict(USDA_FILES)
            del files["food_nutrient.csv"]
            importers.import_usda(self.usda_dir(files))

    def test_foodnetbd_import_with_flexible_headers(self):
        path = self.tmp / "foodnetbd.csv"
        path.write_text(
            "Food Code,Food Name,Bangla Name,Food Group,Energy (kcal),Protein (g),Carbohydrate (g),Fat (g)\n"
            "B001,Rui fish raw,রুই মাছ,Fish and shellfish,97,16.6,0.5,2.8\n"
            "B002,Lal shak,লাল শাক,Leafy vegetables,34,3.1,\"5,2\",tr\n"
            ",Doi sweet,মিষ্টি দই,Milk and milk products,150,4,22,5\n",
            encoding="utf-8")
        self.assertEqual(importers.import_foodnetbd(path), 3)
        rui = Food.objects.get(source="foodnetbd", external_id="B001")
        self.assertEqual((rui.name, rui.name_bn, rui.calories, rui.diet), ("Rui fish raw", "রুই মাছ", 97, "any"))
        shak = Food.objects.get(external_id="B002", source="foodnetbd")
        self.assertEqual((shak.carbs_g, shak.fat_g, shak.diet), (5.2, 0.0, "vegan"))
        self.assertTrue(Food.objects.get(name="Doi sweet").is_bangladeshi)
        importers.import_foodnetbd(path)
        self.assertEqual(Food.objects.filter(source="foodnetbd").count(), 3)

    def test_foodnetbd_missing_columns_lists_what_was_found(self):
        path = self.tmp / "bad.csv"
        path.write_text("a,b\n1,2\n", encoding="utf-8")
        with self.assertRaisesMessage(importers.ImportErrorMessage, "The file's columns are: a, b"):
            importers.import_foodnetbd(path)
        xlsx = self.tmp / "data.xlsx"
        xlsx.write_bytes(b"x")
        with self.assertRaisesMessage(importers.ImportErrorMessage, "CSV"):
            importers.import_foodnetbd(xlsx)

    def test_management_command(self):
        from io import StringIO
        out = StringIO()
        call_command("import_foods", "usda", str(self.usda_dir()), stdout=out)
        self.assertIn("Imported 3 USDA foods", out.getvalue())
        with self.assertRaises(CommandError):
            call_command("import_foods", "usda", str(self.tmp / "missing"), stdout=out)

    def test_imported_foods_are_searchable_and_loggable_but_not_in_plans(self):
        importers.import_usda(self.usda_dir())
        user = make_user("importer")
        self.client.force_login(user)
        found = self.client.get(reverse("food_search"), {"q": "chicken broilers"}).json()["results"]
        self.assertEqual(found[0]["name"], "Chicken, broilers, breast, roasted")
        resp = post_json(self.client, reverse("meal_save"), {"meal_type": "dinner", "items": [
            {"food": found[0]["id"], "quantity": 1, "unit": str(found[0]["default_portion"])}]})
        self.assertEqual(resp.status_code, 200)
        self.assertAlmostEqual(resp.json()["totals"]["calories"], 165 * 1.72, delta=0.2)
        plan = adaptive.build_meal_plan(user, user.profile, timezone.localdate())
        names = {i["food"].source for m in plan for i in m["items"]}
        self.assertTrue(names <= {"global", "bd"})


MON = date(2026, 12, 7)     # a Monday; with 5 workout days: Mon Chest and Triceps, Tue Back and Biceps, Wed Shoulders and Legs, Thu Chest and Triceps, Fri Back and Biceps
DAY_MUSCLE = {0: "Chest and Triceps", 1: "Back and Biceps", 2: "Shoulders and Legs", 3: "Chest and Triceps", 4: "Back and Biceps"}
DAY_TITLES = {"Chest and Triceps": ["Chest", "Triceps"], "Back and Biceps": ["Back", "Biceps"], "Shoulders and Legs": ["Shoulders", "Legs"]}


class TodayMixin:
    """Pretend today is `day` and the user trains 5 days a week."""

    def go_to(self, day):
        from unittest import mock
        patcher = mock.patch("django.utils.timezone.localdate", return_value=day)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.day = day

    def dash(self, day, level=None):
        from unittest import mock
        if level:
            Profile.objects.filter(user=self.user).update(experience=level)
        with mock.patch("django.utils.timezone.localdate", return_value=day):
            return self.client.get(reverse("workouts"))      # the workout list now lives on the Workouts page


class MuscleScheduleTests(TestCase):
    def test_schedule_with_5_days_is_two_muscle_groups_per_day(self):
        from . import level_plans
        prof = make_user("sched", days_per_week=5).profile
        got = [level_plans.muscle_for_date(prof, MON + timedelta(days=d)) for d in range(7)]
        self.assertEqual(got, ["Chest and Triceps", "Back and Biceps", "Shoulders and Legs", "Chest and Triceps", "Back and Biceps", None, None])
        # three weeks later the same rotation position comes back
        self.assertEqual(level_plans.muscle_for_date(prof, MON + timedelta(days=21)), "Chest and Triceps")

    def test_every_workout_day_is_one_of_the_three_pairs_for_any_days_per_week(self):
        from . import level_plans
        for n in (2, 3, 4, 5, 6):
            prof = make_user(f"s{n}", days_per_week=n).profile
            days = [level_plans.muscle_for_date(prof, MON + timedelta(days=d)) for d in range(28)]
            self.assertEqual(len([d for d in days if d]), n * 4)
            self.assertTrue(all(d in DAY_TITLES for d in days if d))
            self.assertEqual(len({d for d in days if d}), 3)      # all three pairs get trained over time

    def test_next_workout(self):
        from . import level_plans
        prof = make_user("nxt", days_per_week=5).profile
        day, muscle = level_plans.next_workout(prof, MON + timedelta(days=4))     # Friday -> next Monday
        self.assertEqual((day, muscle), (MON + timedelta(days=7), "Shoulders and Legs"))


class WorkoutChecklistTests(TodayMixin, TestCase):
    def setUp(self):
        self.user = make_user("lifter", diet="any", days_per_week=5)
        self.client.force_login(self.user)
        self.go_to(MON)          # Chest and Triceps day

    def chest(self):
        from . import level_plans
        sections = level_plans.todays_sections(Profile.objects.get(user=self.user), MON)[1]
        return [item for sec in sections for item in sec["exercises"]]

    def test_workouts_page_shows_checkboxes_and_done_button(self):
        page = self.client.get(reverse("workouts"))
        self.assertContains(page, 'type="checkbox"')
        self.assertContains(page, "All workout done")

    def test_dashboard_shows_workouts_this_week_instead_of_the_list(self):
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "Workouts this week")
        self.assertNotContains(page, "Today's workout list")
        self.assertNotContains(page, 'type="checkbox"')
        self.assertEqual((page.context["adherence"]["done"], page.context["adherence"]["planned"]), (0, 5))
        self.assertContains(page, '<div class="big">0 <small>/ 5</small></div>', html=False)
        self.client.post(reverse("workout_toggle"), {"exercise": self.chest()[0]["exercise"].pk})
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, '<div class="big">1 <small>/ 5</small></div>', html=False)
        self.assertContains(page, "1 of 5 workout days done")

    def test_dashboard_shows_how_many_meals_were_eaten_today(self):
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "Meals eaten today")
        self.assertContains(page, '<div class="big">0 <small>meals</small></div>')
        food = Food.objects.filter(owner__isnull=True).first()
        for kind in ("breakfast", "lunch", "snack"):
            meal = Meal.objects.create(user=self.user, meal_type=kind, date=MON)
            MealItem.objects.create(meal=meal, food=food, quantity=1, grams=100, calories=100)
        Meal.objects.create(user=self.user, meal_type="dinner", date=MON - timedelta(days=1))   # yesterday: not counted
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, '<div class="big">3 <small>meals</small></div>')

    def test_dashboard_has_7_day_nutrition_chart_and_no_adapts_section(self):
        food = Food.objects.filter(owner__isnull=True).first()
        meal = Meal.objects.create(user=self.user, meal_type="lunch", date=MON)
        MealItem.objects.create(meal=meal, food=food, quantity=1, grams=100, calories=800, protein=40)
        old = Meal.objects.create(user=self.user, meal_type="lunch", date=MON - timedelta(days=2))
        MealItem.objects.create(meal=old, food=food, quantity=1, grams=100, calories=500, protein=25)
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "7-Day Nutrition")
        self.assertNotContains(page, "How your plan adapts")
        week = page.context["week"]
        self.assertEqual(len(week), 7)
        self.assertEqual([d["label"] for d in week], ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"])
        self.assertEqual((week[2]["eaten"], week[2]["protein"]), (800, 40))      # Monday = today
        self.assertEqual((week[0]["eaten"], week[0]["protein"]), (500, 25))      # Saturday
        self.assertEqual([d["future"] for d in week], [False, False, False, True, True, True, True])
        self.assertNotContains(page, "Each bar is that day compared with your target")
        self.assertContains(page, 'class="nutri-bar pro"', count=7)
        self.assertContains(page, 'class="nutri-bar cal ', count=7)

    def test_toggle_checks_and_unchecks(self):
        ex = self.chest()[0]["exercise"]
        self.client.post(reverse("workout_toggle"), {"exercise": ex.pk})
        self.assertEqual(WorkoutLog.objects.filter(user=self.user, exercise=ex, date=MON).count(), 1)
        self.assertTrue(self.client.get(reverse("workouts")).context["today_sections"][0]["exercises"][0]["done"])
        self.client.post(reverse("workout_toggle"), {"exercise": ex.pk})
        self.assertEqual(WorkoutLog.objects.count(), 0)

    def test_toggle_rejects_exercise_not_scheduled_today(self):
        from . import level_plans
        back = level_plans.todays_sections(Profile.objects.get(user=self.user), MON + timedelta(days=1))[1][0]
        self.client.post(reverse("workout_toggle"), {"exercise": back["exercises"][0]["exercise"].pk})   # a back move on chest and triceps day
        self.client.post(reverse("workout_toggle"), {"exercise": "abc"})
        self.assertEqual(WorkoutLog.objects.count(), 0)

    def test_complete_all_logs_only_todays_muscles_once(self):
        self.client.post(reverse("workout_toggle"), {"exercise": self.chest()[0]["exercise"].pk})
        self.client.post(reverse("workout_complete_all"))
        self.client.post(reverse("workout_complete_all"))
        logs = WorkoutLog.objects.filter(user=self.user, date=MON)
        self.assertEqual(logs.count(), 6)        # 3 chest + 3 triceps
        page = self.client.get(reverse("dashboard"))
        self.assertTrue(page.context["all_done"])
        self.assertNotContains(page, 'action="/workouts/complete-all/"')

    def test_rest_day_has_no_exercises_or_buttons(self):
        page = self.dash(MON + timedelta(days=5))       # Saturday
        self.assertContains(page, "Today is your Rest Day")
        self.assertContains(page, "Next workout: Monday")
        self.assertEqual(page.context["today_sections"], [])
        self.assertNotContains(page, 'action="/workouts/complete-all/"')
        from unittest import mock
        with mock.patch("django.utils.timezone.localdate", return_value=MON + timedelta(days=5)):
            self.client.post(reverse("workout_complete_all"))
        self.assertEqual(WorkoutLog.objects.count(), 0)

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.post(reverse("workout_toggle"), {"exercise": 1}).status_code, 302)
        self.assertEqual(self.client.post(reverse("workout_complete_all")).status_code, 302)
        self.assertEqual(WorkoutLog.objects.count(), 0)


class FitnessLevelPlanTests(TodayMixin, TestCase):
    """Today's list shows only the scheduled muscle group, at the fitness level chosen in the Profile."""

    # exercises that exist only at one level, for each pair of muscle groups
    LEVEL_ONLY = {
        "beginner": {"Chest and Triceps": ["Pec Deck Fly", "Assisted Triceps Dips"], "Back and Biceps": ["Lat Pulldown", "Dumbbell Biceps Curl"],
                     "Shoulders and Legs": ["Machine Shoulder Press", "Seated Leg Curl"]},
        "intermediate": {"Chest and Triceps": ["Cable Chest Fly", "Overhead Cable Triceps Extension"], "Back and Biceps": ["Pull-Ups", "EZ-Bar Biceps Curl"],
                         "Shoulders and Legs": ["Seated Dumbbell Shoulder Press", "Romanian Deadlift (RDL)"]},
        "advanced": {"Chest and Triceps": ["Weighted Chest Dips", "Close-Grip Bench Press"], "Back and Biceps": ["Weighted Pull-Ups", "EZ-Bar Curl"],
                     "Shoulders and Legs": ["Standing Barbell Overhead Press", "Barbell Back Squat"]},
    }

    def setUp(self):
        self.user = make_user("leveler", diet="any", days_per_week=5)
        self.client.force_login(self.user)

    def test_structure_is_6_sections_3_3_3_3_4_3_for_every_level(self):
        from . import level_plans
        for level in ("beginner", "intermediate", "advanced"):
            plan = level_plans.level_plan(level)
            self.assertEqual([s["title"] for s in plan], ["Chest", "Triceps", "Back", "Biceps", "Legs", "Shoulders"])
            self.assertEqual([len(s["exercises"]) for s in plan], [3, 3, 3, 3, 4, 3], level)
            for s in plan:
                for e in s["exercises"]:
                    self.assertTrue(e["name"] and e["sets"] and e["reps"] and e["rest"], e)

    def test_only_the_scheduled_pair_of_muscle_groups_is_shown(self):
        for weekday, muscle in DAY_MUSCLE.items():
            page = self.dash(MON + timedelta(days=weekday), "beginner")
            titles = [s["title"] for s in page.context["today_sections"]]
            self.assertEqual(titles, DAY_TITLES[muscle])
            self.assertContains(page, f"{muscle} day")
            for other in ("Chest", "Triceps", "Back", "Biceps", "Legs", "Shoulders"):
                if other not in DAY_TITLES[muscle]:
                    self.assertNotContains(page, f'<h3 class="muscle-title">{other} ')
            expected = sum(4 if t == "Legs" else 3 for t in DAY_TITLES[muscle])
            self.assertContains(page, 'class="name">', count=expected)

    def test_each_level_shows_only_its_own_exercises(self):
        from . import level_plans
        def names(level, muscle):
            return [e["name"] for title in DAY_TITLES[muscle] for sec in level_plans.level_plan(level)
                    if sec["title"] == title for e in sec["exercises"]]
        for weekday, muscle in DAY_MUSCLE.items():
            day = MON + timedelta(days=weekday)
            for level in ("beginner", "intermediate", "advanced"):
                page = self.dash(day, level)
                shown = [e["name"] for sec in page.context["today_sections"] for e in sec["exercises"]]
                self.assertEqual(shown, names(level, muscle))
                for only in self.LEVEL_ONLY[level][muscle]:
                    self.assertContains(page, f'class="name">{only}<')
                for other in ("beginner", "intermediate", "advanced"):
                    if other == level:
                        continue
                    for name in names(other, muscle):
                        if name not in names(level, muscle):
                            self.assertNotContains(page, f'class="name">{name}<',
                                                   msg_prefix=f"{level}/{muscle} shows {other} exercise")

    def test_sets_reps_and_rest_are_shown(self):
        self.assertContains(self.dash(MON, "beginner"), "3 sets · 10–12 reps · Rest 90 seconds")      # chest press machine
        self.assertContains(self.dash(MON, "advanced"), "4 sets · 6–8 reps · Rest 2–3 minutes")       # bench press
        self.assertContains(self.dash(MON, "intermediate"), "3 sets · 12–15 reps · Rest 60 seconds")  # cable fly

    def test_changing_level_in_profile_changes_the_list(self):
        from unittest import mock
        self.assertContains(self.dash(MON), "Chest Press Machine")
        form = {"age": 30, "sex": "M", "height_cm": 175, "weight_kg": 75, "activity_level": "moderate",
                "goal": "maintain", "experience": "advanced", "equipment": "gym", "days_per_week": 5, "diet": "any"}
        resp = self.client.post(reverse("profile"), form)
        self.assertEqual(resp.status_code, 302)
        page = self.dash(MON)
        self.assertContains(page, 'class="name">Weighted Chest Dips<')
        html = page.content.decode()
        card = html[html.index("Today's workout list</h2>"):html.index("Recent workouts")]     # the log form lists every exercise
        self.assertNotIn("Chest Press Machine", card)

    def test_no_pictures_or_videos(self):
        html = self.dash(MON, "beginner").content.decode()
        section = html[html.index('id="daily-workout"'):html.index('Recent workouts')]
        self.assertNotIn("<img", section)
        self.assertNotIn("<video", section)

    def test_injury_flags_but_keeps_exact_plan(self):
        Profile.objects.filter(user=self.user).update(injuries="knee")
        page = self.dash(MON + timedelta(days=2), "beginner")      # Wednesday = shoulders and legs
        self.assertContains(page, "Loads your knee")
        self.assertEqual([len(s["exercises"]) for s in page.context["today_sections"]], [3, 4])


PROFILE_FORM = {"age": 30, "sex": "M", "height_cm": 175, "weight_kg": 75, "activity_level": "moderate",
                "goal": "maintain", "experience": "beginner", "equipment": "gym", "days_per_week": 5}


class RestDayTests(TodayMixin, TestCase):
    def setUp(self):
        self.user = make_user("rester", days_per_week=5)
        self.client.force_login(self.user)

    def save_rest_days(self, days):
        resp = self.client.post(reverse("profile"), dict(PROFILE_FORM, rest_days=[str(d) for d in days]))
        self.assertEqual(resp.status_code, 302, getattr(resp, "context", None) and resp.context["form"].errors)

    def test_profile_page_has_rest_day_section_with_all_seven_days(self):
        page = self.client.get(reverse("profile"))
        self.assertContains(page, "Rest Day Selection")
        for name in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"):
            self.assertContains(page, f"<span>{name}</span>")

    def test_rest_days_are_saved_changed_and_kept_after_logout(self):
        self.save_rest_days([5, 6])
        self.assertEqual(Profile.objects.get(user=self.user).rest_days, "5,6")
        self.client.logout()
        self.assertTrue(self.client.login(username="rester", password="pass12345"))
        page = self.client.get(reverse("profile"))
        self.assertEqual(page.context["form"].initial["rest_days"], ["5", "6"])
        self.assertContains(page, 'value="5" id="id_rest_days_5" checked')
        self.save_rest_days([2])                       # can be changed any time
        self.assertEqual(Profile.objects.get(user=self.user).rest_days, "2")
        self.save_rest_days([])                        # ... or cleared
        self.assertEqual(Profile.objects.get(user=self.user).rest_days, "")

    def test_all_seven_days_cannot_be_rest_days(self):
        resp = self.client.post(reverse("profile"), dict(PROFILE_FORM, rest_days=[str(d) for d in range(7)]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Profile.objects.get(user=self.user).rest_days, "")

    def test_rest_day_today_shows_message_and_no_exercises(self):
        self.save_rest_days([0])                       # Monday is a rest day
        page = self.dash(MON)
        self.assertContains(page, "Today is your Rest Day")
        self.assertEqual(page.context["today_sections"], [])
        html = page.content.decode()
        section = html[html.index('id="daily-workout"'):html.index('Recent workouts')]
        self.assertNotIn('type="checkbox"', section)
        self.assertNotIn('class="name"', section)
        self.assertNotIn("All workout done", section)

    def test_workout_day_shows_only_that_days_exercises(self):
        self.save_rest_days([0])
        page = self.dash(MON + timedelta(days=1))      # Tuesday: first workout day of the week
        self.assertNotContains(page, "Today is your Rest Day")
        self.assertEqual(len(page.context["today_sections"]), 2)      # two muscle groups per workout day

    def test_week_adjusts_to_rest_days(self):
        from . import level_plans
        prof = Profile.objects.get(user=self.user)
        prof.rest_days = "1,5,6"
        got = [level_plans.muscle_for_date(prof, MON + timedelta(days=d)) for d in range(7)]
        self.assertEqual([m is None for m in got], [False, True, False, False, False, True, True])
        self.assertEqual(len([m for m in got if m]), 4)

    def test_same_muscle_never_on_consecutive_workout_days(self):
        from itertools import combinations
        from . import level_plans
        prof = Profile.objects.get(user=self.user)
        for size in range(0, 7):
            for rest in combinations(range(7), size):
                prof.rest_days = ",".join(str(d) for d in rest)
                seq = [level_plans.muscle_for_date(prof, MON + timedelta(days=d)) for d in range(7 * 12)]
                workouts = [m for m in seq if m]
                self.assertTrue(workouts)
                for a, b in zip(workouts, workouts[1:]):
                    self.assertNotEqual(a, b, f"rest days {rest}")
                if size:      # with no rest days picked, "workout days per week" decides instead
                    self.assertEqual(sum(1 for m in seq if m is None), size * 12)

    def test_rest_day_toggle_is_rejected(self):
        self.save_rest_days([0])
        from unittest import mock
        with mock.patch("django.utils.timezone.localdate", return_value=MON):
            self.client.post(reverse("workout_complete_all"))
        self.assertEqual(WorkoutLog.objects.count(), 0)


class DietPreferenceRemovedTests(TestCase):
    def test_profile_has_no_diet_preference(self):
        user = make_user("nodiet")
        self.client.force_login(user)
        page = self.client.get(reverse("profile"))
        self.assertNotContains(page, "Diet preference")
        self.assertNotContains(page, 'name="diet"')
        self.assertNotIn("diet", page.context["form"].fields)

    def test_other_profile_sections_still_there(self):
        user = make_user("keepers")
        self.client.force_login(user)
        page = self.client.get(reverse("profile"))
        for text in ("Restrictions", "Fitness level", "Equipment", "Workout days per week"):
            self.assertContains(page, text)

    def test_activity_level_and_your_numbers_are_removed(self):
        user = make_user("noact")
        self.client.force_login(user)
        page = self.client.get(reverse("profile"))
        self.assertNotContains(page, "Daily activity level")
        self.assertNotContains(page, "Your numbers")
        self.assertNotContains(page, 'name="activity_level"')
        self.assertNotIn("activity_level", page.context["form"].fields)

    def test_saving_profile_keeps_stored_activity_level(self):
        user = make_user("keepact", activity_level="active")
        self.client.force_login(user)
        resp = self.client.post(reverse("profile"), PROFILE_FORM)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Profile.objects.get(user=user).activity_level, "active")

    def test_saving_profile_without_diet_works(self):
        user = make_user("saver")
        self.client.force_login(user)
        resp = self.client.post(reverse("profile"), PROFILE_FORM)
        self.assertEqual(resp.status_code, 302)


class WorkoutsPageScheduleTests(TodayMixin, TestCase):
    def setUp(self):
        self.user = make_user("wkpage", days_per_week=5)
        self.client.force_login(self.user)

    def set_rest(self, days):
        resp = self.client.post(reverse("profile"), dict(PROFILE_FORM, rest_days=[str(d) for d in days]))
        self.assertEqual(resp.status_code, 302)

    def page(self, day):
        from unittest import mock
        with mock.patch("django.utils.timezone.localdate", return_value=day):
            return self.client.get(reverse("workouts"))

    def today_card(self, page):
        html = page.content.decode()
        return html[html.index("Today's workout list</h2>"):html.index('id="log-form"')]

    def test_monday_and_thursday_rest_days_are_recognised(self):
        self.set_rest([0, 3])
        for offset in (0, 3):
            page = self.page(MON + timedelta(days=offset))
            self.assertContains(page, "Today is your Rest Day")
            card = self.today_card(page)
            self.assertNotIn('class="name"', card)
            self.assertNotIn('type="checkbox"', card)
            self.assertEqual(page.context["today_sections"], [])
        strip = {d["short"]: d["muscle"] for d in self.page(MON).context["week_days"]}
        self.assertIsNone(strip["Mon"])
        self.assertIsNone(strip["Thu"])
        for day in ("Tue", "Wed", "Fri", "Sat", "Sun"):
            self.assertIsNotNone(strip[day])

    def test_this_week_strip_runs_saturday_to_friday(self):
        for today in (MON, MON + timedelta(days=5), MON + timedelta(days=6)):
            days = self.page(today).context["week_days"]
            self.assertEqual([d["short"] for d in days], ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"])
            self.assertIn(today, [d["date"] for d in days])

    def test_workout_day_shows_only_that_pair_of_muscle_groups(self):
        self.set_rest([0, 3])
        seen = []
        for offset in (1, 2, 4, 5, 6):
            page = self.page(MON + timedelta(days=offset))
            self.assertNotContains(page, "Today is your Rest Day")
            muscle = page.context["today_muscle"]
            self.assertIn(muscle, DAY_TITLES)
            card = self.today_card(page)
            self.assertContains(page, f"{muscle} day")
            self.assertEqual([s["title"] for s in page.context["today_sections"]], DAY_TITLES[muscle])
            self.assertEqual(card.count('class="name"'), sum(4 if t == "Legs" else 3 for t in DAY_TITLES[muscle]))
            seen.append(muscle)
        for a, b in zip(seen, seen[1:]):
            self.assertNotEqual(a, b)

    def test_weekly_plan_has_no_exercises_on_rest_days(self):
        self.set_rest([0, 3])
        page = self.page(MON)
        by_day = {d["weekday_name"]: d for d in page.context["schedule"]}
        for name in ("Monday", "Thursday"):
            self.assertEqual(by_day[name]["sections"], [])
        for name in ("Tuesday", "Wednesday", "Friday", "Saturday", "Sunday"):
            self.assertEqual([s["title"] for s in by_day[name]["sections"]], DAY_TITLES[by_day[name]["muscle"]])
        self.assertContains(page, "Rest: Monday, Thursday")

    def test_changing_rest_days_updates_the_workouts_page(self):
        self.set_rest([0])
        self.assertContains(self.page(MON), "Today is your Rest Day")
        self.set_rest([4])                         # Monday is now a workout day
        page = self.page(MON)
        self.assertNotContains(page, "Today is your Rest Day")
        self.assertTrue(page.context["today_sections"])
        self.assertContains(self.page(MON + timedelta(days=4)), "Today is your Rest Day")

    def test_exercises_match_fitness_level(self):
        self.set_rest([5, 6])                      # Monday = Chest and Triceps
        self.assertIn('class="name">Chest Press Machine<', self.today_card(self.page(MON)))
        Profile.objects.filter(user=self.user).update(experience="advanced")
        card = self.today_card(self.page(MON))
        self.assertIn('class="name">Weighted Chest Dips<', card)
        self.assertNotIn("Chest Press Machine", card)

    def test_today_card_is_the_dashboard_workout_list(self):
        self.set_rest([5, 6])
        page = self.page(MON)
        card = self.today_card(page)
        self.assertIn('type="checkbox"', card)
        self.assertIn("All workout done", card)
        self.assertIn("0 / 6 done", card)
        self.assertEqual(page.context["total_count"], 6)

    def test_ticking_on_workouts_page_returns_to_workouts_page(self):
        self.set_rest([5, 6])
        ex = self.page(MON).context["today_sections"][0]["exercises"][0]["exercise"]
        from unittest import mock
        with mock.patch("django.utils.timezone.localdate", return_value=MON):
            resp = self.client.post(reverse("workout_toggle"), {"exercise": ex.pk, "next": "workouts"})
            self.assertRedirects(resp, reverse("workouts"))
            self.assertEqual(WorkoutLog.objects.filter(user=self.user, exercise=ex, date=MON).count(), 1)
            resp = self.client.post(reverse("workout_complete_all"), {"next": "workouts"})
            self.assertRedirects(resp, reverse("workouts"))
            self.assertEqual(WorkoutLog.objects.filter(user=self.user, date=MON).count(), 6)
            self.assertTrue(self.client.get(reverse("workouts")).context["all_done"])


class BodyweightPlanTests(TodayMixin, TestCase):
    """Users who pick "Bodyweight only" equipment get the bodyweight plan (7 muscle groups, 3 exercises each)."""

    ORDER = ["Chest", "Triceps", "Back", "Biceps", "Legs", "Shoulders", "Abs"]
    PAIRS = ["Chest and Triceps", "Back and Biceps", "Shoulders and Legs"]
    FIRST = {"Chest": "Standard Push-ups", "Triceps": "Diamond Push-ups", "Back": "Pull-ups", "Biceps": "Chin-ups",
             "Legs": "Bodyweight Squats", "Shoulders": "Pike Push-ups", "Abs": "Crunches"}

    def setUp(self):
        from . import level_plans
        self.CHEST_MON = level_plans.SCHEDULE_START + timedelta(weeks=141)     # rotation number 141: Chest and Triceps
        self.user = make_user("bw", equipment="bodyweight", days_per_week=6, experience="advanced")
        self.client.force_login(self.user)

    def test_structure_matches_the_requested_plan(self):
        from . import level_plans
        plan = level_plans.bodyweight_plan()
        self.assertEqual([s["title"] for s in plan], self.ORDER)
        self.assertEqual([len(s["exercises"]) for s in plan], [3] * 7)
        legs = {e["name"]: e for e in plan[4]["exercises"]}
        self.assertEqual(legs["Bulgarian Split Squats"]["reps"], "10–12")
        self.assertEqual(plan[2]["exercises"][2]["unit"], "seconds")

    def test_each_day_shows_only_one_pair_of_bodyweight_muscle_groups(self):
        seen = []
        for offset in range(7):
            page = self.dash(MON + timedelta(days=offset))
            sections = page.context["today_sections"]
            if not sections:
                continue
            muscle = page.context["today_muscle"]
            self.assertEqual([s["title"] for s in sections], DAY_TITLES[muscle])
            seen.append(muscle)
            self.assertContains(page, f"{muscle} day")
            self.assertContains(page, "bodyweight plan")
            for title in DAY_TITLES[muscle]:
                self.assertContains(page, f'class="name">{self.FIRST[title]}<')
            self.assertContains(page, 'class="name">', count=6)
            self.assertNotContains(page, "Barbell Bench Press")
            self.assertNotContains(page, "Chest Press Machine")
        self.assertEqual(len(seen), 6)                   # Monday to Saturday are workout days
        start = self.PAIRS.index(seen[0])
        self.assertEqual(seen, [self.PAIRS[(start + i) % 3] for i in range(6)])    # the rotation order is kept
        page = self.dash(MON + timedelta(days=7))        # next Monday continues the rotation
        self.assertEqual(page.context["today_muscle"], self.PAIRS[(start + 6) % 3])

    def test_same_pair_never_twice_in_a_row(self):
        from . import level_plans
        prof = Profile.objects.get(user=self.user)
        seq = [level_plans.muscle_for_date(prof, MON + timedelta(days=d)) for d in range(7 * 10)]
        workouts = [m for m in seq if m]
        for a, b in zip(workouts, workouts[1:]):
            self.assertNotEqual(a, b)
        self.assertEqual(set(workouts), set(self.PAIRS))

    def test_amount_text_for_timed_per_leg_and_total_exercises(self):
        from . import level_plans
        prof = Profile.objects.get(user=self.user)
        by_name = {i["name"]: i for s in level_plans.build_level_plan(prof) for i in s["exercises"]}
        self.assertEqual(by_name["Superman Hold"]["amount"], "20–30 seconds")
        self.assertEqual(by_name["Bulgarian Split Squats"]["amount"], "10–12 reps per leg")
        self.assertEqual(by_name["Shoulder Taps"]["amount"], "20 reps total")
        self.assertEqual(by_name["Standard Push-ups"]["amount"], "12–15 reps")
        self.assertTrue(by_name["Superman Hold"]["exercise"].timed)

    def test_sets_amount_and_rest_are_displayed(self):
        Profile.objects.filter(user=self.user).update(rest_days="1,2,3,4,5,6")   # only Monday trains: Chest
        page = self.dash(self.CHEST_MON)
        self.assertContains(page, "3 sets · 12–15 reps · Rest 60 seconds")
        self.assertContains(page, "3 sets · 8–12 reps · Rest 90 seconds")

    def test_equipment_decides_plan_and_changes_with_profile(self):
        Profile.objects.filter(user=self.user).update(rest_days="1,2,3,4,5,6", equipment="gym", experience="beginner")
        self.assertContains(self.dash(self.CHEST_MON), 'class="name">Chest Press Machine<')
        Profile.objects.filter(user=self.user).update(equipment="home")
        page = self.dash(self.CHEST_MON)
        self.assertContains(page, 'class="name">Dumbbell Floor Press<')          # home has its own dumbbell plan
        self.assertNotContains(page, 'class="name">Chest Press Machine<')
        form = dict(PROFILE_FORM, equipment="bodyweight", days_per_week=6, rest_days=["1", "2", "3", "4", "5", "6"])
        self.assertEqual(self.client.post(reverse("profile"), form).status_code, 302)
        page = self.dash(self.CHEST_MON)
        self.assertContains(page, 'class="name">Standard Push-ups<')
        self.assertNotContains(page, 'class="name">Chest Press Machine<')

    def test_rest_day_still_shows_no_exercises(self):
        Profile.objects.filter(user=self.user).update(rest_days="0")
        page = self.dash(MON)
        self.assertContains(page, "Today is your Rest Day")
        self.assertEqual(page.context["today_sections"], [])

    def test_tick_and_complete_all_work_for_bodyweight(self):
        from unittest import mock
        Profile.objects.filter(user=self.user).update(rest_days="1,2,3,4,5,6")
        with mock.patch("django.utils.timezone.localdate", return_value=self.CHEST_MON):
            self.client.get(reverse("dashboard"))
            first = self.client.get(reverse("workouts")).context["today_sections"][0]["exercises"][0]["exercise"]
            self.client.post(reverse("workout_toggle"), {"exercise": first.pk})
            self.client.post(reverse("workout_complete_all"))
        self.assertEqual(WorkoutLog.objects.filter(user=self.user, date=self.CHEST_MON).count(), 6)

    def test_workouts_page_uses_bodyweight_plan(self):
        from unittest import mock
        Profile.objects.filter(user=self.user).update(rest_days="1,2,3,4,5,6")
        with mock.patch("django.utils.timezone.localdate", return_value=self.CHEST_MON):
            page = self.client.get(reverse("workouts"))
        self.assertContains(page, "Bodyweight plan")
        self.assertContains(page, 'class="name">Standard Push-ups<')
        titles = [d["muscle"] for d in page.context["schedule"] if d["muscle"]]
        self.assertEqual(titles, ["Chest and Triceps"])

    def test_injury_flags_on_bodyweight_exercises(self):
        Profile.objects.filter(user=self.user).update(rest_days="1,2,3,4,5,6", injuries="wrist")
        self.assertContains(self.dash(self.CHEST_MON), "Loads your wrist")


class HomeDumbbellPlanTests(TodayMixin, TestCase):
    """Users who pick "Home (dumbbells + bodyweight)" equipment get the home dumbbell plan."""

    ORDER = ["Chest", "Triceps", "Back", "Biceps", "Legs", "Shoulders", "Abs"]
    PAIRS = ["Chest and Triceps", "Back and Biceps", "Shoulders and Legs"]
    FIRST = {"Chest": "Dumbbell Floor Press", "Triceps": "Dumbbell Overhead Triceps Extension",
             "Back": "Bent-Over Dumbbell Rows", "Biceps": "Dumbbell Biceps Curls", "Legs": "Dumbbell Goblet Squats",
             "Shoulders": "Dumbbell Shoulder Press", "Abs": "Dumbbell Weighted Crunches"}

    def setUp(self):
        from . import level_plans
        self.CHEST_MON = level_plans.SCHEDULE_START + timedelta(weeks=141)     # rotation number 141: Chest and Triceps
        self.user = make_user("home", equipment="home", days_per_week=6, experience="advanced")
        self.client.force_login(self.user)

    def test_structure(self):
        from . import level_plans
        plan = level_plans.home_plan()
        self.assertEqual([s["title"] for s in plan], self.ORDER)
        self.assertEqual([len(s["exercises"]) for s in plan], [3] * 7)
        for s in plan:
            for e in s["exercises"]:
                self.assertTrue(e["name"] and e["sets"] and e["reps"] and e["rest"])

    def test_each_day_shows_one_pair_of_muscle_groups_of_the_home_plan(self):
        seen = []
        for offset in range(7):
            page = self.dash(MON + timedelta(days=offset))
            sections = page.context["today_sections"]
            if not sections:
                continue
            muscle = page.context["today_muscle"]
            self.assertEqual([s["title"] for s in sections], DAY_TITLES[muscle])
            seen.append(muscle)
            for title in DAY_TITLES[muscle]:
                self.assertContains(page, f'class="name">{self.FIRST[title]}<')
            self.assertContains(page, 'class="name">', count=6)
            self.assertContains(page, "home dumbbell plan")
            self.assertNotContains(page, "Barbell Bench Press")
        start = self.PAIRS.index(seen[0])
        self.assertEqual(seen, [self.PAIRS[(start + i) % 3] for i in range(6)])

    def test_amount_text_and_rest(self):
        Profile.objects.filter(user=self.user).update(rest_days="1,2,3,4,5,6")
        page = self.dash(self.CHEST_MON)
        self.assertContains(page, "3 sets · 10–12 reps · Rest 90 seconds")
        self.assertContains(page, "3 sets · 12–15 reps · Rest 60 seconds")
        from . import level_plans
        prof = Profile.objects.get(user=self.user)
        by_name = {i["name"]: i for s in level_plans.build_level_plan(prof) for i in s["exercises"]}
        self.assertEqual(by_name["Single-Arm Dumbbell Rows"]["amount"], "10–12 reps per arm")
        self.assertEqual(by_name["Dumbbell Concentration Curls"]["amount"], "10–12 reps per arm")
        self.assertEqual(by_name["Dumbbell Reverse Lunges"]["amount"], "10–12 reps per leg")
        self.assertEqual(by_name["Superman Hold"]["amount"], "20–30 seconds")
        self.assertEqual(by_name["Plank"]["amount"], "30–60 seconds")
        self.assertTrue(by_name["Plank"]["exercise"].timed)
        self.assertEqual(by_name["Dumbbell Floor Press"]["exercise"].equipment, "dumbbell")

    def test_rest_day_and_tick_boxes(self):
        from unittest import mock
        Profile.objects.filter(user=self.user).update(rest_days="0")
        page = self.dash(MON)
        self.assertContains(page, "Today is your Rest Day")
        self.assertEqual(page.context["today_sections"], [])
        Profile.objects.filter(user=self.user).update(rest_days="1,2,3,4,5,6")
        with mock.patch("django.utils.timezone.localdate", return_value=self.CHEST_MON):
            first = self.client.get(reverse("workouts")).context["today_sections"][0]["exercises"][0]["exercise"]
            self.client.post(reverse("workout_toggle"), {"exercise": first.pk})
            self.client.post(reverse("workout_complete_all"))
        self.assertEqual(WorkoutLog.objects.filter(user=self.user, date=self.CHEST_MON).count(), 6)

    def test_switching_equipment_in_profile_switches_plan(self):
        Profile.objects.filter(user=self.user).update(rest_days="1,2,3,4,5,6")
        self.assertContains(self.dash(self.CHEST_MON), 'class="name">Dumbbell Floor Press<')
        form = dict(PROFILE_FORM, equipment="gym", days_per_week=6, rest_days=["1", "2", "3", "4", "5", "6"])
        self.assertEqual(self.client.post(reverse("profile"), form).status_code, 302)
        page = self.dash(self.CHEST_MON)
        self.assertContains(page, 'class="name">Chest Press Machine<')
        self.assertNotContains(page, 'class="name">Dumbbell Floor Press<')

    def test_workouts_page_and_injury_flag(self):
        from unittest import mock
        Profile.objects.filter(user=self.user).update(rest_days="1,2,3,4,5,6", injuries="elbow")
        with mock.patch("django.utils.timezone.localdate", return_value=self.CHEST_MON):
            page = self.client.get(reverse("workouts"))
        self.assertContains(page, 'class="name">Dumbbell Floor Press<')
        self.assertContains(page, "Home dumbbell plan")
        self.assertContains(page, "Loads your elbow")


class MonthlyWorkoutCalendarTests(TestCase):
    """Progress page: green = finished workout, red = missed, grey = rest day, nothing for upcoming days."""

    TODAY = date(2026, 12, 21)          # a Monday: Chest and Triceps

    def setUp(self):
        from unittest import mock
        self.user = make_user("calendar", days_per_week=5)
        self.user.date_joined = timezone.make_aware(timezone.datetime(2026, 1, 1))
        self.user.save()
        Profile.objects.filter(user=self.user).update(rest_days="5,6")        # Saturday and Sunday off
        self.client.force_login(self.user)
        patcher = mock.patch("django.utils.timezone.localdate", return_value=self.TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def status(self, day, month="2026-12"):
        page = self.client.get(reverse("progress"), {"month": month})
        for week in page.context["cal"]["weeks"]:
            for cell in week:
                if cell["date"] == day and cell["in_month"]:
                    return cell["status"]

    def scheduled(self, day):
        from . import level_plans
        profile = Profile.objects.get(user=self.user)
        return [i["exercise"] for sec in level_plans.todays_sections(profile, day)[1] for i in sec["exercises"]]

    def finish(self, day, count=None):
        for ex in self.scheduled(day)[:count]:
            WorkoutLog.objects.create(user=self.user, exercise=ex, date=day)

    def test_shows_every_date_of_the_month_starting_on_saturday(self):
        page = self.client.get(reverse("progress"))
        cal = page.context["cal"]
        self.assertEqual(cal["title"], "December 2026")
        days = [c["day"] for week in cal["weeks"] for c in week if c["in_month"]]
        self.assertEqual(days, list(range(1, 32)))
        self.assertEqual(cal["days"][0], "Sat")
        self.assertContains(page, "Monthly Workout Calendar")

    def test_finished_workout_is_green(self):
        day = date(2026, 12, 14)                  # a Monday
        self.finish(day)
        self.assertEqual(self.status(day), "done")

    def test_partly_done_workout_is_not_completed_and_past_one_is_missed(self):
        day = date(2026, 12, 14)
        self.finish(day, count=2)
        self.assertEqual(self.status(day), "missed")

    def test_past_scheduled_day_without_workout_is_missed(self):
        self.assertEqual(self.status(date(2026, 12, 15)), "missed")

    def test_rest_days_are_grey_and_never_missed(self):
        for day in (date(2026, 12, 5), date(2026, 12, 6), date(2026, 12, 26), date(2026, 12, 27)):    # past and upcoming Sat / Sun
            self.assertEqual(self.status(day), "rest", day)

    def test_today_and_upcoming_workout_days_have_no_highlight(self):
        self.assertEqual(self.status(self.TODAY), "")
        self.assertEqual(self.status(date(2026, 12, 22)), "")
        self.assertEqual(self.status(date(2026, 12, 31)), "")

    def test_finishing_today_turns_today_green(self):
        self.finish(self.TODAY)
        self.assertEqual(self.status(self.TODAY), "done")

    def test_complete_all_button_marks_the_day_done(self):
        self.client.post(reverse("workout_complete_all"))
        self.assertEqual(self.status(self.TODAY), "done")

    def test_days_before_signing_up_are_not_missed(self):
        self.user.date_joined = timezone.make_aware(timezone.datetime(2026, 12, 10))
        self.user.save()
        self.assertEqual(self.status(date(2026, 12, 8)), "")
        self.assertEqual(self.status(date(2026, 12, 11)), "missed")

    def test_navigation_between_months(self):
        page = self.client.get(reverse("progress"), {"month": "2026-11"})
        self.assertEqual(page.context["cal"]["title"], "November 2026")
        self.assertEqual((page.context["cal"]["prev"], page.context["cal"]["next"]), ("2026-10", "2026-12"))
        self.assertContains(page, 'href="?month=2026-10#monthly-calendar"')
        self.assertContains(page, 'href="?month=2026-12#monthly-calendar"')
        page = self.client.get(reverse("progress"), {"month": "2027-01"})
        self.assertEqual(page.context["cal"]["title"], "January 2027")
        self.assertEqual(self.status(date(2027, 1, 12), month="2027-01"), "")           # upcoming month: no red
        self.assertEqual(self.status(date(2027, 1, 2), month="2027-01"), "rest")

    def test_bad_month_falls_back_to_current_month(self):
        for bad in ("abc", "2026-13", "1999-01", "2026-1"):
            page = self.client.get(reverse("progress"), {"month": bad})
            self.assertEqual(page.context["cal"]["title"], "December 2026", bad)

    def test_legend_is_shown(self):
        page = self.client.get(reverse("progress"))
        for text in ("Workout Completed", "Workout Missed", "Scheduled Rest Day", "Upcoming Day"):
            self.assertContains(page, text)



class MonthlyNutritionOverviewTests(TodayMixin, TestCase):
    def setUp(self):
        self.user = make_user("nut", "lose")
        self.client.force_login(self.user)

    def _meal(self, day, kcal, protein):
        meal = Meal.objects.create(user=self.user, date=day, meal_type="lunch")
        food = Food.objects.filter(owner__isnull=True).first()
        MealItem.objects.create(meal=meal, food=food, quantity=1, grams=100, calories=kcal, protein=protein)

    def _nut(self, query=""):
        with mock.patch("django.utils.timezone.localdate", return_value=MON):
            return self.client.get("/progress/" + query)

    def test_section_below_calendar(self):
        html = self._nut().content.decode()
        self.assertLess(html.index("Monthly Workout Calendar"), html.index("Monthly Nutrition Overview"))
        for gone in ("Weekly adaptation history", "Weigh-in history", "Calories, last 7 days", "Workout days per week",
                     "Weight over time", "Log your weight", "Current weight", "Total change", "BMI"):
            self.assertNotIn(gone, html)

    def test_bars_follow_each_daily_target(self):
        profile = self.user.profile
        kt = adaptive.month_nutrition(self.user, profile, 2026, 12, MON)["kcal_target"]
        pt = adaptive.month_nutrition(self.user, profile, 2026, 12, MON)["protein_target"]
        self._meal(date(2026, 12, 1), kt / 2, pt / 4)
        self._meal(date(2026, 12, 2), kt * 1.5, pt * 1.5)
        nut = self._nut().context["nut"]
        d1, d2, d3 = nut["days"][0], nut["days"][1], nut["days"][2]
        self.assertEqual((d1["kcal_fill"], d1["protein_fill"]), (50, 25))   # independent targets
        self.assertEqual((d2["kcal_pct"], d2["kcal_fill"], d2["kcal_over"]), (150, 100, True))
        self.assertEqual((d3["kcal"], d3["protein"], d3["kcal_fill"], d3["protein_fill"]), (0, 0, 0, 0))
        self.assertContains(self._nut(), f"target {kt} kcal")

    def test_future_days_empty_and_no_data_not_invented(self):
        nut = self._nut("?nutrition_month=2026-11").context["nut"]
        self.assertTrue(all(d["kcal"] == 0 and d["protein"] == 0 and d["kcal_fill"] == 0 for d in nut["days"]))
        self.assertEqual(len(nut["days"]), 30)
        self.assertTrue(self._nut().context["nut"]["days"][-1]["future"])

    def test_navigation_keeps_other_month(self):
        page = self._nut("?month=2026-10&nutrition_month=2026-11")
        self.assertContains(page, "nutrition_month=2026-10")
        self.assertContains(page, "month=2026-10")
        self.assertContains(page, "#monthly-nutrition")

    def test_bad_month_falls_back(self):
        nut = self._nut("?nutrition_month=bogus").context["nut"]
        self.assertEqual(nut["title"], "December 2026")
