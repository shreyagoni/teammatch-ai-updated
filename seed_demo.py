"""Fill the database with demo data: 1 organizer, 30 fake students with profiles, 1 project.

    python seed_demo.py

Safe to run more than once (existing accounts are skipped).
"""
import re

import auth
import db
from matching.generate_data import generate_students

ORGANIZER = ("organizer", "Demo Organizer", "organizer123")
STUDENT_PASSWORD = "student123"

DEMO_PROBLEMS = [
    ("Cut food waste in campus canteens",
     "Predict daily demand and redistribute surplus meals before they go to waste.",
     "Food", ["Machine Learning", "Python", "SQL", "React"]),
    ("Personalised study planner",
     "Build study schedules that adapt to each student's pace, deadlines, and available time.",
     "Education", ["Python", "JavaScript", "UI/UX Design", "SQL"]),
    ("Real-time campus safety alerts",
     "Let students report incidents and receive verified, location-aware safety alerts instantly.",
     "Safety", ["JavaScript", "Python", "Testing", "SQL"]),
    ("Accessible campus navigation",
     "Help students with mobility or vision needs find routes that avoid inaccessible paths and facilities.",
     "Accessibility", ["React", "HTML/CSS", "UI/UX Design", "Java"]),
    ("Reduce healthcare appointment no-shows",
     "Help clinics predict missed appointments and send the right reminders or offer earlier slots to other patients.",
     "Health", ["Machine Learning", "Python", "SQL", "UI/UX Design"]),
    ("Medication and care-plan companion",
     "Give patients a simple way to follow medication schedules, record symptoms, and share useful updates with caregivers.",
     "Health", ["Python", "React", "SQL", "UI/UX Design"]),
    ("Mental wellness resource navigator",
     "Connect students to appropriate wellbeing resources and early support without exposing sensitive personal details.",
     "Health", ["Machine Learning", "Python", "UI/UX Design", "Testing"]),
    ("Lower energy use in campus buildings",
     "Use occupancy and weather patterns to recommend practical ways to reduce electricity use in classrooms and hostels.",
     "Climate", ["Machine Learning", "Python", "SQL", "React"]),
    ("Heatwave and flood preparedness",
     "Turn local weather and infrastructure information into clear, timely actions for communities at risk.",
     "Climate", ["JavaScript", "React", "SQL", "Testing"]),
    ("Smarter recycling collection",
     "Help campuses identify overflowing recycling points and improve collection routes and sorting guidance.",
     "Climate", ["React", "Python", "SQL", "UI/UX Design"]),
    ("Student scam and fraud shield",
     "Detect suspicious scholarship, rental, and payment messages and explain the warning signs to students.",
     "FinTech", ["Machine Learning", "Python", "SQL", "Testing"]),
    ("Simple student budget planner",
     "Help students understand recurring expenses, plan around irregular income, and find safer saving options.",
     "FinTech", ["JavaScript", "React", "SQL", "UI/UX Design"]),
    ("Affordable last-mile mobility",
     "Recommend safe and affordable combinations of walking, cycling, buses, and shared rides for short trips.",
     "Mobility", ["JavaScript", "React", "SQL", "UI/UX Design"]),
    ("Accessible ride coordination",
     "Coordinate reliable rides for people who need step-free vehicles, extra time, or other accessibility support.",
     "Mobility", ["React", "HTML/CSS", "UI/UX Design", "Testing"]),
    ("Volunteer opportunity matcher",
     "Match volunteers with nearby causes based on skills, interests, availability, and the needs of local organizations.",
     "Social Good", ["Python", "SQL", "UI/UX Design", "React"]),
    ("Emergency resource coordination",
     "Give communities one trusted place to report needs and coordinate food, shelter, transport, and volunteers during emergencies.",
     "Social Good", ["JavaScript", "React", "SQL", "Testing"]),
    ("Campus lost-and-found network",
     "Make it easier to report, search for, and safely return lost items across classrooms, hostels, and transport hubs.",
     "Campus Life", ["React", "SQL", "Testing", "UI/UX Design"]),
    ("Inclusive campus event discovery",
     "Help students find events that fit their interests, schedule, budget, and accessibility requirements.",
     "Campus Life", ["JavaScript", "React", "UI/UX Design", "SQL"]),
    ("Food donation logistics",
     "Connect restaurants, campus kitchens, and community groups so safe surplus food reaches people who need it in time.",
     "Food", ["Python", "SQL", "React", "Testing"]),
    ("Accessible learning material checker",
     "Help instructors identify common accessibility issues in notes, slides, and web content before publishing them.",
     "Accessibility", ["HTML/CSS", "React", "UI/UX Design", "Testing"]),
]


def demo_username(name, used=None):
    """Create a readable username such as ``siddharth_bose`` from a demo name."""
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:30]
    used = used or set()
    username = base or "student"
    suffix = 2
    while username in used:
        tail = f"_{suffix}"
        username = f"{base[:30 - len(tail)]}{tail}"
        suffix += 1
    used.add(username)
    return username


def sync_demo_profile(user, student):
    """Add demo profile data while preserving any existing optional fields."""
    profile = db.get_profile(user["id"])
    if profile is None:
        db.save_profile(user["id"], student["role"], student["skills"],
                        list(student["availability"]), year=student["year"])
    elif not profile.get("year"):
        db.update_profile_year(user["id"], student["year"])


def main(n_students=30):
    db.init_db()

    if db.get_user_by_username(ORGANIZER[0]) is None:
        organizer = auth.register(ORGANIZER[0], ORGANIZER[1], ORGANIZER[2], "organizer", auth.ORGANIZER_CODE)
    else:
        organizer = db.get_user_by_username(ORGANIZER[0])

    created = 0
    used_usernames = {ORGANIZER[0]}
    for i, s in enumerate(generate_students(n_students, seed=7), start=1):
        username = demo_username(s["name"], used_usernames)
        email = f"{username}@example.com"
        legacy = db.get_user_by_username(f"student{i:02d}")
        user = db.get_user_by_username(username)
        if legacy and (not user or user["id"] == legacy["id"]):
            if legacy["username"] != username:
                db.update_username(legacy["id"], username)
            db.update_user_profile(legacy["id"], s["name"], email)
            sync_demo_profile(legacy, s)
            continue
        if user:
            db.update_user_profile(user["id"], s["name"], email)
            sync_demo_profile(user, s)
            continue
        user = auth.register(username, s["name"], STUDENT_PASSWORD, "student", email=email)
        sync_demo_profile(user, s)
        created += 1

    if not db.list_projects():
        db.create_project("Campus Hackathon 2026", 4, ["frontend", "backend", "ML", "testing"], organizer["id"])
    event = db.list_projects()[-1]  # oldest event
    # Add missing starter problems individually so an existing demo database can
    # be upgraded from the original four examples without duplicating anything.
    existing_titles = {problem["title"] for problem in db.list_problems(event["id"])}
    for title, desc, domain, skills in DEMO_PROBLEMS:
        if title not in existing_titles:
            db.add_problem(event["id"], title, desc, domain, skills)

    print(f"Created {created} new student accounts.")
    print(f"Organizer login: {ORGANIZER[0]} / {ORGANIZER[2]}")
    print(f"Student logins:  name-based usernames (for example siddharth_bose) / {STUDENT_PASSWORD}")


if __name__ == "__main__":
    main()
