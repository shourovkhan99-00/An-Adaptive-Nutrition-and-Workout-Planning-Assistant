"""
Injury rules for exercises, written by hand as plain if / elif chains.

`joints_stressed(name)` answers: "which body part does this exercise load?"
`is_safe(name, injuries)` answers: "can someone with these injuries do it?"

To change a rule, edit the matching branch below. To add a new exercise,
add it to core/seed.py AND add a branch here (an exercise with no branch
is treated as unknown and is hidden from anyone who has an injury).
"""

INJURY_CHOICES = [
    ("knee", "Knee"),
    ("lower_back", "Lower back"),
    ("shoulder", "Shoulder"),
    ("elbow", "Elbow"),
    ("wrist", "Wrist / hand"),
    ("hip", "Hip"),
    ("ankle", "Ankle / foot"),
    ("neck", "Neck"),
]
INJURY_KEYS = [k for k, _ in INJURY_CHOICES]
INJURY_LABELS = dict(INJURY_CHOICES)

UNKNOWN = None  # returned for an exercise we have no rule for


def joints_stressed(name):
    """Return the set of body parts an exercise loads, or None if unknown."""
    # ---------------------------------------------------------- chest
    if name == "Push-ups":
        return {"wrist", "shoulder", "elbow"}
    elif name == "Incline push-ups":
        return {"wrist", "shoulder"}
    elif name == "Dumbbell bench press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Barbell bench press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Incline dumbbell press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Cable fly":
        return {"shoulder"}
    elif name == "Chest dips":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Machine chest press":
        return {"shoulder", "elbow"}
    elif name == "Pec deck fly":
        return {"shoulder"}
    # ---------------------------------------------------------- back
    elif name == "Dumbbell row":
        return {"shoulder", "lower_back"}
    elif name == "Lat pulldown":
        return {"shoulder", "elbow"}
    elif name == "Seated cable row":
        return {"shoulder", "lower_back"}
    elif name == "Inverted row":
        return {"wrist", "shoulder", "elbow"}
    elif name == "Barbell row":
        return {"lower_back", "shoulder", "wrist"}
    elif name == "Pull-ups":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Deadlift":
        return {"lower_back", "hip", "knee", "wrist"}
    elif name == "Chest-supported machine row":
        return {"shoulder"}
    elif name == "Superman hold":
        return {"lower_back", "neck"}
    # ---------------------------------------------------------- legs
    elif name == "Bodyweight squat":
        return {"knee", "hip"}
    elif name == "Goblet squat":
        return {"knee", "hip"}
    elif name == "Lunges":
        return {"knee", "hip", "ankle"}
    elif name == "Glute bridge":
        return {"hip"}
    elif name == "Leg press":
        return {"knee", "hip"}
    elif name == "Calf raises":
        return {"ankle"}
    elif name == "Barbell back squat":
        return {"knee", "hip", "lower_back", "shoulder", "wrist"}
    elif name == "Romanian deadlift":
        return {"lower_back", "hip"}
    elif name == "Leg curl":
        return {"knee"}
    elif name == "Bulgarian split squat":
        return {"knee", "hip", "ankle"}
    elif name == "Hip thrust":
        return {"hip"}
    elif name == "Side-lying leg raise":
        return {"hip"}
    elif name == "Seated calf raise":
        return {"ankle"}
    elif name == "Seated leg extension":
        return {"knee"}
    elif name == "Lying straight-leg raise":
        return {"hip"}
    # ---------------------------------------------------------- shoulders
    elif name == "Dumbbell shoulder press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Lateral raises":
        return {"shoulder"}
    elif name == "Pike push-ups":
        return {"shoulder", "wrist", "elbow", "neck"}
    elif name == "Overhead press":
        return {"shoulder", "elbow", "wrist", "lower_back"}
    elif name == "Face pulls":
        return {"shoulder"}
    elif name == "Arnold press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Front raise":
        return {"shoulder"}
    elif name == "Dumbbell shrugs":
        return {"neck", "shoulder"}
    # ---------------------------------------------------------- arms
    elif name == "Biceps curl":
        return {"elbow", "wrist"}
    elif name == "Hammer curl":
        return {"elbow"}
    elif name == "Bench dips":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Triceps pushdown":
        return {"elbow"}
    elif name == "Close-grip push-ups":
        return {"wrist", "elbow", "shoulder"}
    elif name == "Barbell curl":
        return {"elbow", "wrist"}
    elif name == "Skull crushers":
        return {"elbow", "shoulder", "wrist"}
    elif name == "Wrist curl":
        return {"wrist", "elbow"}
    # ---------------------------------------------------------- core
    elif name == "Plank":
        return {"shoulder", "wrist"}
    elif name == "Crunches":
        return {"neck"}
    elif name == "Dead bug":
        return set()                       # safe for every injury listed
    elif name == "Russian twists":
        return {"lower_back"}
    elif name == "Leg raises":
        return {"hip", "lower_back"}
    elif name == "Mountain climbers":
        return {"wrist", "shoulder", "knee"}
    elif name == "Hanging leg raises":
        return {"shoulder", "wrist", "elbow", "hip"}
    elif name == "Bird dog":
        return {"wrist", "knee"}
    elif name == "Pallof press":
        return set()                       # standing anti-rotation, no joint loaded
    # ---------------------------------------------------------- cardio
    elif name == "Brisk walking":
        return set()                       # lowest impact option
    elif name == "Jogging":
        return {"knee", "ankle", "hip", "lower_back"}
    elif name == "Cycling":
        return set()                       # seated and non weight-bearing
    elif name == "Stair climbing":
        return {"knee", "ankle", "hip"}
    elif name == "Swimming":
        return {"shoulder", "neck"}
    elif name == "Rowing machine":
        return {"lower_back", "knee", "shoulder"}
    elif name == "Jump rope":
        return {"knee", "ankle", "wrist"}
    elif name == "HIIT intervals":
        return {"knee", "ankle", "wrist", "hip"}
    # ------------------------------------------- fitness-level plans (core/level_plans.py)
    elif name == "Chest Press Machine":
        return {"shoulder", "elbow"}
    elif name == "Incline Dumbbell Press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Pec Deck Fly":
        return {"shoulder"}
    elif name == "Barbell Bench Press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Cable Chest Fly":
        return {"shoulder"}
    elif name == "Weighted Chest Dips":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Rope Triceps Pushdown":
        return {"elbow"}
    elif name == "Overhead Dumbbell Extension":
        return {"elbow", "shoulder"}
    elif name == "Overhead Cable Triceps Extension":
        return {"elbow", "shoulder"}
    elif name == "Assisted Triceps Dips":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Close-Grip Bench Press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Lat Pulldown":
        return {"shoulder", "elbow"}
    elif name == "Seated Cable Row":
        return {"shoulder", "lower_back"}
    elif name == "Chest-Supported Row":
        return {"shoulder"}
    elif name == "Pull-Ups" or name == "Weighted Pull-Ups":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Bent-Over Barbell Row" or name == "Barbell Bent-Over Row":
        return {"lower_back", "shoulder", "wrist"}
    elif name == "Dumbbell Biceps Curl":
        return {"elbow", "wrist"}
    elif name == "Preacher Curl":
        return {"elbow", "wrist"}
    elif name == "Hammer Curl":
        return {"elbow"}
    elif name == "EZ-Bar Biceps Curl" or name == "EZ-Bar Curl":
        return {"elbow", "wrist"}
    elif name == "Incline Dumbbell Curl":
        return {"elbow", "shoulder"}
    elif name == "Leg Press":
        return {"knee", "hip"}
    elif name == "Bodyweight Squat":
        return {"knee", "hip"}
    elif name == "Seated Leg Curl":
        return {"knee"}
    elif name == "Standing Calf Raise":
        return {"ankle"}
    elif name == "Barbell Back Squat":
        return {"knee", "hip", "lower_back", "shoulder", "wrist"}
    elif name == "Romanian Deadlift (RDL)":
        return {"lower_back", "hip"}
    elif name == "Machine Shoulder Press":
        return {"shoulder", "elbow"}
    elif name == "Dumbbell Lateral Raise" or name == "Reverse Pec Deck" or name == "Face Pull":
        return {"shoulder"}
    elif name == "Seated Dumbbell Shoulder Press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Standing Barbell Overhead Press":
        return {"shoulder", "elbow", "wrist", "lower_back"}
    # ------------------------------------------- bodyweight plan (core/level_plans.py)
    elif name == "Standard Push-ups" or name == "Wide Push-ups":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Decline Push-ups" or name == "Pike Push-ups":
        return {"shoulder", "elbow", "wrist", "neck"}
    elif name == "Diamond Push-ups" or name == "Close-Grip Push-ups":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Bodyweight Triceps Extensions":
        return {"elbow", "shoulder", "wrist"}
    elif name == "Australian Rows" or name == "Underhand Rows":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Superman Hold":
        return {"lower_back", "neck"}
    elif name == "Chin-ups":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Self-Resisted Biceps Curls":
        return {"elbow", "wrist"}
    elif name == "Bodyweight Squats":
        return {"knee", "hip"}
    elif name == "Bulgarian Split Squats" or name == "Forward Lunges":
        return {"knee", "hip", "ankle"}
    elif name == "Wall Handstand Push-ups":
        return {"shoulder", "elbow", "wrist", "neck"}
    elif name == "Shoulder Taps":
        return {"shoulder", "wrist"}
    elif name == "Lying Leg Raises":
        return {"lower_back", "hip"}
    elif name == "Bicycle Crunches":
        return {"neck", "lower_back"}
    # ------------------------------------------- home dumbbell plan (core/level_plans.py)
    elif name == "Dumbbell Floor Press":
        return {"shoulder", "elbow", "wrist"}
    elif name == "Dumbbell Floor Fly":
        return {"shoulder", "elbow"}
    elif name == "Dumbbell Overhead Triceps Extension":
        return {"elbow", "shoulder", "wrist"}
    elif name == "Dumbbell Triceps Kickbacks":
        return {"elbow", "shoulder"}
    elif name == "Bent-Over Dumbbell Rows" or name == "Single-Arm Dumbbell Rows":
        return {"lower_back", "shoulder", "wrist"}
    elif name == "Dumbbell Biceps Curls" or name == "Dumbbell Hammer Curls" or name == "Dumbbell Concentration Curls":
        return {"elbow", "wrist"}
    elif name == "Dumbbell Goblet Squats":
        return {"knee", "hip", "lower_back"}
    elif name == "Dumbbell Reverse Lunges":
        return {"knee", "hip", "ankle"}
    elif name == "Dumbbell Romanian Deadlifts":
        return {"lower_back", "hip"}
    elif name == "Dumbbell Shoulder Press":
        return {"shoulder", "elbow", "wrist", "neck"}
    elif name == "Dumbbell Lateral Raises" or name == "Dumbbell Reverse Fly":
        return {"shoulder"}
    elif name == "Dumbbell Weighted Crunches":
        return {"neck", "lower_back"}
    elif name == "Plank":
        return {"shoulder", "wrist", "lower_back"}
    else:
        return UNKNOWN


def parse_injuries(value):
    """'knee,hip' -> ['knee', 'hip'] (unknown keys are dropped)."""
    if not value:
        return []
    return [k for k in value.split(",") if k in INJURY_KEYS]


def is_safe(name, injuries):
    """True when none of the user's injuries is loaded by this exercise."""
    if not injuries:
        return True
    stressed = joints_stressed(name)
    if stressed is UNKNOWN:
        return False                       # no rule yet: play it safe
    for injury in injuries:
        if injury in stressed:
            return False
    return True


def blocked_by(name, injuries):
    """Which of the user's injuries make this exercise a bad idea (for display)."""
    stressed = joints_stressed(name)
    if stressed is UNKNOWN:
        return list(injuries)
    return [i for i in injuries if i in stressed]


def injury_text(injuries):
    return ", ".join(INJURY_LABELS[i].lower() for i in injuries)
