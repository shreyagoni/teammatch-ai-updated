import pytest

import auth
import db


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()


def test_password_hash_roundtrip():
    stored = auth.hash_password("correct horse")
    assert stored != "correct horse"
    assert auth.verify_password("correct horse", stored)
    assert not auth.verify_password("wrong", stored)
    assert not auth.verify_password("x", "garbage")


def test_same_password_gets_different_hashes():
    assert auth.hash_password("samepassword") != auth.hash_password("samepassword")


def test_register_and_login():
    user = auth.register("Asha_01", "Asha Rao", "longenough", "student")
    assert user["role"] == "student" and "password_hash" not in user
    assert auth.authenticate("asha_01", "longenough")["id"] == user["id"]
    assert auth.authenticate("asha_01", "nope-nope") is None
    assert auth.authenticate("ghost", "longenough") is None


@pytest.mark.parametrize("username,password", [("ab", "longenough"), ("bad name", "longenough"),
                                               ("okname", "short")])
def test_register_validation(username, password):
    with pytest.raises(auth.AuthError):
        auth.register(username, "Some Name", password, "student")


def test_duplicate_username_rejected():
    auth.register("dupe", "First", "longenough", "student")
    with pytest.raises(auth.AuthError):
        auth.register("dupe", "Second", "longenough", "student")


def test_organizer_needs_code():
    with pytest.raises(auth.AuthError):
        auth.register("boss", "Boss", "longenough", "organizer", "wrong")
    assert auth.register("boss", "Boss", "longenough", "organizer", auth.ORGANIZER_CODE)["role"] == "organizer"


def test_profile_roundtrip_and_update():
    user = auth.register("stu", "Stu Dent", "longenough", "student")
    assert db.get_profile(user["id"]) is None
    db.save_profile(user["id"], "backend", {"Python": 4}, ["Mon morning"])
    db.save_profile(user["id"], "ML", {"Python": 5, "SQL": 2}, ["Tue evening", "Mon morning"])
    p = db.get_profile(user["id"])
    assert p["role"] == "ML" and p["skills"] == {"Python": 5, "SQL": 2}
    assert p["availability"] == frozenset({"Tue evening", "Mon morning"})
    assert len(db.list_student_profiles()) == 1


def test_teams_runs_and_feedback():
    org = auth.register("org", "Org", "longenough", "organizer", auth.ORGANIZER_CODE)
    a = auth.register("a_user", "Alice", "longenough", "student")
    b = auth.register("b_user", "Bob", "longenough", "student")
    for u in (a, b):
        db.save_profile(u["id"], "docs", {"Git": 3}, ["Mon morning"])
    pid = db.create_project("P", 2, ["docs"], org["id"])
    team = lambda score: {"member_ids": [a["id"], b["id"]], "score": score,
                          "explanation": "because", "features": {"avg_skill": 3.0}}
    assert db.save_teams(pid, [team(50.0)]) == 1
    assert db.save_teams(pid, [team(80.0)]) == 2          # second run

    latest = db.get_latest_teams(pid)
    assert len(latest) == 1 and latest[0]["score"] == 80.0 and len(latest[0]["members"]) == 2

    mine = db.get_teams_for_student(a["id"])
    assert len(mine) == 1 and mine[0]["feedback"] is None
    db.save_feedback(mine[0]["id"], a["id"], 5, "great")
    db.save_feedback(mine[0]["id"], a["id"], 4, "good")   # update, not duplicate
    assert db.get_teams_for_student(a["id"])[0]["feedback"] == {"rating": 4, "comment": "good"}
    rows = db.get_feedback_rows()
    assert len(rows) == 1 and rows[0]["features"] == {"avg_skill": 3.0}
