"""Team features and the "team quality" formula.

A *student* is a plain dict:
    {"id": 1, "name": "Asha Rao", "role": "backend",
     "skills": {"Python": 4, "SQL": 3, "Git": 3},
     "availability": frozenset({"Mon evening", "Tue evening"})}

`team_features` turns a list of students into 8 numbers (the model's input).
`quality_formula` turns those 8 numbers into a 0-100 quality score. Because we
have no real history of which teams worked well, this formula is what we use to
LABEL synthetic teams; the ML model then learns to predict it (see train.py).
"""
import math
from itertools import combinations

from constants import ALL_SLOTS, HOURS_PER_SLOT

# The order of the numbers in a feature vector. Never change it after training.
FEATURE_NAMES = [
    "avg_skill",              # mean of the members' average skill levels (1-5)
    "skill_spread",           # std-dev of members' average skill levels
    "max_skill",              # the strongest member's average skill level
    "skill_breadth",          # distinct skills where someone is at level 3+
    "role_coverage",          # share of required roles someone prefers (0-1)
    "full_overlap_hours",     # weekly hours when EVERY member is free
    "pairwise_overlap_hours", # average weekly overlap between each pair of members
    "size_fit",               # 1 = exactly the requested team size, lower = further off
]

# How much each component matters in the quality formula (sums to 1).
WEIGHTS = {
    "level": 0.15,         # team is reasonably skilled
    "balance": 0.20,       # a mix of levels, with at least one strong member
    "breadth": 0.10,       # many different skills covered
    "role_coverage": 0.20, # required roles are covered
    "availability": 0.25,  # time to actually meet
    "size_fit": 0.10,      # team has the requested size
}


def _clip(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def mean_skill(student):
    """A student's average skill level (1-5)."""
    levels = list(student["skills"].values())
    return sum(levels) / len(levels) if levels else 1.0


def team_features(team, required_roles, target_size):
    """Return the 8 feature values (list of floats, in FEATURE_NAMES order)."""
    n = len(team)
    means = [mean_skill(s) for s in team]
    avg = sum(means) / n
    spread = math.sqrt(sum((m - avg) ** 2 for m in means) / n)

    strong_skills = {skill for s in team for skill, lvl in s["skills"].items() if lvl >= 3}

    required = set(required_roles)
    if required:
        coverage = len({s["role"] for s in team} & required) / len(required)
    else:
        coverage = 1.0

    slot_sets = [set(s["availability"]) for s in team]
    full_hours = len(set.intersection(*slot_sets)) * HOURS_PER_SLOT
    if n > 1:
        pairs = list(combinations(slot_sets, 2))
        pair_hours = sum(len(a & b) for a, b in pairs) / len(pairs) * HOURS_PER_SLOT
    else:
        pair_hours = 0.0

    size_fit = _clip(1 - abs(n - target_size) / target_size)

    return [avg, spread, max(means), float(len(strong_skills)), coverage,
            float(full_hours), pair_hours, size_fit]


def quality_components(features):
    """Break the formula into its parts (each 0-1). Handy for explanations and the report."""
    avg, spread, mx, breadth, coverage, full_h, pair_h, size_fit = features
    bell = math.exp(-((spread - 0.7) / 0.6) ** 2)  # best when levels are mixed, not identical or extreme
    strong = _clip((mx - 2.5) / 1.5)               # best when someone is at level ~4+
    return {
        "level": _clip((avg - 1.5) / 3.0),
        "balance": 0.5 * bell + 0.5 * strong,
        "breadth": _clip(breadth / 9),
        "role_coverage": coverage,
        "availability": 0.6 * _clip(full_h / 12) + 0.4 * _clip(pair_h / 28),
        "size_fit": size_fit,
    }


def quality_formula(features):
    """Noise-free team quality, 0-100 (the 'ground truth' of the simulation)."""
    parts = quality_components(features)
    return 100.0 * sum(WEIGHTS[k] * parts[k] for k in WEIGHTS)


def shared_slots(members):
    """Weekly blocks when every member is free, in calendar order."""
    if not members:
        return []
    common = set.intersection(*[set(m["availability"]) for m in members])
    return [slot for slot in ALL_SLOTS if slot in common]


def icebreakers(members):
    """Short prompts a new team can use in their first meeting."""
    skills = sorted({s for m in members for s, lvl in m["skills"].items() if lvl >= 4})
    roles = sorted({m["role"] for m in members})
    prompts = [
        "What is one thing you want to learn from this hackathon?",
        "When do you do your best work — morning, afternoon, or evening?",
        "Who is comfortable demoing at the end, and who prefers to build quietly?",
    ]
    if skills:
        prompts.insert(0, f"Who has shipped something with {skills[0]} before?")
    if len(roles) >= 2:
        prompts.append(f"How should {roles[0]} and {roles[1]} hand off work each day?")
    return prompts[:5]
