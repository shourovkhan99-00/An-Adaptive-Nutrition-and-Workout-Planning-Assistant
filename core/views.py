import calendar
import json
from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from . import adaptive, exercise_rules, level_plans, meals as meal_service
from .forms import (
    CustomFoodForm,
    ProfileForm,
    SignUpForm,
    WeightForm,
    WorkoutLogForm,
)
from .models import (
    MEAL_TYPES,
    AdaptationLog,
    Exercise,
    FoodPortion,
    Meal,
    MealItem,
    Profile,
    WeightEntry,
    WorkoutLog,
)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def get_profile(user):
    return Profile.objects.get_or_create(user=user)[0]


def profile_required(view):
    """Login required, and the profile must be filled in (targets depend on it)."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        profile = get_profile(request.user)
        if not profile.is_complete:
            messages.info(request, "Tell us about yourself first so we can personalise your plan.")
            return redirect("profile")
        request.profile = profile
        return view(request, *args, **kwargs)

    return login_required(wrapper)


def sync_profile_weight(user):
    """Keep profile.weight_kg equal to the most recent weigh-in."""
    latest = WeightEntry.objects.filter(user=user).order_by("-date").first()
    if latest:
        Profile.objects.filter(user=user).update(weight_kg=latest.weight_kg)


def get_day(request):
    raw = request.GET.get("date") or ""
    try:
        return parse_date(raw) or timezone.localdate()
    except ValueError:
        return timezone.localdate()


# --------------------------------------------------------------------------
# authentication
# --------------------------------------------------------------------------
def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            get_profile(user)
            login(request, user)
            messages.success(request, "Welcome to NutriFit! Let's set up your profile.")
            return redirect("profile")
    else:
        form = SignUpForm()
    return render(request, "registration/signup.html", {"form": form})


# --------------------------------------------------------------------------
# profile
# --------------------------------------------------------------------------
@login_required
def profile_view(request):
    profile = get_profile(request.user)
    was_complete = profile.is_complete
    old_goal, old_weight = profile.goal, profile.weight_kg
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=profile)
        if form.is_valid():
            profile = form.save(commit=False)
            if profile.goal != old_goal:
                # A new goal starts a fresh adaptation cycle.
                profile.calorie_adjustment = 0
                profile.last_adapted = None
            profile.save()
            if not was_complete or profile.weight_kg != old_weight:
                WeightEntry.objects.update_or_create(
                    user=request.user,
                    date=timezone.localdate(),
                    defaults={"weight_kg": profile.weight_kg},
                )
            messages.success(request, "Profile saved. Your plan has been updated.")
            return redirect("dashboard")
    else:
        form = ProfileForm(instance=profile)

    return render(
        request,
        "core/profile.html",
        {"form": form, "profile": profile, "nav": "profile", "first_time": not was_complete},
    )


# --------------------------------------------------------------------------
# dashboard
# --------------------------------------------------------------------------
@profile_required
def dashboard(request):
    profile = request.profile
    adapted = adaptive.maybe_adapt(profile)
    if adapted:
        messages.info(request, f"Weekly check-in: {adapted.message}")

    today = timezone.localdate()
    targets = adaptive.macro_targets(profile)
    todays_meals = list(
        Meal.objects.filter(user=request.user, date=today).prefetch_related("items__food").order_by("created_at")
    )
    eaten = adaptive.sum_meals([item for m in todays_meals for item in m.items.all()])
    workouts_today = WorkoutLog.objects.filter(user=request.user, date=today).select_related("exercise")
    burned = int(round(sum(w.calories(profile.weight_kg) for w in workouts_today)))

    done_ids = set(w.exercise_id for w in workouts_today)
    today_muscle, level_sections = level_plans.todays_sections(profile, today, done_ids)
    next_date, next_muscle = level_plans.next_workout(profile, today)
    injuries = adaptive.user_injuries(profile)
    level_plans.annotate_sections(level_sections, injuries)
    all_items = [item for section in level_sections for item in section["exercises"]]
    adherence = adaptive.weekly_adherence(request.user, profile, today)
    # 7-Day Nutrition runs Saturday to Friday: the week that contains today
    week_start = today - timedelta(days=(today.weekday() - 5) % 7)
    week = adaptive.week_summary(request.user, profile, today, start=week_start)

    macros = [
        {"label": "Protein", "eaten": eaten["protein"], "target": targets["protein"], "pct": adaptive.pct(eaten["protein"], targets["protein"])},
        {"label": "Carbs", "eaten": eaten["carbs"], "target": targets["carbs"], "pct": adaptive.pct(eaten["carbs"], targets["carbs"])},
        {"label": "Fat", "eaten": eaten["fat"], "target": targets["fat"], "pct": adaptive.pct(eaten["fat"], targets["fat"])},
    ]
    latest_weight = WeightEntry.objects.filter(user=request.user).order_by("-date").first()
    last_adaptation = AdaptationLog.objects.filter(user=request.user).first()

    ctx = {
        "nav": "dashboard",
        "profile": profile,
        "today": today,
        "targets": targets,
        "eaten": eaten,
        "remaining": targets["calories"] - eaten["calories"],
        "cal_pct": adaptive.pct(eaten["calories"], targets["calories"]),
        "over": eaten["calories"] > targets["calories"] * 1.1,
        "macros": macros,
        "burned": burned,
        "workouts_today": workouts_today,
        "level_sections": level_sections,
        "today_muscle": today_muscle,
        "next_workout_day": next_date.strftime("%A") if next_date else "",
        "next_muscle": next_muscle,
        "injuries": injuries,
        "injury_text": exercise_rules.injury_text(injuries),
        "level_label": level_plans.plan_label(profile),
        "done_count": sum(1 for i in all_items if i["done"]),
        "total_count": len(all_items),
        "all_done": bool(all_items) and all(i["done"] for i in all_items),
        "adherence": adherence,
        "week": week,
        "latest_weight": latest_weight,
        "trend": adaptive.weight_trend(request.user),
        "base_calories": int(round(adaptive.base_calories(profile) / 10.0) * 10),
        "next_check": adaptive.next_adaptation_date(profile),
        "last_adaptation": last_adaptation,
        "meals_today": [{"meal": m, "totals": m.totals(), "count": len(m.items.all())} for m in todays_meals],
    }
    return render(request, "core/dashboard.html", ctx)


# --------------------------------------------------------------------------
# meals: Log meal page (builder + history), quick add
# --------------------------------------------------------------------------
@profile_required
@ensure_csrf_cookie
def meal_log(request):
    """Meal builder (filled in by static/js/meal_builder.js) plus the meal history for one day."""
    profile = request.profile
    today = timezone.localdate()
    day = min(get_day(request), today)
    targets = adaptive.macro_targets(profile)
    day_meals = list(
        Meal.objects.filter(user=request.user, date=day).prefetch_related("items__food").order_by("created_at")
    )
    order = {code: i for i, (code, _) in enumerate(MEAL_TYPES)}
    day_meals.sort(key=lambda m: (order[m.meal_type], m.created_at))
    totals = adaptive.sum_meals([item for m in day_meals for item in m.items.all()])
    remaining = {k: targets[k] - totals[k] for k in targets}
    ctx = {
        "nav": "meal_log",
        "today": today,
        "default_meal_type": meal_service.default_meal_type(),
        "meal_types": MEAL_TYPES,
        "custom_form": CustomFoodForm(),
        "initial_query": request.GET.get("q", "")[:80],
        # meal history for the selected day
        "day": day,
        "prev_day": day - timedelta(days=1),
        "next_day": day + timedelta(days=1),
        "is_today": day == today,
        "meals": [{"meal": m, "totals": m.totals(), "items": list(m.items.all())} for m in day_meals],
        "totals": totals,
        "targets": targets,
        "remaining": remaining,
        "cal_pct": adaptive.pct(totals["calories"], targets["calories"]),
        "macros": [
            {"label": "Protein", "eaten": totals["protein"], "target": targets["protein"], "pct": adaptive.pct(totals["protein"], targets["protein"])},
            {"label": "Carbs", "eaten": totals["carbs"], "target": targets["carbs"], "pct": adaptive.pct(totals["carbs"], targets["carbs"])},
            {"label": "Fat", "eaten": totals["fat"], "target": targets["fat"], "pct": adaptive.pct(totals["fat"], targets["fat"])},
        ],
        "suggestions": adaptive.suggest_foods(request.user, profile, remaining),
    }
    return render(request, "core/meal_log.html", ctx)


@profile_required
@require_GET
def food_search(request):
    foods, total = meal_service.search_foods(request.user, request.GET.get("q", ""), request.profile.diet)
    return JsonResponse(
        {
            "count": total,
            "shown": len(foods),
            "results": [meal_service.serialize_food(f) for f in foods],
        }
    )


@profile_required
@require_POST
def meal_save(request):
    """Save a meal. Nutrition is recalculated here; totals sent by the browser are ignored."""
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return JsonResponse({"ok": False, "error": "The meal could not be read. Please try again."}, status=400)
    try:
        meal, totals = meal_service.save_meal(request.user, payload)
    except meal_service.MealError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    messages.success(
        request, f"Saved {meal.title.lower()}: {round(totals['calories'])} kcal from {meal.items.count()} food(s)."
    )
    return JsonResponse(
        {
            "ok": True,
            "totals": totals,
            "redirect": f"{reverse('meal_log')}?date={meal.date.isoformat()}",
        }
    )


@profile_required
@require_POST
def meal_quick_add(request):
    """One-tap add of a single food (used by the suggestions and the daily meal plan)."""
    day = parse_date(request.POST.get("date", "") or "") or timezone.localdate()
    payload = {
        "meal_type": request.POST.get("meal_type", "snack"),
        "date": day.isoformat(),
        "items": [{"food": request.POST.get("food"), "quantity": request.POST.get("grams"), "unit": "g"}],
    }
    try:
        meal, totals = meal_service.save_meal(request.user, payload)
        messages.success(request, f"Added to {meal.get_meal_type_display().lower()}: {round(totals['calories'])} kcal.")
    except (meal_service.MealError, TypeError, ValueError) as exc:
        messages.error(request, str(exc) or "That food could not be added.")
    return redirect(f"{reverse('meal_log')}?date={day.isoformat()}")


@profile_required
@require_POST
def meal_delete(request, pk):
    meal = get_object_or_404(Meal, pk=pk, user=request.user)
    day = meal.date
    meal.delete()
    messages.success(request, "Meal removed.")
    return redirect(f"{reverse('meal_log')}?date={day.isoformat()}")


@profile_required
@require_POST
def custom_food_add(request):
    form = CustomFoodForm(request.POST)
    if form.is_valid():
        food = form.save(commit=False)
        food.owner = request.user
        food.category = "snack"
        food.source = "custom"
        food.save()
        grams = form.cleaned_data.get("serving_g")
        if grams:
            label = form.cleaned_data.get("serving_label") or "1 serving"
            FoodPortion.objects.create(food=food, label=f"{label} ({grams:g} g)", grams=grams, is_default=True)
        messages.success(request, f"'{food.name}' was added to your foods. Search for it to add it to a meal.")
        return redirect(f"{reverse('meal_log')}?q={food.name[:80]}")
    problems = "; ".join(f"{f}: {' '.join(e)}" for f, e in form.errors.items())
    messages.error(request, f"Could not save the food. {problems}")
    return redirect("meal_log")


# --------------------------------------------------------------------------
# workouts
# --------------------------------------------------------------------------
@profile_required
def workouts(request):
    profile = request.profile
    today = timezone.localdate()

    if request.method == "POST":
        form = WorkoutLogForm(request.POST, profile=profile)
        if form.is_valid():
            log = form.save(commit=False)
            log.user = request.user
            log.save()
            messages.success(request, f"Logged {log.exercise.name}. Nice work!")
            return redirect("workouts")
    else:
        initial = {"date": today, "sets": 3, "reps": 10, "weight_kg": 0, "duration_min": 0}
        ex_id = request.GET.get("ex")
        if ex_id and ex_id.isdigit() and Exercise.objects.filter(pk=ex_id).exists():
            initial["exercise"] = int(ex_id)
            for key, field in (("sets", "sets"), ("reps", "reps"), ("weight", "weight_kg"), ("minutes", "duration_min")):
                value = request.GET.get(key)
                try:
                    if value is not None:
                        initial[field] = float(value) if field == "weight_kg" else int(float(value))
                except ValueError:
                    pass
        form = WorkoutLogForm(initial=initial, profile=profile)

    adherence = adaptive.weekly_adherence(request.user, profile, today)
    injuries = adaptive.user_injuries(profile)
    done_today = set(WorkoutLog.objects.filter(user=request.user, date=today).values_list("exercise_id", flat=True))
    schedule = level_plans.week_schedule(profile, adherence["week_start"], done_today)
    for day in schedule:
        if day["sections"]:
            level_plans.annotate_sections(day["sections"], injuries)
    # The "This week" strip runs Saturday to Friday.
    strip_start = today - timedelta(days=(today.weekday() - 5) % 7)
    strip_done = set(WorkoutLog.objects.filter(
        user=request.user, date__gte=strip_start, date__lte=min(today, strip_start + timedelta(days=6))
    ).values_list("date", flat=True))
    week_days = [
        {
            "date": d["date"],
            "short": d["date"].strftime("%a"),
            "muscle": d["muscle"],
            "is_today": d["date"] == today,
            "done": d["date"] in strip_done,
        }
        for d in level_plans.week_schedule(profile, strip_start)
    ]
    today_day = schedule[today.weekday()]
    next_date, next_muscle = level_plans.next_workout(profile, today)
    training = adaptive.training_weekdays(profile)
    rest_names = ", ".join(calendar.day_name[i] for i in range(7) if i not in training)
    recent = list(WorkoutLog.objects.filter(user=request.user).select_related("exercise")[:20])
    for w in recent:
        w.kcal = int(round(w.calories(profile.weight_kg)))

    ctx = {
        "nav": "workouts",
        "form": form,
        "schedule": schedule,
        "today_muscle": today_day["muscle"],
        "today_sections": today_day["sections"],
        "done_count": sum(1 for sec in today_day["sections"] for i in sec["exercises"] if i["done"]),
        "total_count": sum(len(sec["exercises"]) for sec in today_day["sections"]),
        "all_done": bool(today_day["sections"]) and all(i["done"] for sec in today_day["sections"] for i in sec["exercises"]),
        "next_workout_day": next_date.strftime("%A") if next_date else "",
        "next_muscle": next_muscle,
        "today_weekday": today.weekday(),
        "level_label": level_plans.plan_label(profile),
        "workout_days_count": len(training),
        "rest_names": rest_names,
        "week_days": week_days,
        "adherence": adherence,
        "recent": recent,
        "profile": profile,
        "injuries": adaptive.user_injuries(profile),
        "injury_text": exercise_rules.injury_text(adaptive.user_injuries(profile)),
        "skipped_count": len(adaptive.skipped_for_injury(profile)),
        "safe_library": adaptive.safe_library(profile) if profile.injuries else {},
    }
    return render(request, "core/workouts.html", ctx)


def _back(request):
    """Go back to the Workouts page when the tick came from there, otherwise to the Dashboard."""
    return redirect("workouts" if request.POST.get("next") == "workouts" else "dashboard")


def _todays_entries(request):
    """Today's checklist rows: only the muscle group scheduled today, at the Profile's fitness level."""
    today = timezone.localdate()
    _, sections = level_plans.todays_sections(request.profile, today)
    return today, level_plans.flat_rows(sections)


@profile_required
@require_POST
def workout_toggle(request):
    """Tick / untick one exercise of today's plan. Only exercises in today's plan are accepted."""
    today, rows = _todays_entries(request)
    ex_id = request.POST.get("exercise", "")
    row = next((r for r in rows if str(r[0].pk) == ex_id), None)
    if row is None:
        messages.error(request, "That exercise is not part of today's workout.")
        return _back(request)
    ex, sets, reps, weight, minutes = row
    existing = WorkoutLog.objects.filter(user=request.user, exercise=ex, date=today)
    if existing.exists():
        existing.delete()
    else:
        WorkoutLog.objects.create(
            user=request.user, exercise=ex, date=today, sets=sets, reps=reps, weight_kg=weight, duration_min=minutes
        )
    return _back(request)


@profile_required
@require_POST
def workout_complete_all(request):
    """Mark every exercise of today's plan as done (exercises already ticked are not logged twice)."""
    today, rows = _todays_entries(request)
    if not rows:
        messages.info(request, "Today is a rest day. There is nothing to mark as done.")
        return _back(request)
    done = set(WorkoutLog.objects.filter(user=request.user, date=today).values_list("exercise_id", flat=True))
    new = [
        WorkoutLog(user=request.user, exercise=ex, date=today, sets=sets, reps=reps, weight_kg=weight, duration_min=minutes)
        for ex, sets, reps, weight, minutes in rows
        if ex.pk not in done
    ]
    WorkoutLog.objects.bulk_create(new)
    messages.success(request, "All of today's workout is done. Great job!")
    return _back(request)


@profile_required
@require_POST
def workout_delete(request, pk):
    get_object_or_404(WorkoutLog, pk=pk, user=request.user).delete()
    messages.success(request, "Workout entry removed.")
    return redirect("workouts")


# --------------------------------------------------------------------------
# progress
# --------------------------------------------------------------------------
@profile_required
def progress(request):
    profile = request.profile
    if request.method == "POST":
        form = WeightForm(request.POST)
        if form.is_valid():
            WeightEntry.objects.update_or_create(
                user=request.user,
                date=form.cleaned_data["date"],
                defaults={"weight_kg": form.cleaned_data["weight_kg"]},
            )
            sync_profile_weight(request.user)
            messages.success(request, "Weight saved.")
            return redirect("progress")
    else:
        latest = WeightEntry.objects.filter(user=request.user).order_by("-date").first()
        form = WeightForm(initial={"date": timezone.localdate(), "weight_kg": latest.weight_kg if latest else profile.weight_kg})

    entries = list(WeightEntry.objects.filter(user=request.user).order_by("date"))
    start_w = entries[0].weight_kg if entries else None
    cur_w = entries[-1].weight_kg if entries else None
    change = round(cur_w - start_w, 1) if entries else None
    height_m = (profile.height_cm or 0) / 100
    bmi = round(cur_w / (height_m ** 2), 1) if entries and height_m else None

    week = adaptive.week_summary(request.user, profile)
    logged_days = [d["eaten"] for d in week if d["eaten"] > 0]
    four_weeks = []
    today = timezone.localdate()
    this_monday = today - timedelta(days=today.weekday())
    for i in range(3, -1, -1):
        start = this_monday - timedelta(weeks=i)
        end = start + timedelta(days=6)
        count = (
            WorkoutLog.objects.filter(user=request.user, date__gte=start, date__lte=end)
            .values("date")
            .distinct()
            .count()
        )
        four_weeks.append({"label": start.strftime("%d %b"), "count": count, "pct": adaptive.pct(count, profile.days_per_week)})

    ctx = {
        "nav": "progress",
        "form": form,
        "entries_desc": list(reversed(entries))[:30],
        "chart": adaptive.weight_chart(entries[-60:]),
        "start_w": start_w,
        "cur_w": cur_w,
        "change": change,
        "bmi": bmi,
        "trend": adaptive.weight_trend(request.user),
        "week": week,
        "avg_cal": int(round(sum(logged_days) / len(logged_days))) if logged_days else None,
        "target": adaptive.target_calories(profile),
        "four_weeks": four_weeks,
        "cal": _month_calendar_context(request, profile, today),
        "nut": _month_nutrition_context(request, profile, today),
        "adaptations": AdaptationLog.objects.filter(user=request.user)[:10],
        "next_check": adaptive.next_adaptation_date(profile),
        "profile": profile,
        "goal_label": profile.get_goal_display(),
    }
    return render(request, "core/progress.html", ctx)


def _month_from_query(request, name, today):
    """The month asked for in ?<name>=YYYY-MM, otherwise the current month."""
    year, month = today.year, today.month
    raw = request.GET.get(name, "")
    if len(raw) == 7 and raw[4] == "-" and raw[:4].isdigit() and raw[5:].isdigit() and 1 <= int(raw[5:]) <= 12 and 2000 <= int(raw[:4]) <= 2100:
        year, month = int(raw[:4]), int(raw[5:])
    return year, month


def _month_navigation(request, name, year, month, anchor):
    """Previous / next month (as YYYY-MM) and links that change only this section's month."""
    prev_year, prev_month = (year, month - 1) if month > 1 else (year - 1, 12)
    next_year, next_month = (year, month + 1) if month < 12 else (year + 1, 1)
    prev = f"{prev_year}-{prev_month:02d}" if prev_year >= 2000 else ""
    nxt = f"{next_year}-{next_month:02d}" if next_year <= 2100 else ""

    def link(value):
        query = request.GET.copy()
        query[name] = value
        return f"?{query.urlencode()}#{anchor}" if value else ""

    return {"prev": prev, "next": nxt, "prev_url": link(prev), "next_url": link(nxt)}


def _month_calendar_context(request, profile, today):
    """The month shown in the Progress calendar: ?month=YYYY-MM, otherwise the current month."""
    year, month = _month_from_query(request, "month", today)
    return {
        "title": f"{calendar.month_name[month]} {year}",
        "days": ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"],
        "weeks": level_plans.month_calendar(request.user, profile, year, month, today),
        "is_current": (year, month) == (today.year, today.month),
        **_month_navigation(request, "month", year, month, "monthly-calendar"),
    }


def _month_nutrition_context(request, profile, today):
    """The month shown in Monthly Nutrition Overview: ?nutrition_month=YYYY-MM, otherwise the current month."""
    year, month = _month_from_query(request, "nutrition_month", today)
    return {
        "title": f"{calendar.month_name[month]} {year}",
        **adaptive.month_nutrition(request.user, profile, year, month, today),
        **_month_navigation(request, "nutrition_month", year, month, "monthly-nutrition"),
    }


@profile_required
@require_POST
def weight_delete(request, pk):
    get_object_or_404(WeightEntry, pk=pk, user=request.user).delete()
    sync_profile_weight(request.user)
    messages.success(request, "Weight entry removed.")
    return redirect("progress")
