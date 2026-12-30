"""
The "adaptive" brain of NutriFit.

* Calories & macros are calculated from the profile (Mifflin-St Jeor + activity + goal).
* Every 7 days the app looks at the real weight trend and nudges the calorie
  target up or down (weekly check-in) so the plan follows what the body does.
* The weekly workout plan is built from goal, experience, equipment and days/week,
  and each exercise gets a progressive-overload suggestion based on the last log.
* The meal planner builds a day of meals around the current calorie target.
"""
import calendar
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import urlencode

from django.db.models import Q
from django.utils import timezone

from . import exercise_rules
from .models import AdaptationLog, Exercise, Food, MealItem, WeightEntry, WorkoutLog

# --------------------------------------------------------------------------
# Calories and macros
# --------------------------------------------------------------------------
ACTIVITY_FACTORS = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
}
GOAL_DELTA = {"lose": -500, "maintain": 0, "gain": 300}
PROTEIN_PER_KG = {"lose": 2.0, "maintain": 1.6, "gain": 1.8}
MIN_CALORIES = {"M": 1500, "F": 1200}
MAX_ADJUSTMENT = 500
ADAPT_INTERVAL_DAYS = 7


def calc_bmr(p):
    """Mifflin-St Jeor equation."""
    base = 10 * p.weight_kg + 6.25 * p.height_cm - 5 * p.age
    return base + (5 if p.sex == "M" else -161)


def calc_tdee(p):
    return calc_bmr(p) * ACTIVITY_FACTORS.get(p.activity_level, 1.375)


def base_calories(p):
    """Calories from the formula, before any adaptive adjustment."""
    return calc_tdee(p) + GOAL_DELTA.get(p.goal, 0)


def target_calories(p):
    value = base_calories(p) + p.calorie_adjustment
    value = max(value, MIN_CALORIES.get(p.sex, 1200))
    return int(round(value / 10.0) * 10)


def macro_targets(p):
    cal = target_calories(p)
    protein = round(p.weight_kg * PROTEIN_PER_KG.get(p.goal, 1.6))
    fat = round(cal * 0.25 / 9)
    carbs = max(0, round((cal - protein * 4 - fat * 9) / 4))
    return {"calories": cal, "protein": protein, "carbs": carbs, "fat": fat}


def sum_meals(logs):
    totals = {"calories": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
    for log in logs:
        totals["calories"] += log.calories
        totals["protein"] += log.protein
        totals["carbs"] += log.carbs
        totals["fat"] += log.fat
    return {k: int(round(v)) for k, v in totals.items()}


def pct(value, target):
    if not target:
        return 0
    return max(0, min(100, int(round(value * 100 / target))))


# --------------------------------------------------------------------------
# Weekly adaptation from weight trend
# --------------------------------------------------------------------------
def weight_trend(user, days=28):
    """Least-squares weight change in kg/week over the last `days`, or None."""
    since = timezone.localdate() - timedelta(days=days)
    entries = list(WeightEntry.objects.filter(user=user, date__gte=since).order_by("date"))
    if len(entries) < 2:
        return None
    first = entries[0].date
    if (entries[-1].date - first).days < 6:
        return None
    xs = [(e.date - first).days for e in entries]
    ys = [e.weight_kg for e in entries]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    denom = sum((x - mx) ** 2 for x in xs)
    if denom == 0:
        return None
    slope_per_day = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom
    return slope_per_day * 7


def decide_adjustment(goal, rate):
    """Return (calorie_step, explanation) for a weekly weight change `rate` (kg/week)."""
    if goal == "lose":
        if rate > -0.2:
            return -150, "Weight is dropping slower than planned, so your calorie target was reduced by 150 kcal."
        if rate < -1.0:
            return 150, "Weight is dropping faster than is healthy, so your calorie target was raised by 150 kcal."
        return 0, "You are losing weight at a healthy pace. Target unchanged."
    if goal == "gain":
        if rate < 0.1:
            return 150, "Weight gain is slower than planned, so your calorie target was raised by 150 kcal."
        if rate > 0.75:
            return -150, "Weight is rising faster than ideal, so your calorie target was reduced by 150 kcal."
        return 0, "You are gaining at a good pace. Target unchanged."
    if rate > 0.3:
        return -100, "Weight is creeping up, so your calorie target was reduced by 100 kcal."
    if rate < -0.3:
        return 100, "Weight is drifting down, so your calorie target was raised by 100 kcal."
    return 0, "Your weight is stable. Target unchanged."


def next_adaptation_date(p):
    if p.last_adapted is None:
        return None
    return p.last_adapted + timedelta(days=ADAPT_INTERVAL_DAYS)


def maybe_adapt(profile):
    """Run the weekly check-in if it is due and there is enough weight data."""
    today = timezone.localdate()
    if profile.last_adapted and (today - profile.last_adapted).days < ADAPT_INTERVAL_DAYS:
        return None
    rate = weight_trend(profile.user)
    if rate is None:
        return None
    step, message = decide_adjustment(profile.goal, rate)
    old = profile.calorie_adjustment
    new = max(-MAX_ADJUSTMENT, min(MAX_ADJUSTMENT, old + step))
    log = AdaptationLog.objects.create(
        user=profile.user,
        date=today,
        weekly_change_kg=round(rate, 2),
        old_adjustment=old,
        new_adjustment=new,
        message=message,
    )
    profile.calorie_adjustment = new
    profile.last_adapted = today
    profile.save(update_fields=["calorie_adjustment", "last_adapted"])
    return log


def weight_chart(entries, width=640, height=240, pad_l=44, pad_r=16, pad_t=16, pad_b=28):
    """Pre-computed SVG geometry for the weight line chart (no JS libraries needed)."""
    if len(entries) < 2:
        return None
    d0 = entries[0].date
    span = max((entries[-1].date - d0).days, 1)
    weights = [e.weight_kg for e in entries]
    lo, hi = min(weights), max(weights)
    if hi - lo < 1:
        mid = (hi + lo) / 2
        lo, hi = mid - 1, mid + 1
    else:
        lo, hi = lo - 0.5, hi + 0.5

    def sx(d):
        return pad_l + (d - d0).days / span * (width - pad_l - pad_r)

    def sy(w):
        return pad_t + (hi - w) / (hi - lo) * (height - pad_t - pad_b)

    pts = [(sx(e.date), sy(e.weight_kg), e) for e in entries]
    ticks = []
    for i in range(5):
        v = lo + (hi - lo) * i / 4
        ticks.append({"y": f"{sy(v):.1f}", "label": f"{v:.1f}"})
    return {
        "width": width,
        "height": height,
        "points": " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts),
        "dots": [
            {"x": f"{x:.1f}", "y": f"{y:.1f}", "label": f"{e.date:%d %b}: {e.weight_kg:g} kg"}
            for x, y, e in pts
        ],
        "ticks": ticks,
        "left": str(pad_l),
        "right": str(width - pad_r),
        "label_y": str(height - 8),
        "x_start": f"{entries[0].date:%d %b}",
        "x_end": f"{entries[-1].date:%d %b}",
    }


def week_summary(user, profile, today=None, days=7, start=None):
    """Per-day calories eaten/burned for the last `days` days (or `days` days from `start`)."""
    today = today or timezone.localdate()
    if start is None:
        start = today - timedelta(days=days - 1)
    end = start + timedelta(days=days - 1)
    target = target_calories(profile)
    protein_target = macro_targets(profile)["protein"]
    eaten = defaultdict(float)
    protein = defaultdict(float)
    for item in MealItem.objects.filter(
        meal__user=user, meal__date__gte=start, meal__date__lte=end
    ).select_related("meal"):
        eaten[item.meal.date] += item.calories
        protein[item.meal.date] += item.protein
    burned = defaultdict(float)
    for w in WorkoutLog.objects.filter(user=user, date__gte=start, date__lte=end).select_related("exercise"):
        burned[w.date] += w.calories(profile.weight_kg)
    rows = []
    for i in range(days):
        d = start + timedelta(days=i)
        c = int(round(eaten[d]))
        rows.append(
            {
                "date": d,
                "label": d.strftime("%a"),
                "eaten": c,
                "protein": int(round(protein[d])),
                "protein_pct": pct(protein[d], protein_target),
                "burned": int(round(burned[d])),
                "pct": pct(c, target),
                "over": c > target * 1.1,
                "is_today": d == today,
                "future": d > today,
            }
        )
    return rows


# --------------------------------------------------------------------------
# Meals
# --------------------------------------------------------------------------
CURATED_SOURCES = ("global", "bd")     # the hand-checked built-in foods; imported datasets are search-only


def foods_for(user, diet="any", include_custom=True, curated_only=False):
    """Foods the user may use, filtered by their diet preference.

    curated_only=True limits built-in foods to the small hand-checked list (used for the
    automatic suggestions and meal plan, so a 7,000-food import cannot fill them with odd items).
    """
    built_in = Q(owner__isnull=True)
    if curated_only:
        built_in &= Q(source__in=CURATED_SOURCES)
    q = built_in
    if include_custom:
        q |= Q(owner=user)
    qs = Food.objects.filter(q).prefetch_related("portions")
    if diet == "vegan":
        qs = qs.filter(diet="vegan")
    elif diet == "vegetarian":
        qs = qs.filter(diet__in=["vegan", "vegetarian"])
    return qs


def per_serving(food):
    """Nutrition of one default serving of `food`."""
    n = food.nutrition_for(food.serving_g)
    return {k: v for k, v in n.items()}


def suggest_foods(user, profile, remaining, limit=6):
    """Servings that fit in what is left of today's calories (protein-dense first if protein is lacking)."""
    left = remaining["calories"]
    if left <= 40:
        return []
    rows = []
    for f in foods_for(user, profile.diet, curated_only=True):
        n = per_serving(f)
        if 30 <= n["calories"] <= left:
            rows.append({
                "food": f,
                "label": f.serving_label,
                "grams": f.serving_g,
                "calories": int(round(n["calories"])),
                "protein": int(round(n["protein"])),
                "density": n["protein"] / max(n["calories"], 1),
            })
    if remaining["protein"] > 10:
        rows.sort(key=lambda r: (-r["density"], r["food"].name))
    else:
        rows.sort(key=lambda r: (r["calories"], r["food"].name))
    return rows[:limit]


MEAL_SPLIT = [("breakfast", 0.25), ("lunch", 0.35), ("dinner", 0.30), ("snack", 0.10)]
MEAL_ROLES = {
    "main": {"protein", "meal", "dairy"},
    "carb": {"carb"},
    "side": {"vegetable", "fruit", "fat"},
}
ROLE_SHARE = {"main": 0.5, "carb": 0.35, "side": 0.15}
SNACK_CATEGORIES = {"snack", "fruit", "dairy", "fat"}


def _servings_for(food, budget):
    kcal = per_serving(food)["calories"]
    if kcal <= 0:
        return 1.0
    s = round(budget / kcal * 2) / 2
    return float(max(0.5, min(3.0, s)))


def build_meal_plan(user, profile, day):
    """A full day of meals sized to the calorie target; changes a little every day."""
    target = target_calories(profile)
    foods = list(foods_for(user, profile.diet, include_custom=False, curated_only=True).order_by("id"))
    seed = day.toordinal()
    plan = []
    for mi, (meal, share) in enumerate(MEAL_SPLIT):
        budget = target * share
        candidates = [f for f in foods if meal in f.meal_list()]
        items = []
        if meal == "snack":
            pool = [f for f in candidates if f.category in SNACK_CATEGORIES]
            if pool:
                f = pool[(seed + mi) % len(pool)]
                items.append((f, _servings_for(f, budget)))
        else:
            roles = []
            for ri, (role, cats) in enumerate(MEAL_ROLES.items()):
                pool = [f for f in candidates if f.category in cats]
                if pool:
                    roles.append((role, ri, pool))
            total_share = sum(ROLE_SHARE[r] for r, _, _ in roles) or 1
            for role, ri, pool in roles:
                f = pool[(seed + mi + ri) % len(pool)]
                items.append((f, _servings_for(f, budget * ROLE_SHARE[role] / total_share)))
        rows = [
            {
                "food": f,
                "servings": s,
                "label": f.serving_label,
                "grams": int(round(f.serving_g * s)),
                "calories": int(round(per_serving(f)["calories"] * s)),
                "protein": int(round(per_serving(f)["protein"] * s)),
            }
            for f, s in items
        ]
        plan.append(
            {
                "meal": meal,
                "label": meal.capitalize(),
                "items": rows,
                "calories": sum(r["calories"] for r in rows),
                "protein": sum(r["protein"] for r in rows),
            }
        )
    return plan


# --------------------------------------------------------------------------
# Workouts
# --------------------------------------------------------------------------
LEVEL_ORDER = {"beginner": 0, "intermediate": 1, "advanced": 2}
TRAIN_WEEKDAYS = {2: [0, 3], 3: [0, 2, 4], 4: [0, 1, 3, 4], 5: [0, 1, 2, 3, 4], 6: [0, 1, 2, 3, 4, 5]}

WEEKDAY_CHOICES = [
    ("0", "Monday"), ("1", "Tuesday"), ("2", "Wednesday"), ("3", "Thursday"),
    ("4", "Friday"), ("5", "Saturday"), ("6", "Sunday"),
]


def parse_rest_days(value):
    """'5,6' -> [5, 6] (anything that is not a weekday number 0-6 is dropped)."""
    days = []
    for part in (value or "").split(","):
        part = part.strip()
        if part.isdigit() and 0 <= int(part) <= 6 and int(part) not in days:
            days.append(int(part))
    return sorted(days)


def training_weekdays(profile):
    """The weekdays (Monday = 0) on which the user trains.

    If the user picked rest days in the Profile, every other day is a workout day.
    If they have not picked any, fall back to the "workout days per week" setting.
    """
    rest = parse_rest_days(profile.rest_days)
    if rest:
        return [d for d in range(7) if d not in rest]
    elif profile.days_per_week in TRAIN_WEEKDAYS:
        return TRAIN_WEEKDAYS[profile.days_per_week]
    else:
        return TRAIN_WEEKDAYS[3]

SPLITS = {
    2: [
        ("Full Body A", [("legs", 2), ("chest", 1), ("back", 1), ("core", 1)]),
        ("Full Body B", [("legs", 1), ("shoulders", 1), ("back", 1), ("arms", 1), ("core", 1)]),
    ],
    3: [
        ("Full Body A", [("legs", 1), ("chest", 1), ("back", 1), ("core", 1)]),
        ("Full Body B", [("legs", 1), ("shoulders", 1), ("back", 1), ("arms", 1)]),
        ("Full Body C", [("legs", 1), ("chest", 1), ("back", 1), ("shoulders", 1), ("core", 1)]),
    ],
    4: [
        ("Upper Body A", [("chest", 2), ("back", 2), ("shoulders", 1), ("arms", 1)]),
        ("Lower Body A", [("legs", 3), ("core", 2)]),
        ("Upper Body B", [("shoulders", 2), ("back", 1), ("chest", 1), ("arms", 2)]),
        ("Lower Body B", [("legs", 3), ("core", 1)]),
    ],
    5: [
        ("Push", [("chest", 2), ("shoulders", 1), ("arms", 1)]),
        ("Pull", [("back", 2), ("arms", 1), ("core", 1)]),
        ("Legs", [("legs", 3), ("core", 1)]),
        ("Upper Body", [("chest", 1), ("back", 1), ("shoulders", 1), ("arms", 1)]),
        ("Lower Body + Core", [("legs", 2), ("core", 2)]),
    ],
    6: [
        ("Push A", [("chest", 2), ("shoulders", 1), ("arms", 1)]),
        ("Pull A", [("back", 2), ("arms", 1), ("core", 1)]),
        ("Legs A", [("legs", 3), ("core", 1)]),
        ("Push B", [("shoulders", 2), ("chest", 1), ("arms", 1)]),
        ("Pull B", [("back", 2), ("arms", 1), ("core", 1)]),
        ("Legs B", [("legs", 3), ("core", 1)]),
    ],
}


def prescription(experience, goal):
    """(sets, low reps, high reps) for the user's level and goal."""
    sets, lo, hi = {"beginner": (3, 10, 12), "intermediate": (4, 8, 12), "advanced": (4, 6, 10)}[experience]
    if goal == "gain":
        lo, hi = max(lo - 2, 5), hi - 2      # heavier, fewer reps
    elif goal == "lose":
        lo, hi = lo + 2, hi + 2              # lighter, more reps, more work per session
    return sets, lo, hi


def timed_range(experience):
    return {"beginner": (20, 30), "intermediate": (30, 45), "advanced": (45, 60)}[experience]


def _fmt(x):
    return f"{x:g}"


def progression(exercise, last, lo, hi):
    """Progressive-overload suggestion based on the most recent log of this exercise."""
    unit = "sec" if exercise.timed else "reps"
    if last is None:
        return {"weight": None, "note": "First time: start light and focus on clean form."}
    w = last.weight_kg
    done = f"Last: {last.sets} x {last.reps} {unit}" + (f" @ {_fmt(w)} kg" if w > 0 else "")
    if w > 0:
        step = 5.0 if exercise.muscle_group == "legs" else 2.5
        if last.reps >= hi:
            new = w + step
            return {"weight": new, "note": f"{done}. Top of the range hit, go up to {_fmt(new)} kg."}
        if last.reps < lo:
            new = round(w * 0.95 * 2) / 2
            return {"weight": new, "note": f"{done}. Reps were below range, drop to {_fmt(new)} kg and build back up."}
        return {"weight": w, "note": f"{done}. Stay at {_fmt(w)} kg and aim for {hi} reps."}
    bump = 5 if exercise.timed else 2
    if last.reps >= hi:
        return {"weight": None, "note": f"{done}. Range topped, aim for {last.reps + bump} {unit} or a harder variation."}
    target = min(hi, last.reps + (5 if exercise.timed else 1))
    return {"weight": None, "note": f"{done}. Aim for {target} {unit}."}


def user_injuries(profile):
    return exercise_rules.parse_injuries(profile.injuries)


def safe_exercises(profile, queryset=None):
    """Exercises this user can do given their injuries (all of them when there are none)."""
    injuries = user_injuries(profile)
    exercises = list(queryset if queryset is not None else Exercise.objects.all())
    return [e for e in exercises if exercise_rules.is_safe(e.name, injuries)]


def _pool(muscle, profile, strength):
    allowed = {"gym": None, "home": {"bodyweight", "dumbbell"}, "bodyweight": {"bodyweight"}}[profile.equipment]
    level = LEVEL_ORDER[profile.experience]
    injuries = user_injuries(profile)
    # Injury filter first: an unsafe exercise is never used, not even as a fallback.
    base = [
        e for e in strength
        if e.muscle_group == muscle and exercise_rules.is_safe(e.name, injuries)
    ]

    def equipment_ok(e):
        return allowed is None or e.equipment in allowed

    def level_ok(e):
        return LEVEL_ORDER[e.difficulty] <= level

    for rule in (lambda e: equipment_ok(e) and level_ok(e), equipment_ok, lambda e: True):
        pool = [e for e in base if rule(e)]
        if pool:
            if injuries:
                # injured: easiest, most controlled moves first
                return sorted(pool, key=lambda e: (LEVEL_ORDER[e.difficulty], e.name))
            return sorted(pool, key=lambda e: (-LEVEL_ORDER[e.difficulty], e.name))
    return []


def skipped_for_injury(profile):
    """Names of exercises left out of the plan because of the user's injuries."""
    injuries = user_injuries(profile)
    if not injuries:
        return []
    return [e.name for e in Exercise.objects.all() if not exercise_rules.is_safe(e.name, injuries)]


def safe_library(profile):
    """Injury-safe exercises grouped by muscle group (shown on the Workouts page)."""
    groups = {}
    for e in safe_exercises(profile, Exercise.objects.order_by("muscle_group", "difficulty", "name")):
        groups.setdefault(e.get_muscle_group_display(), []).append(e)
    return groups


def latest_logs(user):
    latest = {}
    for log in WorkoutLog.objects.filter(user=user).select_related("exercise").order_by("-date", "-id"):
        latest.setdefault(log.exercise_id, log)
    return latest


def build_weekly_plan(user, profile):
    """Weekly plan: list of training days with exercises, targets and progression hints."""
    n = profile.days_per_week if profile.days_per_week in SPLITS else 3
    strength = list(Exercise.objects.exclude(muscle_group="cardio"))
    level = LEVEL_ORDER[profile.experience]
    injuries = user_injuries(profile)
    cardio = [
        e for e in Exercise.objects.filter(muscle_group="cardio")
        if LEVEL_ORDER[e.difficulty] <= level and exercise_rules.is_safe(e.name, injuries)
    ]
    if injuries:
        cardio.sort(key=lambda e: (LEVEL_ORDER[e.difficulty], e.name))
    cardio_minutes = {"lose": 20, "maintain": 10, "gain": 0}[profile.goal]
    sets, lo, hi = prescription(profile.experience, profile.goal)
    t_lo, t_hi = timed_range(profile.experience)
    latest = latest_logs(user)

    plan = []
    for i, ((name, groups), weekday) in enumerate(zip(SPLITS[n], TRAIN_WEEKDAYS[n])):
        items, used = [], set()
        for gi, (muscle, count) in enumerate(groups):
            pool = _pool(muscle, profile, strength)
            if not pool:
                continue
            start, picked = (i + gi) % len(pool), 0
            for k in range(len(pool)):
                ex = pool[(start + k) % len(pool)]
                if ex.id in used:
                    continue
                used.add(ex.id)
                r_lo, r_hi = (t_lo, t_hi) if ex.timed else (lo, hi)
                hint = progression(ex, latest.get(ex.id), r_lo, r_hi)
                query = urlencode(
                    {"ex": ex.id, "sets": sets, "reps": r_hi, "weight": _fmt(hint["weight"] or 0)}
                )
                items.append(
                    {
                        "exercise": ex,
                        "sets": sets,
                        "lo": r_lo,
                        "hi": r_hi,
                        "unit": "sec" if ex.timed else "reps",
                        "hint": hint["note"],
                        "weight": hint["weight"] or 0,
                        "log_query": query,
                    }
                )
                picked += 1
                if picked == count:
                    break
        cardio_item = None
        day_cardio_minutes = cardio_minutes
        if not items and cardio:
            day_cardio_minutes = 20          # nothing else is safe today: keep it to gentle cardio
        if day_cardio_minutes and cardio:
            c = cardio[i % len(cardio)]
            cardio_item = {
                "exercise": c,
                "minutes": day_cardio_minutes,
                "log_query": urlencode({"ex": c.id, "sets": 1, "reps": 1, "minutes": day_cardio_minutes}),
            }
        plan.append(
            {
                "weekday": weekday,
                "weekday_name": calendar.day_name[weekday],
                "short": calendar.day_abbr[weekday],
                "name": name,
                "items": items,
                "cardio": cardio_item,
            }
        )
    return plan


def plan_for_weekday(plan, weekday):
    return next((d for d in plan if d["weekday"] == weekday), None)


def weekly_adherence(user, profile, today=None):
    today = today or timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    days = training_weekdays(profile)
    done_dates = set(
        WorkoutLog.objects.filter(user=user, date__gte=week_start, date__lte=today).values_list("date", flat=True)
    )
    scheduled_so_far = len([d for d in days if d <= today.weekday()])
    return {
        "done": len(done_dates),
        "planned": len(days),
        "scheduled_so_far": scheduled_so_far,
        "pct": pct(len(done_dates), len(days)),
        "done_dates": done_dates,
        "week_start": week_start,
    }


def month_nutrition(user, profile, year, month, today=None):
    """Calories (kcal) and protein (g) eaten on each date of one month, straight from the meal records.

    Days with no meals are 0 and days that have not happened yet are marked `future` (empty bars).
    Each bar is measured against its own daily target: `kcal_pct` is calories / calorie target and
    `protein_pct` is protein / protein target (the two are never mixed). `*_pct` is the real percentage
    (it can pass 100), `*_fill` is the bar length (capped at 100).
    """
    today = today or timezone.localdate()
    days_in_month = calendar.monthrange(year, month)[1]
    first, last = date(year, month, 1), date(year, month, days_in_month)
    kcal_target = int(round(target_calories(profile)))
    protein_target = int(round(macro_targets(profile)["protein"]))
    kcal = defaultdict(float)
    protein = defaultdict(float)
    for item in MealItem.objects.filter(meal__user=user, meal__date__gte=first, meal__date__lte=last).select_related("meal"):
        kcal[item.meal.date] += item.calories
        protein[item.meal.date] += item.protein
    days = []
    for n in range(1, days_in_month + 1):
        d = date(year, month, n)
        k, p = int(round(kcal[d])), int(round(protein[d]))
        k_pct = int(round(k * 100 / kcal_target)) if kcal_target else 0
        p_pct = int(round(p * 100 / protein_target)) if protein_target else 0
        days.append({
            "date": d,
            "day": n,
            "weekday": d.strftime("%a"),
            "kcal": k,
            "protein": p,
            "future": d > today,
            "is_today": d == today,
            "kcal_pct": k_pct,
            "protein_pct": p_pct,
            "kcal_fill": min(100, k_pct),
            "protein_fill": min(100, p_pct),
            "kcal_over": k_pct > 100,
            "protein_over": p_pct > 100,
        })
    return {"days": days, "kcal_target": kcal_target, "protein_target": protein_target}
