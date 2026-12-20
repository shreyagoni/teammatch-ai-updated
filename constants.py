"""Shared constants: skill catalogue, roles and weekly availability slots."""

SKILLS = [
    "Python", "JavaScript", "React", "HTML/CSS", "SQL", "Java",
    "C++", "Machine Learning", "Git", "Testing", "UI/UX Design", "Technical Writing",
]

ROLES = ["frontend", "backend", "ML", "testing", "docs"]

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
BLOCKS = {"morning": "9-13", "afternoon": "13-17", "evening": "17-21"}
HOURS_PER_SLOT = 4  # every block above is 4 hours long
ALL_SLOTS = [f"{day} {block}" for day in DAYS for block in BLOCKS]  # 21 slots a week

MIN_SKILLS, MAX_SKILLS = 3, 6  # how many skills a student must list

# Themes a hackathon problem statement can belong to (used for project naming).
DOMAINS = ["Health", "Education", "Climate", "FinTech", "Mobility",
           "Social Good", "Campus Life", "Food", "Safety", "Accessibility"]

# Default hackathon rubric. Organizers can edit these criteria and weights per event.
DEFAULT_JUDGING_CRITERIA = [
    {"name": "Problem understanding and impact",
     "description": "How clearly the team understands the problem and the value of its solution.",
     "weight": 20},
    {"name": "Innovation and creativity",
     "description": "How original, thoughtful, and creative the idea is.",
     "weight": 20},
    {"name": "Technical implementation",
     "description": "Quality, completeness, and appropriate use of technology.",
     "weight": 25},
    {"name": "Usability and design",
     "description": "How easy, accessible, and pleasant the solution is to use.",
     "weight": 20},
    {"name": "Presentation and demo",
     "description": "Clarity of the pitch, demonstration, and responses to questions.",
     "weight": 15},
]
