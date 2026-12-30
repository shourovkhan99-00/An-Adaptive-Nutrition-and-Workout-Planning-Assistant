"""
Fitness-level workout plans, written by hand as plain if / elif / else chains.

`level_plan(level)` returns the plan for ONE fitness level (the level the user picked in
their Profile). Each plan has six sections, in this order:
Chest (3), Triceps (3), Back (3), Biceps (3), Legs (4) and Shoulders (3). Every exercise has a name,
the number of sets, a rep range and the rest time between sets.

To change a plan, edit the matching branch below. Levels are never mixed: only one branch runs.
"""
import calendar
import re
from datetime import date, timedelta
from urllib.parse import urlencode

from django.utils import timezone

from . import exercise_rules
from .adaptive import training_weekdays
from .models import Exercise, WorkoutLog


def level_plan(level):
    """Return [{"title": "Chest", "exercises": [{"name", "sets", "reps", "rest"}, ...]}, ...]."""
    if level == "intermediate":
        return [
            {"title": "Chest", "exercises": [
                {"name": "Barbell Bench Press", "sets": 3, "reps": "8–10", "rest": "120 seconds"},
                {"name": "Incline Dumbbell Press", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
                {"name": "Cable Chest Fly", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
            ]},
            {"title": "Triceps", "exercises": [
                {"name": "Close-Grip Bench Press", "sets": 3, "reps": "8–10", "rest": "120 seconds"},
                {"name": "Rope Triceps Pushdown", "sets": 3, "reps": "10–12", "rest": "60–90 seconds"},
                {"name": "Overhead Cable Triceps Extension", "sets": 3, "reps": "10–12", "rest": "60–90 seconds"},
            ]},
            {"title": "Back", "exercises": [
                {"name": "Pull-Ups", "sets": 3, "reps": "8–10", "rest": "120 seconds"},
                {"name": "Bent-Over Barbell Row", "sets": 3, "reps": "8–10", "rest": "120 seconds"},
                {"name": "Seated Cable Row", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
            ]},
            {"title": "Biceps", "exercises": [
                {"name": "EZ-Bar Biceps Curl", "sets": 3, "reps": "8–10", "rest": "90 seconds"},
                {"name": "Incline Dumbbell Curl", "sets": 3, "reps": "10–12", "rest": "60–90 seconds"},
                {"name": "Hammer Curl", "sets": 3, "reps": "10–12", "rest": "60 seconds"},
            ]},
            {"title": "Legs", "exercises": [
                {"name": "Barbell Back Squat", "sets": 3, "reps": "8–10", "rest": "120 seconds"},
                {"name": "Romanian Deadlift (RDL)", "sets": 3, "reps": "10–12", "rest": "120 seconds"},
                {"name": "Leg Press", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
                {"name": "Standing Calf Raise", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
            ]},
            {"title": "Shoulders", "exercises": [
                {"name": "Seated Dumbbell Shoulder Press", "sets": 3, "reps": "8–10", "rest": "90 seconds"},
                {"name": "Dumbbell Lateral Raise", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
                {"name": "Face Pull", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
            ]},
        ]
    elif level == "advanced":
        return [
            {"title": "Chest", "exercises": [
                {"name": "Barbell Bench Press", "sets": 4, "reps": "6–8", "rest": "2–3 minutes"},
                {"name": "Incline Dumbbell Press", "sets": 3, "reps": "8–10", "rest": "90–120 seconds"},
                {"name": "Weighted Chest Dips", "sets": 3, "reps": "8–12", "rest": "90–120 seconds"},
            ]},
            {"title": "Triceps", "exercises": [
                {"name": "Close-Grip Bench Press", "sets": 3, "reps": "6–8", "rest": "2 minutes"},
                {"name": "Overhead Cable Triceps Extension", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
                {"name": "Rope Triceps Pushdown", "sets": 3, "reps": "12–15", "rest": "60–90 seconds"},
            ]},
            {"title": "Back", "exercises": [
                {"name": "Weighted Pull-Ups", "sets": 4, "reps": "6–8", "rest": "2–3 minutes"},
                {"name": "Barbell Bent-Over Row", "sets": 4, "reps": "6–8", "rest": "2–3 minutes"},
                {"name": "Chest-Supported Row", "sets": 3, "reps": "10–12", "rest": "90–120 seconds"},
            ]},
            {"title": "Biceps", "exercises": [
                {"name": "EZ-Bar Curl", "sets": 3, "reps": "8–10", "rest": "90 seconds"},
                {"name": "Incline Dumbbell Curl", "sets": 3, "reps": "10–12", "rest": "60–90 seconds"},
                {"name": "Preacher Curl", "sets": 3, "reps": "10–12", "rest": "60–90 seconds"},
            ]},
            {"title": "Legs", "exercises": [
                {"name": "Barbell Back Squat", "sets": 4, "reps": "6–8", "rest": "2–3 minutes"},
                {"name": "Romanian Deadlift (RDL)", "sets": 3, "reps": "8–10", "rest": "2 minutes"},
                {"name": "Leg Press", "sets": 3, "reps": "10–12", "rest": "90–120 seconds"},
                {"name": "Standing Calf Raise", "sets": 4, "reps": "12–15", "rest": "60–90 seconds"},
            ]},
            {"title": "Shoulders", "exercises": [
                {"name": "Standing Barbell Overhead Press", "sets": 4, "reps": "6–8", "rest": "2–3 minutes"},
                {"name": "Dumbbell Lateral Raise", "sets": 4, "reps": "12–15", "rest": "60 seconds"},
                {"name": "Reverse Pec Deck", "sets": 3, "reps": "12–15", "rest": "60–90 seconds"},
            ]},
        ]
    else:
        # "beginner" and anything unexpected
        return [
            {"title": "Chest", "exercises": [
                {"name": "Chest Press Machine", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
                {"name": "Incline Dumbbell Press", "sets": 2, "reps": "10–12", "rest": "90 seconds"},
                {"name": "Pec Deck Fly", "sets": 2, "reps": "12–15", "rest": "60 seconds"},
            ]},
            {"title": "Triceps", "exercises": [
                {"name": "Rope Triceps Pushdown", "sets": 3, "reps": "10–12", "rest": "60 seconds"},
                {"name": "Overhead Dumbbell Extension", "sets": 2, "reps": "10–12", "rest": "60–90 seconds"},
                {"name": "Assisted Triceps Dips", "sets": 2, "reps": "8–10", "rest": "90 seconds"},
            ]},
            {"title": "Back", "exercises": [
                {"name": "Lat Pulldown", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
                {"name": "Seated Cable Row", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
                {"name": "Chest-Supported Row", "sets": 2, "reps": "10–12", "rest": "90 seconds"},
            ]},
            {"title": "Biceps", "exercises": [
                {"name": "Dumbbell Biceps Curl", "sets": 3, "reps": "10–12", "rest": "60 seconds"},
                {"name": "Preacher Curl", "sets": 2, "reps": "10–12", "rest": "60 seconds"},
                {"name": "Hammer Curl", "sets": 2, "reps": "10–12", "rest": "60 seconds"},
            ]},
            {"title": "Legs", "exercises": [
                {"name": "Leg Press", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
                {"name": "Bodyweight Squat", "sets": 2, "reps": "12–15", "rest": "90 seconds"},
                {"name": "Seated Leg Curl", "sets": 3, "reps": "10–12", "rest": "60–90 seconds"},
                {"name": "Standing Calf Raise", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
            ]},
            {"title": "Shoulders", "exercises": [
                {"name": "Machine Shoulder Press", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
                {"name": "Dumbbell Lateral Raise", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
                {"name": "Reverse Pec Deck", "sets": 2, "reps": "12–15", "rest": "60 seconds"},
            ]},
        ]


def bodyweight_plan():
    """The "Bodyweight only" plan: no equipment needed, one plan for every fitness level (7 muscle groups)."""
    return [
        {"title": "Chest", "exercises": [
            {"name": "Standard Push-ups", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
            {"name": "Decline Push-ups", "sets": 3, "reps": "8–12", "rest": "90 seconds"},
            {"name": "Wide Push-ups", "sets": 3, "reps": "10–12", "rest": "60 seconds"},
        ]},
        {"title": "Triceps", "exercises": [
            {"name": "Diamond Push-ups", "sets": 3, "reps": "8–12", "rest": "90 seconds"},
            {"name": "Close-Grip Push-ups", "sets": 3, "reps": "10–12", "rest": "60 seconds"},
            {"name": "Bodyweight Triceps Extensions", "sets": 3, "reps": "8–12", "rest": "90 seconds"},
        ]},
        {"title": "Back", "exercises": [
            {"name": "Pull-ups", "sets": 3, "reps": "6–10", "rest": "120 seconds"},
            {"name": "Australian Rows", "sets": 3, "reps": "8–12", "rest": "90 seconds"},
            {"name": "Superman Hold", "sets": 3, "reps": "20–30", "unit": "seconds", "rest": "60 seconds"},
        ]},
        {"title": "Biceps", "exercises": [
            {"name": "Chin-ups", "sets": 3, "reps": "6–10", "rest": "120 seconds"},
            {"name": "Underhand Rows", "sets": 3, "reps": "8–12", "rest": "90 seconds"},
            {"name": "Self-Resisted Biceps Curls", "sets": 3, "reps": "10–12", "rest": "60 seconds"},
        ]},
        {"title": "Legs", "exercises": [
            {"name": "Bodyweight Squats", "sets": 3, "reps": "15–20", "rest": "60 seconds"},
            {"name": "Bulgarian Split Squats", "sets": 3, "reps": "10–12", "unit": "reps per leg", "rest": "90 seconds"},
            {"name": "Forward Lunges", "sets": 3, "reps": "10–12", "unit": "reps per leg", "rest": "60 seconds"},
        ]},
        {"title": "Shoulders", "exercises": [
            {"name": "Pike Push-ups", "sets": 3, "reps": "8–12", "rest": "90 seconds"},
            {"name": "Wall Handstand Push-ups", "sets": 3, "reps": "3–6", "rest": "120 seconds"},
            {"name": "Shoulder Taps", "sets": 3, "reps": "20", "unit": "reps total", "rest": "60 seconds"},
        ]},
        {"title": "Abs", "exercises": [
            {"name": "Crunches", "sets": 3, "reps": "15–20", "rest": "45 seconds"},
            {"name": "Lying Leg Raises", "sets": 3, "reps": "10–15", "rest": "60 seconds"},
            {"name": "Bicycle Crunches", "sets": 3, "reps": "20", "unit": "reps total", "rest": "45 seconds"},
        ]},
    ]


def home_plan():
    """The "Home (dumbbells + bodyweight)" plan: one plan for every fitness level (7 muscle groups)."""
    return [
        {"title": "Chest", "exercises": [
            {"name": "Dumbbell Floor Press", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
            {"name": "Dumbbell Floor Fly", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
            {"name": "Standard Push-ups", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
        ]},
        {"title": "Triceps", "exercises": [
            {"name": "Dumbbell Overhead Triceps Extension", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
            {"name": "Dumbbell Triceps Kickbacks", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
            {"name": "Diamond Push-ups", "sets": 3, "reps": "8–12", "rest": "90 seconds"},
        ]},
        {"title": "Back", "exercises": [
            {"name": "Bent-Over Dumbbell Rows", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
            {"name": "Single-Arm Dumbbell Rows", "sets": 3, "reps": "10–12", "unit": "reps per arm", "rest": "90 seconds"},
            {"name": "Superman Hold", "sets": 3, "reps": "20–30", "unit": "seconds", "rest": "60 seconds"},
        ]},
        {"title": "Biceps", "exercises": [
            {"name": "Dumbbell Biceps Curls", "sets": 3, "reps": "10–12", "rest": "60 seconds"},
            {"name": "Dumbbell Hammer Curls", "sets": 3, "reps": "10–12", "rest": "60 seconds"},
            {"name": "Dumbbell Concentration Curls", "sets": 3, "reps": "10–12", "unit": "reps per arm", "rest": "60 seconds"},
        ]},
        {"title": "Legs", "exercises": [
            {"name": "Dumbbell Goblet Squats", "sets": 3, "reps": "12–15", "rest": "90 seconds"},
            {"name": "Dumbbell Reverse Lunges", "sets": 3, "reps": "10–12", "unit": "reps per leg", "rest": "90 seconds"},
            {"name": "Dumbbell Romanian Deadlifts", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
        ]},
        {"title": "Shoulders", "exercises": [
            {"name": "Dumbbell Shoulder Press", "sets": 3, "reps": "10–12", "rest": "90 seconds"},
            {"name": "Dumbbell Lateral Raises", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
            {"name": "Dumbbell Reverse Fly", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
        ]},
        {"title": "Abs", "exercises": [
            {"name": "Dumbbell Weighted Crunches", "sets": 3, "reps": "12–15", "rest": "60 seconds"},
            {"name": "Lying Leg Raises", "sets": 3, "reps": "10–15", "rest": "60 seconds"},
            {"name": "Plank", "sets": 3, "reps": "30–60", "unit": "seconds", "rest": "60 seconds"},
        ]},
    ]


def workout_plan(profile):
    """Which plan the user gets, from the "Equipment you have" choice in the Profile."""
    if profile.equipment == "bodyweight":
        return bodyweight_plan()
    elif profile.equipment == "home":
        return home_plan()
    else:
        return level_plan(profile.experience)


def plan_label(profile):
    """Short name of the plan shown on the pages."""
    if profile.equipment == "bodyweight":
        return "Bodyweight"
    elif profile.equipment == "home":
        return "Home dumbbell"
    else:
        return profile.get_experience_display()


MUSCLE_FOR_SECTION = {"Chest": "chest", "Triceps": "arms", "Back": "back", "Biceps": "arms", "Legs": "legs",
                      "Shoulders": "shoulders", "Abs": "core"}


def top_reps(reps):
    """'10–12' -> 12 (the number stored in the workout log)."""
    numbers = re.findall(r"\d+", reps)
    return int(numbers[-1]) if numbers else 10


def _find_or_create(name, section, level, equipment="machine", timed=False):
    """The Exercise row for a plan exercise (needed so a ticked exercise can be saved in the workout log)."""
    ex = Exercise.objects.filter(name__iexact=name).first()
    if ex is None:
        ex = Exercise.objects.create(
            name=name, muscle_group=MUSCLE_FOR_SECTION[section],
            equipment=equipment,
            difficulty="beginner" if equipment != "machine" else level, met=4.5, timed=timed,
        )
    return ex


def build_level_plan(profile, done_ids=()):
    """The user's plan (bodyweight or fitness level) with a database exercise attached to each line."""
    level = profile.experience
    if profile.equipment == "bodyweight":
        equipment = "bodyweight"
    elif profile.equipment == "home":
        equipment = "dumbbell"
    else:
        equipment = "machine"
    sections = workout_plan(profile)
    for section in sections:
        for item in section["exercises"]:
            unit = item.get("unit", "reps")
            item["amount"] = f"{item['reps']} {unit}"          # e.g. "12–15 reps", "20–30 seconds", "10–12 reps per leg"
            item["exercise"] = _find_or_create(item["name"], section["title"], level, equipment, unit == "seconds")
            item["done"] = item["exercise"].pk in done_ids
    return sections


def flat_rows(sections):
    """(exercise, sets, reps, weight_kg, minutes) rows used when ticking exercises as done."""
    return [
        (item["exercise"], item["sets"], top_reps(item["reps"]), 0, 0)
        for section in sections
        for item in section["exercises"]
    ]


# --------------------------------------------------------------------------
# which muscle group is scheduled today?
# --------------------------------------------------------------------------
SCHEDULE_START = date(2024, 1, 1)      # a Monday: the schedule is counted from here


# Each workout day trains two muscle groups together.
DAY_GROUPS = {
    "Chest and Triceps": ["Chest", "Triceps"],
    "Back and Biceps": ["Back", "Biceps"],
    "Shoulders and Legs": ["Shoulders", "Legs"],
}


def rotation_size(profile):
    """Every user rotates through 3 workout days: Chest and Triceps, Back and Biceps, Shoulders and Legs."""
    return 3


def muscle_for_rotation(number, size=3):
    """Chest and Triceps -> Back and Biceps -> Shoulders and Legs, then it starts again."""
    position = number % size
    if position == 0:
        return "Chest and Triceps"
    elif position == 1:
        return "Back and Biceps"
    else:
        return "Shoulders and Legs"


def muscle_for_date(profile, day):
    """The pair of muscle groups scheduled on `day` (e.g. "Chest and Triceps"), or None on a rest day.

    The user's rest days (Profile) are never trained; every other weekday is a workout day (see
    `training_weekdays` in adaptive.py). Each workout day gets the next muscle group in the rotation above, so a
    day shows one muscle group only and the same group is never used on two workout days in a row, whichever
    rest days are picked. Changing the rest days re-plans the week automatically.
    """
    training_days = training_weekdays(profile)
    if day.weekday() not in training_days:
        return None
    weeks = (day - SCHEDULE_START).days // 7
    return muscle_for_rotation(weeks * len(training_days) + training_days.index(day.weekday()), rotation_size(profile))


def next_workout(profile, day):
    """(date, muscle) of the next scheduled workout after `day`."""
    for ahead in range(1, 8):
        candidate = day + timedelta(days=ahead)
        muscle = muscle_for_date(profile, candidate)
        if muscle:
            return candidate, muscle
    return None, None


def sections_for(muscle, plan):
    """The plan sections that belong to a workout day such as "Chest and Triceps" (in that order)."""
    by_title = {sec["title"]: sec for sec in plan}
    return [by_title[title] for title in DAY_GROUPS[muscle] if title in by_title]


def todays_sections(profile, day, done_ids=()):
    """Only the sections of the muscle groups scheduled for `day` (an empty list on a rest day)."""
    muscle = muscle_for_date(profile, day)
    if muscle is None:
        return muscle, []
    return muscle, sections_for(muscle, build_level_plan(profile, done_ids))


def annotate_sections(sections, injuries):
    """Add an injury warning list and the "Log this" link query to every exercise line."""
    for section in sections:
        for item in section["exercises"]:
            item["warn"] = exercise_rules.blocked_by(item["exercise"].name, injuries) if injuries else []
            item["log_query"] = urlencode({"ex": item["exercise"].pk, "sets": item["sets"], "reps": top_reps(item["reps"])})
    return sections


def week_schedule(profile, week_start, done_ids=()):
    """The 7 days of a week: [{"date", "weekday", "weekday_name", "muscle", "sections"}].

    `muscle` is None and `sections` is empty on rest days, so no exercise can appear on a rest day.
    """
    plan = build_level_plan(profile, done_ids)
    days = []
    for i in range(7):
        d = week_start + timedelta(days=i)
        muscle = muscle_for_date(profile, d)
        days.append({
            "date": d,
            "weekday": i,
            "weekday_name": calendar.day_name[i],
            "muscle": muscle,
            "sections": sections_for(muscle, plan) if muscle else [],
        })
    return days


# --------------------------------------------------------------------------
# monthly workout calendar (Progress page)
# --------------------------------------------------------------------------
def month_calendar(user, profile, year, month, today=None):
    """Weeks (Saturday first) of {"date", "day", "in_month", "status", "label"} for one month.

    status is one of:
      "done"   - every exercise scheduled for that day was ticked / confirmed with "All workout done"
      "missed" - a scheduled workout day in the past that was not completed
      "rest"   - one of the user's rest days (never counted as missed)
      ""       - today (not finished yet) and upcoming days: no highlight
    Days before the user signed up are never marked as missed.
    """
    today = today or timezone.localdate()
    joined = timezone.localtime(user.date_joined).date() if user.date_joined else date.min
    weeks = calendar.Calendar(firstweekday=5).monthdatescalendar(year, month)
    first, last = weeks[0][0], weeks[-1][-1]

    logged = {}
    for day, exercise_id in WorkoutLog.objects.filter(user=user, date__gte=first, date__lte=last).values_list("date", "exercise_id"):
        logged.setdefault(day, set()).add(exercise_id)

    plan = build_level_plan(profile)
    rows = []
    for week in weeks:
        cells = []
        for d in week:
            status = ""
            if d.month == month:
                muscle = muscle_for_date(profile, d)
                if muscle is None:
                    status = "rest"
                else:
                    needed = {item["exercise"].pk for sec in sections_for(muscle, plan) for item in sec["exercises"]}
                    if needed and needed <= logged.get(d, set()):
                        status = "done"
                    elif d < today and d >= joined:
                        status = "missed"
            cells.append({
                "date": d,
                "day": d.day,
                "in_month": d.month == month,
                "status": status,
                "is_today": d == today,
                "label": {"done": "Workout completed", "missed": "Workout missed", "rest": "Rest day"}.get(status, ""),
            })
        rows.append(cells)
    return rows

