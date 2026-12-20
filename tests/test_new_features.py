import pytest

import auth
import db
from matching.features import icebreakers, shared_slots
from matching.matcher import FormulaScorer, constraint_bonus, form_teams
from matching.projects import assign_problems, preference_boost


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()


def _student(i, name, role="backend"):
    user = auth.register(f"user{i}", name, "longenough", "student")
    db.save_profile(user["id"], role, {"Python": 4, "Git": 3, "SQL": 3},
                    ["Mon morning", "Tue evening"], bio="hi", github=f"u{i}", year="2nd year")
    return user


def test_change_password():
    user = auth.register("pat", "Pat", "longenough", "student")
    with pytest.raises(auth.AuthError):
        auth.change_password(user["id"], "wrong-pass", "newlongpw")
    auth.change_password(user["id"], "longenough", "newlongpw")
    assert auth.authenticate("pat", "newlongpw")["id"] == user["id"]
    assert auth.authenticate("pat", "longenough") is None


def test_preferences_stars_chat_and_notifications():
    org = auth.register("org", "Org", "longenough", "organizer", auth.ORGANIZER_CODE)
    a, b, c = _student(1, "Ada"), _student(2, "Ben"), _student(3, "Cara")
    db.save_preferences(a["id"], [b["id"]], [c["id"]])
    prefs = db.get_preferences(a["id"])
    assert b["id"] in prefs["prefer"] and c["id"] in prefs["avoid"]
    pairs = db.matching_constraints()
    assert tuple(sorted((a["id"], b["id"]))) in pairs["prefer"]

    pid = db.create_project("Hack", 2, ["backend"], org["id"])
    problem_id = db.add_problem(pid, "Food", "desc", "Food", ["Python"])
    db.set_problem_star(a["id"], problem_id, True)
    assert problem_id in db.starred_problem_ids(a["id"])
    assert a["id"] in db.favorite_map()

    db.save_teams(pid, [{"member_ids": [a["id"], b["id"]], "score": 70, "explanation": "x",
                         "features": {}, "project_name": "Nova", "tasks": []}])
    team_id = db.get_latest_teams(pid)[0]["id"]
    db.add_message(a["id"], "hello team", team_id=team_id)
    msgs = db.list_team_messages(team_id)
    assert msgs[0]["body"] == "hello team"
    db.add_message(org["id"], "Kickoff at 6", project_id=pid)
    assert db.list_announcements(pid)[0]["body"] == "Kickoff at 6"
    db.set_task_done(team_id, "Ada", True)
    assert db.task_done_map(team_id)["Ada"] is True
    db.add_notifications([a["id"]], "Teams ready", "open the app")
    assert db.unread_notifications(a["id"])[0]["title"] == "Teams ready"
    db.mark_notifications_read(a["id"])
    assert db.unread_notifications(a["id"]) == []


def test_profile_extra_fields_roundtrip():
    user = _student(9, "Nia")
    p = db.get_profile(user["id"])
    assert p["bio"] == "hi" and p["github"] == "u9" and p["year"] == "2nd year"


def test_lock_project():
    org = auth.register("org", "Org", "longenough", "organizer", auth.ORGANIZER_CODE)
    pid = db.create_project("Hack", 4, ["ML"], org["id"])
    assert db.list_projects()[0]["locked"] is False
    db.set_project_locked(pid, True)
    assert db.list_projects()[0]["locked"] is True


def test_email_submission_form_profile_update_and_remove():
    org = auth.register("org", "Org", "longenough", "organizer", auth.ORGANIZER_CODE,
                        email="org@example.com")
    participant = auth.register("submitter", "Submitter", "longenough", "student",
                                email="submitter@example.com")
    db.update_user_profile(participant["id"], "Updated Submitter", "updated@example.com")
    assert db.get_user_by_id(participant["id"])["email"] == "updated@example.com"

    project_id = db.create_project("Demo", 2, ["backend"], org["id"],
                                   "https://forms.gle/demo")
    assert db.list_projects()[0]["submission_form_url"] == "https://forms.gle/demo"
    db.update_submission_form_url(project_id, "https://docs.google.com/forms/d/demo/viewform")
    assert db.list_projects()[0]["submission_form_url"].startswith("https://docs.google.com/forms")

    db.delete_user(participant["id"])
    assert db.get_user_by_id(participant["id"]) is None


def test_judging_rubric_scores_and_weighted_results():
    org = auth.register("judge", "Judge", "longenough", "organizer", auth.ORGANIZER_CODE)
    a, b = _student(21, "Ava"), _student(22, "Bo")
    project_id = db.create_project("Judged Hack", 2, ["backend"], org["id"])
    criteria = db.list_judging_criteria(project_id)
    assert len(criteria) == 5 and sum(c["weight"] for c in criteria) == 100

    db.save_teams(project_id, [{"member_ids": [a["id"], b["id"]], "score": 70,
                                "explanation": "x", "features": {}, "project_name": "Nova",
                                "tasks": []}])
    team_id = db.get_latest_teams(project_id)[0]["id"]
    for criterion in criteria:
        db.save_judge_score(team_id, criterion["id"], org["id"], 10, "strong")

    results = db.judging_results(project_id)
    assert results[0]["weighted_score"] == 100
    assert results[0]["completion_percent"] == 100
    assert all(item["average"] == 10 for item in results[0]["breakdown"])
    team_result = db.get_judging_result_for_team(results[0]["id"])
    assert team_result["judge_scores"] and team_result["judge_scores"][0]["score"] == 10

    changed = [dict(criteria[0], name="Impact", weight=30),
               *[dict(item, weight=item["weight"] * 70 / 80) for item in criteria[1:]]]
    db.save_judging_criteria(project_id, changed)
    assert db.list_judging_criteria(project_id)[0]["name"] == "Impact"


def test_shared_slots_and_icebreakers():
    team = [
        {"id": 1, "name": "Ada", "role": "ML", "skills": {"Python": 5},
         "availability": frozenset({"Mon morning", "Tue evening"})},
        {"id": 2, "name": "Ben", "role": "backend", "skills": {"SQL": 4},
         "availability": frozenset({"Mon morning", "Wed morning"})},
    ]
    assert shared_slots(team) == ["Mon morning"]
    prompts = icebreakers(team)
    assert prompts and any("Python" in q or "learn" in q for q in prompts)


def test_constraint_bonus_rewards_preferred_pairs():
    students = [{"id": 1}, {"id": 2}, {"id": 3}, {"id": 4}]
    groups = [[0, 1], [2, 3]]
    constraints = {"prefer": [(1, 2)], "avoid": [(1, 2)]}
    assert constraint_bonus(students, groups, constraints) == 8.0 - 16.0
    together = constraint_bonus(students, groups, {"prefer": [(1, 2)], "avoid": []})
    split = constraint_bonus(students, [[0, 2], [1, 3]], {"prefer": [(1, 2)], "avoid": []})
    assert together > split


def test_form_teams_keeps_avoid_pair_apart():
    students = []
    for i, name in enumerate(["A", "B", "C", "D"]):
        students.append({"id": i + 1, "name": name, "role": "backend",
                         "skills": {"Python": 3, "Git": 3, "SQL": 3},
                         "availability": frozenset(["Mon morning", "Tue morning", "Wed morning"])})
    teams = form_teams(students, 2, ["backend"], FormulaScorer(), iterations=80, seed=1,
                       constraints={"prefer": [], "avoid": [(1, 2)]})
    together = any({1, 2} <= {m["id"] for m in t.members} for t in teams)
    assert together is False


def test_starred_problems_nudge_assignment():
    ml = [{"id": 1, "name": "Ada", "role": "ML", "skills": {"Python": 5}, "availability": frozenset()}]
    problems = [
        {"id": 10, "skills": ["Python"], "title": "A"},
        {"id": 11, "skills": ["Python"], "title": "B"},
    ]
    assert preference_boost(ml, problems[1], {1: {11}}) > 0
    assigned = assign_problems([ml], problems, favorites={1: {11}})
    assert assigned == [1]
