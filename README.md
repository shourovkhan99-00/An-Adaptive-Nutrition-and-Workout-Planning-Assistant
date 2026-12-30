# NutriFit - Adaptive Nutrition & Fitness Website

A Django project (Python + HTML + CSS) with login, meals, workouts and progress tracking.
Your calorie target and workout plan **adapt** to your goal, your results and your training history.

## Run it in VS Code

1. Install Python 3.10+ and open this folder (`nutrifit`) in VS Code (File > Open Folder).
2. Open the terminal in VS Code (Ctrl + `) and create a virtual environment:

   **Windows**
   ```
   py -m venv venv
   venv\Scripts\activate
   ```
   **macOS / Linux**
   ```
   python3 -m venv venv
   source venv/bin/activate
   ```
   (If VS Code asks to use the new environment as the interpreter, click Yes.)
3. Install Django:
   ```
   pip install -r requirements.txt
   ```
4. Create the database (this also loads 100 built-in foods and 66 exercises automatically):
   ```
   python manage.py migrate
   ```
5. Start the site:
   ```
   python manage.py runserver
   ```
6. Open http://127.0.0.1:8000/ - you will land on the **login page**. Click
   "Create an account", then fill in your profile and you are in.

Optional: `python manage.py createsuperuser` gives you access to the admin panel at `/admin/`
(add or edit foods and exercises there). Run `python manage.py test` to run the automated tests.

## Features

| Area | What it does |
|------|--------------|
| **Login** | Sign up, log in, log out. Every internal page redirects to the login page until you are signed in. |
| **Profile** | Age, sex, height, weight, goal (lose / maintain / gain), fitness level, equipment, days per week, a **Rest Day Selection** and a **Restrictions** section for injuries (knee, lower back, shoulder, elbow, wrist, hip, ankle, neck). |
| **Log meal** (with meal history below the builder) | Log foods by meal and date, daily calorie and macro totals vs your targets, and your own custom foods. |
| **Workouts** | A weekly plan built for you (full body, upper/lower or push/pull/legs), today's session, one-tap logging, history with estimated calories burned. |
| **Progress** | Weight log and chart, trend (kg/week), BMI, 7-day calorie bars, workouts per week, and the history of weekly adaptations. |

## How the "adaptive" part works

* **Calories:** Mifflin-St Jeor BMR x a fixed light-activity factor (the activity-level setting was removed from the Profile), then -500 (lose), 0 (maintain) or +300 (gain) kcal.
  Never below 1200 (F) / 1500 (M) kcal.
* **Macros:** protein 1.6-2.0 g/kg by goal, 25% of calories from fat, the rest carbs.
* **Weekly check-in:** once a week (when you have at least ~7 days of weigh-ins) the app measures your real
  weight trend and nudges the calorie target by 100-150 kcal if you are off pace (e.g. fat loss stalled, or
  gaining too fast). Adjustments are capped at +/-500 kcal and each one is shown on the Progress page.
  Changing your goal restarts the process.
* **Workouts:** sets, reps and exercise choice depend on your goal, experience, equipment and days/week.
  Cardio finishers are added for fat loss. With an injury ticked, every exercise that loads that body part is removed (and the log form only offers safe ones), and the easiest options come first. After you log an exercise, the plan suggests more weight
  (or reps) once you hit the top of the rep range, and a lighter weight if you fell below it.


## Injury restrictions (hand-written if / elif rules)

`core/exercise_rules.py` holds one `if / elif` branch per exercise that lists which body part it loads
(for example `Lunges` loads the knee, hip and ankle). `is_safe(name, injuries)` hides an exercise when any
of the user's injuries is in that list. Knee example: squats, lunges, leg press, jogging and jump rope
are removed; glute bridge, hip thrust, calf raises, upper-body exercises, walking and cycling stay.
An exercise with no rule is treated as unknown and is hidden from injured users, so when you add an
exercise in `core/seed.py`, also add its branch in `exercise_rules.py` (a test fails if you forget).
This is general guidance, not medical advice.

## Meal builder and meal history (Log meal page)

* **Log meal:** search foods in English or Bengali (every word you type must match, Bangladeshi foods
  are listed first), press **+** to add several foods to one meal, choose the amount in servings or grams,
  and watch the live totals for calories, protein, carbs and fat. Then name the meal (optional), pick
  breakfast / lunch / dinner / snack and the date, and press **Save meal**.
* **The server recalculates:** the browser sends only which foods, how much and which unit. `core/meals.py`
  reloads each food from the database, converts to grams and recomputes every number before saving, so the
  totals the browser shows are just a preview. Bad input (zero or negative amounts, someone else's foods,
  future dates, ...) is rejected and nothing is saved.
* **Meal history (same page, below the builder):** what you ate on a chosen day (← → to change the day), with
  totals and delete. There is no separate
  history page. The dashboard shows a "Meal log" for today.
* Can't find a food? Use "Add your own food" on the Log meal page (nutrition per 100 g plus a serving size).

## Food database

Every food stores its nutrition **per 100 g** (`Food`), with named serving sizes (`FoodPortion`, e.g.
"1 cup = 158 g"), an optional Bengali name, a category, a diet class and a `source`
(`global`, `bd`, `usda`, `foodnetbd` or `custom`).

**Out of the box** (after `migrate`) the site has 100 built-in foods merged from two small CSV files:
`core/data/global_foods.csv` (57 global foods) and `core/data/bangladeshi_foods.csv` (43 Bangladeshi foods
with Bengali names, shown with a **BD** tag). These are **my own rounded estimates**, not copied from an
official table. The built-in foods are refreshed on every `migrate`.

**Load the big public datasets** (needs the files, which you download yourself):

```
python manage.py import_foods usda  PATH_TO_SR_LEGACY      # unzipped folder or the .zip of CSV files
python manage.py import_foods foodnetbd  PATH_TO_FILE.csv  # Bangladeshi foods with Bengali names
```

* **USDA FoodData Central SR Legacy** (about 7,400 foods): download the "SR Legacy" CSV zip from
  https://fdc.nal.usda.gov/download-datasets . The importer reads `food.csv`, `food_nutrient.csv`,
  `food_category.csv`, `food_portion.csv` and `measure_unit.csv`, keeps energy (kcal), protein, fat and
  carbohydrate per 100 g and the serving sizes, and guesses a vegan / vegetarian class from the food group.
* **FoodNetBD**: save the table as a CSV file. Columns are matched by name in a flexible way (for example
  `Food Name`, `Bangla Name`, `Energy (kcal)`, `Protein (g)`, `Carbohydrate (g)`, `Fat (g)`, `Food Group`).
  Values are read as per 100 g. If your file uses other column names, the command prints the names it
  found; add yours to `FOODNETBD_COLUMNS` in `core/importers.py`.
* Running an import again updates the same foods (no duplicates). Imported foods are searchable and
  loggable but are not used in the automatic suggestions and meal plan, which use the small built-in list.
* Both importers were tested on small sample files that follow the real file layouts. I could not
  download the full datasets, so please run the commands on your real files and check the counts.

## Project layout

```
nutrifit/
├── manage.py
├── requirements.txt
├── nutrifit/            settings.py, urls.py, wsgi.py, asgi.py
├── core/                the app
│   ├── models.py        Profile, Food, MealLog, Exercise, WorkoutLog, WeightEntry, AdaptationLog
│   ├── adaptive.py      calorie/macro maths, weekly adaptation, workout + meal planners
│   ├── views.py  forms.py  urls.py  admin.py  tests.py
│   ├── meals.py         food search + server-side meal calculation and saving
│   ├── importers.py     USDA SR Legacy and FoodNetBD importers (used by import_foods)
│   ├── seed.py          exercise library + loader that merges the two built-in food CSVs
│   ├── exercise_rules.py injury rules (if / elif per exercise)
│   ├── data/            global_foods.csv, bangladeshi_foods.csv
│   └── migrations/
├── templates/           base.html, login/signup, dashboard, profile, meals, workouts, progress
└── static/               css/style.css, js/meal_builder.js
```

## Notes

* The database is a local SQLite file (`db.sqlite3`), created by `migrate`.
* `DEBUG = True` and the secret key in `nutrifit/settings.py` are for local development only.
* Nutrition numbers are standard estimates; this app is not medical advice.


## Today's workout (Workouts page)

The Dashboard shows a "Workouts this week" card instead of the list: days with at least one logged workout this week out of
your planned workout days (for example 3 / 6).

* **Two muscle groups per day.** The Workouts page's "Today's workout list" shows only the two muscle groups scheduled
  for today (Chest and Triceps, Back and Biceps, or Shoulders and Legs day) and nothing else. On a rest day it shows a rest message
  and the next workout day.
* **Rest days:** in the Profile, **Rest Day Selection** lets the user tick one or more weekdays (saved in
  `Profile.rest_days`, kept after logging out). On a rest day the card says "Today is your Rest Day" and shows no exercises.
* **Schedule** (`muscle_for_date` in `core/level_plans.py`): every day that is not a rest day is a workout day, and
  each workout day gets the next pair in the order Chest and Triceps, Back and Biceps, Shoulders and Legs, then it starts
  again. So the same pair is never used on two workout days in a row, whichever rest days are picked, and
  changing the rest days re-plans the week automatically. If no rest days are picked, "Workout days per week" decides.
* **Level:** the exercises come from the **Fitness level** chosen in the Profile (Beginner, Intermediate or
  Advanced), so changing the level changes the list. Each exercise shows sets, reps and rest time. Chest, Triceps,
  Back, Biceps and Shoulders have 3 exercises each and Legs has 4. The plans are plain `if / elif / else` branches in
  `level_plan()`: edit a branch to change a plan.
* Exercises can be ticked off one by one or all at once ("All workout done"); only today's exercises can be ticked.
* If the user has an injury, exercises that load that body part are marked with a warning (the plan is not changed).
* **Workouts page:** is where the daily list lives (`week_schedule` in `core/level_plans.py`). The "This week"
  strip and the "Today's workout list" card use the rest days from the Profile: rest days say
  "Today is your Rest Day" and list no exercises, and every workout day lists only its own two muscle groups. Changing the
  rest days in the Profile updates this page immediately.

## Bodyweight plan

If a user picks **Bodyweight only** under "Equipment you have" in the Profile, the dashboard and the Workouts page use the
bodyweight plan (`bodyweight_plan()` in `core/level_plans.py`) instead of the Beginner / Intermediate / Advanced plans. It is chosen with a plain
`if / else` in `workout_plan()`. The bodyweight plan has 7 muscle groups with 3 exercises each (Chest, Triceps, Back, Biceps, Legs,
Shoulders, Abs), each with sets, reps (or seconds) and rest time. Workout days rotate through the same three pairs (Chest and Triceps, Back and Biceps,
Shoulders and Legs), never the same pair two workout days in a row. Rest days, tick boxes and "All workout done" work exactly as before. "Full gym" and "Home" users keep the
fitness-level plans.

## Home dumbbell plan

If a user picks **Home (dumbbells + bodyweight)** under "Equipment you have", the dashboard and the Workouts page use the home dumbbell plan
(`home_plan()` in `core/level_plans.py`, chosen by the `if / elif / else` in `workout_plan()`). Like the bodyweight plan it has 7 muscle groups with
3 exercises each (Chest, Triceps, Back, Biceps, Legs, Shoulders, Abs), is the same for every fitness level, and rotates through the same three pairs of groups.
Only "Full gym" users get the Beginner / Intermediate / Advanced plans.
