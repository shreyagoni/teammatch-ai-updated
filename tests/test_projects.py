import sqlite3

import pytest

import auth
import db
from matching.generate_data import generate_students
from matching.matcher import FormulaScorer, form_teams
from matching.naming import make_name, make_tasks, top_skills
from matching.projects import assign_problems, plan_projects, problem_fit, regenerate_names

PROBLEMS = [
    {"id": 1, "title": "Food waste", "domain": "Food", "description": "", "skills": ["Machine Learning", "Python", "SQL"]},
    {"id": 2, "title": "Study planner", "domain": "Education", "description": "", "skills": ["JavaScript", "React", "UI/UX Design"]},
    {"id": 3, "title": "Safety alerts", "domain": "Safety", "description": "", "skills": ["Testing", "Java", "Git"]},
]


def member(i, role, skills):
    return {"id": i, "name": f"Person {i}", "role": role, "skills": skills, "availability": frozenset()}


def test_problem_fit_full_and_gaps():
    team = [member(1, "ML", {"Machine Learning": 5, "Python": 5}), member(2, "backend", {"SQL": 5})]
    fit, covered, gaps = problem_fit(team, PROBLEMS[0])
    assert fit == 1.0 and covered == PROBLEMS[0]["skills"] and gaps == []
    fit, covered, gaps = problem_fit(team, PROBLEMS[1])
    assert fit == 0.0 and covered == [] and len(gaps) == 3


def test_problem_without_skills_is_neutral():
    assert problem_fit([member(1, "docs", {"Git": 3})], {"skills": []})[0] == 0.5


def test_assignment_prefers_best_fit_and_spreads_teams():
    ml_team = [member(1, "ML", {"Machine Learning": 5, "Python": 5, "SQL": 4})]
    web_team = [member(2, "frontend", {"JavaScript": 5, "React": 5, "UI/UX Design": 4})]
    qa_team = [member(3, "testing", {"Testing": 5, "Java": 4, "Git": 4})]
    assert assign_problems([ml_team, web_team, qa_team], PROBLEMS) == [0, 1, 2]
    # 4 teams for 3 problems: no problem may get more than ceil(4/3) = 2 teams
    counts = [assign_problems([ml_team] * 4, PROBLEMS).count(i) for i in range(3)]
    assert max(counts) <= 2


def test_assign_with_no_problems():
    assert assign_problems([[member(1, "ML", {"Python": 3})]], []) == [None]


def test_names_are_deterministic_unique_and_varied():
    students = generate_students(24, seed=4)
    for i, s in enumerate(students):
        s["id"] = i + 1
    teams = [r.members for r in form_teams(students, 4, ["frontend", "backend"], FormulaScorer(), iterations=10)]
    a = plan_projects(teams, PROBLEMS)
    b = plan_projects(teams, PROBLEMS)
    assert [p["project_name"] for p in a] == [p["project_name"] for p in b]       # repeatable
    names = [p["project_name"] for p in a]
    assert len(set(names)) == len(names)                                          # no duplicates
    assert all(p["project_idea"] and p["problem_note"] for p in a)


def test_make_name_avoids_taken_and_handles_exhaustion():
    team = [member(1, "ML", {"Machine Learning": 5})]
    first = make_name(team, "Health", "k")
    assert make_name(team, "Health", "k", taken={first}) != first
    everything = {p + n for p in ("Neuro", "Sage", "Insight", "Oracle")
                  for n in ("Care", "Pulse", "Heal", "Vita", "Well")}
    assert make_name(team, "Health", "k", taken=everything) not in everything


def test_tasks_one_per_member_and_distinct_for_same_role():
    team = [member(1, "frontend", {"React": 3}), member(2, "frontend", {"React": 4}), member(3, "docs", {"Git": 3})]
    tasks = make_tasks("Nova", team)
    assert [t["name"] for t in tasks] == ["Person 1", "Person 2", "Person 3"]
    assert tasks[0]["task"] != tasks[1]["task"]
    assert top_skills(team, 1) == ["React"]


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()


def _event_with_team(temp_db):
    org = auth.register("org", "Organizer", "longenough", "organizer", auth.ORGANIZER_CODE)
    ids = []
    for i in range(2):
        u = auth.register(f"stud{i}", f"Student {i}", "longenough", "student")
        db.save_profile(u["id"], "ML", {"Python": 4, "Machine Learning": 4, "SQL": 3}, ["Mon morning"])
        ids.append(u["id"])
    pid = db.create_project("Hack", 2, ["ML"], org["id"])
    prob = db.add_problem(pid, "Food waste", "desc", "Food", ["Python", "SQL"])
    return pid, prob, ids


def test_db_problems_and_team_roundtrip(temp_db):
    pid, prob, ids = _event_with_team(temp_db)
    assert db.list_problems(pid)[0]["skills"] == ["Python", "SQL"]
    members = db.list_student_profiles()
    plan = plan_projects([members], db.list_problems(pid))[0]
    db.save_teams(pid, [{"member_ids": ids, "score": 77.0, "explanation": "why", "features": {}, **plan}])

    team = db.get_latest_teams(pid)[0]
    assert team["project_name"] == plan["project_name"] and team["problem"]["title"] == "Food waste"
    assert len(team["tasks"]) == 2 and team["problem_fit"] == plan["problem_fit"]
    assert db.get_teams_for_student(ids[0])[0]["event_name"] == "Hack"

    updates = regenerate_names(db.get_latest_teams(pid), variant=1)
    for team_id, name, idea, tasks in updates:
        db.update_team_naming(team_id, name, idea, tasks)
    renamed = db.get_latest_teams(pid)[0]
    assert renamed["project_name"] == updates[0][1] and renamed["problem"]["title"] == "Food waste"


def test_projects_can_be_scoped_to_their_organizer(temp_db):
    first = auth.register("first", "First Organizer", "longenough", "organizer", auth.ORGANIZER_CODE)
    second = auth.register("second", "Second Organizer", "longenough", "organizer", auth.ORGANIZER_CODE)
    first_id = db.create_project("First Hack", 2, [], first["id"])
    second_id = db.create_project("Second Hack", 2, [], second["id"])

    assert [event["id"] for event in db.list_projects(first["id"])] == [first_id]
    assert [event["id"] for event in db.list_projects(second["id"])] == [second_id]
    assert {event["id"] for event in db.list_projects()} == {first_id, second_id}


def test_deleting_a_problem_keeps_the_team(temp_db):
    pid, prob, ids = _event_with_team(temp_db)
    plan = plan_projects([db.list_student_profiles()], db.list_problems(pid))[0]
    db.save_teams(pid, [{"member_ids": ids, "score": 70.0, "explanation": "x", "features": {}, **plan}])
    db.delete_problem(prob)
    team = db.get_latest_teams(pid)[0]
    assert team["problem"] is None and team["project_name"]


def test_old_database_is_upgraded_in_place(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)       # the schema from the first version of the app
    conn.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
                            password_hash TEXT NOT NULL, role TEXT NOT NULL);
        CREATE TABLE projects (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, team_size INTEGER NOT NULL,
                               required_roles_json TEXT NOT NULL, created_by INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE teams (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL, run_id INTEGER NOT NULL,
                            team_no INTEGER NOT NULL, score REAL NOT NULL, explanation TEXT NOT NULL, features_json TEXT NOT NULL);
        INSERT INTO projects (name, team_size, required_roles_json) VALUES ('Old project', 4, '[]');
        INSERT INTO teams (project_id, run_id, team_no, score, explanation, features_json) VALUES (1, 1, 1, 60, 'old', '{}');
    """)
    conn.commit()
    conn.close()
    monkeypatch.setattr(db, "DB_PATH", path)
    db.init_db()
    db.init_db()                       # running it twice must be harmless
    team = db.get_latest_teams(1)[0]
    assert team["explanation"] == "old" and team["project_name"] == "" and team["problem"] is None
