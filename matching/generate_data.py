"""Synthetic data: fake students (for the demo) and labelled fake teams (for training).

    python -m matching.generate_data     # writes data/synthetic_teams.csv to inspect

The training labels are SIMULATED: quality_formula(features) + random noise.
"""
import csv
import random
from pathlib import Path

import numpy as np

from constants import ALL_SLOTS, MAX_SKILLS, MIN_SKILLS, ROLES, SKILLS
from matching.features import FEATURE_NAMES, quality_formula, team_features

FIRST_NAMES = [
    "Aarav", "Aanya", "Aditi", "Advait", "Akshara", "Ananya", "Arjun", "Arnav", "Bhavya", "Dev",
    "Dhruv", "Diya", "Esha", "Farhan", "Gauri", "Ishan", "Ishita", "Kabir", "Kavya", "Kiara",
    "Krish", "Lakshmi", "Meera", "Mihir", "Nandini", "Neel", "Nikhil", "Noor", "Pooja", "Pranav",
    "Priya", "Rahul", "Rhea", "Rohan", "Saanvi", "Shreya", "Siddharth", "Tanvi", "Vihaan", "Vikram",
    "Yash", "Zoya",
]
LAST_NAMES = [
    "Sharma", "Rao", "Patel", "Nair", "Singh", "Khan", "Das", "Iyer", "Gupta", "Reddy",
    "Mehta", "Joshi", "Bose", "Menon", "Verma", "Kapoor", "Shah", "Pillai", "Roy", "Bhat",
    "Choudhary", "Kulkarni", "Desai", "Malhotra", "Mukherjee", "Banerjee", "Agarwal", "Tripathi",
    "Sinha", "Naidu", "Shetty", "Jain", "Chatterjee", "Ghosh", "Varma", "Ranganathan",
    "Srinivasan", "Krishnan", "Thakur", "Pandey",
]

# Skills each role tends to have, so fake profiles look realistic.
ROLE_SKILLS = {
    "frontend": ["JavaScript", "React", "HTML/CSS", "UI/UX Design", "Git"],
    "backend": ["Python", "Java", "SQL", "C++", "Git"],
    "ML": ["Python", "Machine Learning", "SQL", "Git"],
    "testing": ["Testing", "Python", "Java", "Git"],
    "docs": ["Technical Writing", "Git", "UI/UX Design", "HTML/CSS"],
}
ABILITY_MEANS = {"beginner": 1.9, "intermediate": 3.0, "advanced": 4.2}
ABILITY_WEIGHTS = [0.35, 0.45, 0.20]
SCHEDULE_TYPES = ["morning", "evening", "weekend", "flexible"]
YEAR_LEVELS = ["1st year", "2nd year", "3rd year", "4th year", "Final year"]


def _slot_probability(schedule, slot):
    """Chance that a student with this schedule type is free in this slot."""
    day, block = slot.split(" ")
    if schedule == "morning":
        return {"morning": 0.65, "afternoon": 0.35, "evening": 0.10}[block]
    if schedule == "evening":
        return {"morning": 0.08, "afternoon": 0.30, "evening": 0.70}[block]
    if schedule == "weekend":
        return 0.60 if day in ("Sat", "Sun") else 0.10
    return 0.40  # flexible


def generate_students(n, seed=0, start_id=1):
    """Make n fake student dicts with varied roles, skill levels and schedules."""
    rng = random.Random(seed)
    year_rng = random.Random(seed + 101)
    np_rng = np.random.default_rng(seed)
    students, used_names = [], set()
    for i in range(n):
        role = rng.choice(ROLES)
        ability = rng.choices(list(ABILITY_MEANS), weights=ABILITY_WEIGHTS)[0]

        weights = np.array([4.0 if s in ROLE_SKILLS[role] else 1.0 for s in SKILLS])
        chosen = np_rng.choice(SKILLS, size=rng.randint(MIN_SKILLS, MAX_SKILLS),
                               replace=False, p=weights / weights.sum())
        skills = {str(s): int(min(5, max(1, round(rng.gauss(ABILITY_MEANS[ability], 0.8)))))
                  for s in chosen}

        schedule = rng.choice(SCHEDULE_TYPES)
        year = year_rng.choice(YEAR_LEVELS)
        slots = {s for s in ALL_SLOTS if rng.random() < _slot_probability(schedule, s)}
        while len(slots) < 3:
            slots.add(rng.choice(ALL_SLOTS))

        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        while name in used_names and len(used_names) < len(FIRST_NAMES) * len(LAST_NAMES):
            name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        used_names.add(name)

        students.append({"id": start_id + i, "name": name, "role": role,
                         "skills": skills, "availability": frozenset(slots), "year": year})
    return students


def generate_training_data(n_teams=6000, seed=42, pool_size=600):
    """Return (X, y): feature rows and simulated quality labels for random teams.

    30% of the teams are "guided": the best of 10 random draws. That makes sure the
    training set also contains good teams, which is where the matcher will end up.
    """
    rng = random.Random(seed + 1)
    pool = generate_students(pool_size, seed=seed)
    rows, labels = [], []
    for _ in range(n_teams):
        target = rng.choice([3, 4, 4, 5, 5, 6])
        required = rng.sample(ROLES, rng.randint(2, min(5, target)))
        size = target if rng.random() < 0.8 else max(2, target + rng.choice([-1, 1]))
        tries = 10 if rng.random() < 0.3 else 1

        best_features, best_score = None, -1.0
        for _ in range(tries):
            features = team_features(rng.sample(pool, size), required, target)
            score = quality_formula(features)
            if score > best_score:
                best_features, best_score = features, score

        rows.append(best_features)
        labels.append(min(100.0, max(0.0, best_score + rng.gauss(0, 3))))  # noise like real ratings
    return np.array(rows), np.array(labels)


def main():
    X, y = generate_training_data()
    out = Path(__file__).resolve().parent.parent / "data" / "synthetic_teams.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FEATURE_NAMES + ["quality"])
        for features, label in zip(X, y):
            writer.writerow([round(v, 4) for v in features] + [round(label, 2)])
    print(f"Wrote {len(y)} synthetic teams to {out}")
    print(f"Quality label: min {y.min():.1f}, mean {y.mean():.1f}, max {y.max():.1f}")


if __name__ == "__main__":
    main()
