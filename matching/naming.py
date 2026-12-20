"""Project names, ideas and task splits for a team.

This is rule-based (templates + word lists + a seeded random choice), so it works offline,
is repeatable and needs no AI service. The same team and seed always give the same name;
a different `variant` gives a different one.

A team is a list of student dicts (see features.py).
"""
import random

# Name = a "tech" word from the team's strongest skills + a "domain" word from the problem.
DOMAIN_NOUNS = {
    "Health": ["Care", "Pulse", "Heal", "Vita", "Well"],
    "Education": ["Learn", "Scholar", "Study", "Mentor", "Quest"],
    "Climate": ["Terra", "Green", "Leaf", "Solar", "Planet"],
    "FinTech": ["Pay", "Ledger", "Coin", "Vault", "Budget"],
    "Mobility": ["Route", "Ride", "Transit", "Commute", "Wheel"],
    "Social Good": ["Hope", "Unity", "Bridge", "Spark", "Together"],
    "Campus Life": ["Quad", "Campus", "Hub", "Circle", "Buddy"],
    "Food": ["Harvest", "Plate", "Pantry", "Feast", "Fresh"],
    "Safety": ["Guard", "Shield", "Beacon", "Watch", "Safe"],
    "Accessibility": ["Access", "Voice", "Reach", "Open", "Aid"],
}
GENERIC_NOUNS = ["Spark", "Nexus", "Launch", "Forge", "Orbit"]

TECH_PREFIXES = {
    "Machine Learning": ["Neuro", "Sage", "Insight", "Oracle"],
    "Python": ["Core", "Nova", "Forge"],
    "Java": ["Titan", "Forge", "Atlas"],
    "C++": ["Turbo", "Quantum", "Apex"],
    "SQL": ["Data", "Atlas", "Insight"],
    "JavaScript": ["Pixel", "Flux", "Zap"],
    "React": ["Pixel", "Prism", "Flux"],
    "HTML/CSS": ["Pixel", "Canvas", "Prism"],
    "UI/UX Design": ["Canvas", "Lumen", "Prism"],
    "Testing": ["Sentinel", "Solid", "Steady"],
    "Git": ["Branch", "Link", "Vector"],
    "Technical Writing": ["Story", "Scribe", "Lumen"],
}
GENERIC_PREFIXES = ["Nova", "Spark", "Orbit", "Vector", "Apex"]

# What a team can build, depending on which roles it has.
APPROACH = {
    "ML": "a data-driven engine that learns from its users and makes smart suggestions",
    "frontend": "a clean, friendly web app that makes the idea easy to try in seconds",
    "backend": "a solid API and database that keep working beyond the demo",
    "testing": "a dependable, well-tested tool you can trust in a live demo",
    "docs": "a well-explained solution with a story the judges will remember",
}

# What each role could do. Two members with the same role get different tasks.
ROLE_TASKS = {
    "frontend": [
        "Design and build the screens people will actually use, and polish the demo flow.",
        "Build the interactive parts (forms, charts, live updates) and make the UI responsive.",
    ],
    "backend": [
        "Design the data model and the API that powers {name}.",
        "Handle storage, login and integrations behind the scenes.",
    ],
    "ML": [
        "Build the model or insight engine that gives {name} its smart behaviour.",
        "Prepare the data and measure how well the model works.",
    ],
    "testing": [
        "Test every feature, catch edge cases early and own the demo checklist.",
        "Automate tests and prepare a backup plan for the live demo.",
    ],
    "docs": [
        "Write the README, record the demo video and shape the pitch story.",
        "Prepare the slides and keep a clear architecture diagram.",
    ],
}
DEFAULT_TASK = "Help wherever the team needs it most."


def top_skills(team, n=4):
    """The team's strongest skills (best level held by any member), strongest first."""
    best = {}
    for member in team:
        for skill, level in member["skills"].items():
            best[skill] = max(best.get(skill, 0), level)
    return sorted(best, key=lambda s: (-best[s], s))[:n]


def make_name(team, domain, seed, taken=frozenset()):
    """A short brand-like name such as 'NeuroPulse'. Avoids names in `taken`."""
    rng = random.Random(seed)
    prefixes = []
    for skill in top_skills(team, 3):
        prefixes += TECH_PREFIXES.get(skill, [])
    prefixes = list(dict.fromkeys(prefixes)) or GENERIC_PREFIXES
    nouns = DOMAIN_NOUNS.get(domain, GENERIC_NOUNS)
    combos = [p + n for p in prefixes for n in nouns if p.lower() != n.lower()]
    rng.shuffle(combos)
    for name in combos:
        if name not in taken:
            return name
    return f"{combos[0]} {len(taken) + 1}"  # every combination used: add a number


def make_idea(name, team, problem, seed):
    """One or two sentences pitching the project."""
    rng = random.Random(f"{seed}-idea")
    roles = sorted({m["role"] for m in team} & set(APPROACH))
    approach = APPROACH[rng.choice(roles)] if roles else "a focused, well-scoped solution"
    stack = ", ".join(top_skills(team, 4))
    if problem:
        return (f"{name} is the team's answer to “{problem['title']}”: {approach}. "
                f"Suggested tech: {stack}.")
    return f"{name}: {approach}. Suggested tech: {stack}."


def make_tasks(name, team):
    """A suggested split of work: one task per member, based on their preferred role."""
    used = {}
    tasks = []
    for member in team:
        options = ROLE_TASKS.get(member["role"], [DEFAULT_TASK])
        i = used.get(member["role"], 0)
        used[member["role"]] = i + 1
        tasks.append({"name": member["name"], "role": member["role"],
                      "task": options[i % len(options)].format(name=name)})
    return tasks
