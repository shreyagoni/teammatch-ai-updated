"""SQLite storage. Every function opens its own short-lived connection (safe with Streamlit)."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from constants import DEFAULT_JUDGING_CRITERIA

DB_PATH = Path(os.environ.get("TEAMMATCH_DB", Path(__file__).resolve().parent / "teammatch.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('student', 'organizer'))
);
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    preferred_role TEXT NOT NULL,
    skills_json TEXT NOT NULL,
    availability_json TEXT NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS projects (          -- a hackathon / event
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    team_size INTEGER NOT NULL,
    required_roles_json TEXT NOT NULL,
    created_by INTEGER REFERENCES users(id),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS problems (          -- problem statements of a hackathon
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    domain TEXT NOT NULL DEFAULT '',
    skills_json TEXT NOT NULL DEFAULT '[]'     -- skills the problem needs
);
CREATE TABLE IF NOT EXISTS teams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    run_id INTEGER NOT NULL,          -- 1, 2, 3... each time matching is run for an event
    team_no INTEGER NOT NULL,
    score REAL NOT NULL,
    explanation TEXT NOT NULL,
    features_json TEXT NOT NULL       -- kept so feedback can be used for retraining later
);
CREATE TABLE IF NOT EXISTS team_members (
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (team_id, user_id)
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (team_id, user_id)
);
CREATE TABLE IF NOT EXISTS preferences (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    other_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('prefer', 'avoid')),
    PRIMARY KEY (user_id, other_user_id)
);
CREATE TABLE IF NOT EXISTS problem_stars (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    problem_id INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, problem_id)
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id INTEGER REFERENCES teams(id) ON DELETE CASCADE,
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS task_checks (
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    member_name TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (team_id, member_name)
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    read INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS judging_criteria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    weight REAL NOT NULL CHECK (weight > 0),
    position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS judge_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    criterion_id INTEGER NOT NULL REFERENCES judging_criteria(id) ON DELETE CASCADE,
    judge_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 10),
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (team_id, criterion_id, judge_id)
);
"""

# Columns added to `teams` for the hackathon features. They are added with ALTER TABLE
# so a database created by an older version of the app is upgraded in place.
_TEAM_COLUMNS = {
    "problem_id": "INTEGER REFERENCES problems(id) ON DELETE SET NULL",
    "project_name": "TEXT NOT NULL DEFAULT ''",
    "project_idea": "TEXT NOT NULL DEFAULT ''",
    "tasks_json": "TEXT NOT NULL DEFAULT '[]'",
    "problem_fit": "REAL",
    "problem_note": "TEXT NOT NULL DEFAULT ''",
}
_PROFILE_COLUMNS = {
    "bio": "TEXT NOT NULL DEFAULT ''",
    "github": "TEXT NOT NULL DEFAULT ''",
    "year": "TEXT NOT NULL DEFAULT ''",
}
_USER_COLUMNS = {
    "email": "TEXT NOT NULL DEFAULT ''",
}
_PROJECT_COLUMNS = {
    "locked": "INTEGER NOT NULL DEFAULT 0",
    "submission_form_url": "TEXT NOT NULL DEFAULT ''",
}


@contextmanager
def connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _add_missing_columns(conn, table, columns):
    existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    for column, ddl in columns.items():
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db():
    with connection() as conn:
        conn.executescript(SCHEMA)
        _add_missing_columns(conn, "users", _USER_COLUMNS)
        _add_missing_columns(conn, "teams", _TEAM_COLUMNS)
        _add_missing_columns(conn, "profiles", _PROFILE_COLUMNS)
        _add_missing_columns(conn, "projects", _PROJECT_COLUMNS)
        # Upgrade existing hackathons created before judging was added.
        project_ids = [r[0] for r in conn.execute("SELECT id FROM projects").fetchall()]
        for project_id in project_ids:
            has_criteria = conn.execute(
                "SELECT 1 FROM judging_criteria WHERE project_id = ? LIMIT 1", (project_id,)
            ).fetchone()
            if not has_criteria:
                conn.executemany(
                    "INSERT INTO judging_criteria (project_id, name, description, weight, position) "
                    "VALUES (?, ?, ?, ?, ?)",
                    [(project_id, item["name"], item["description"], item["weight"], position)
                     for position, item in enumerate(DEFAULT_JUDGING_CRITERIA)])


# ------------------------------------------------------------------ users
def create_user(username, name, password_hash, role, email=""):
    """Insert a user and return it (without the hash). Raises ValueError if the username exists."""
    try:
        with connection() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, name, email, password_hash, role) VALUES (?, ?, ?, ?, ?)",
                (username, name, email.strip().lower(), password_hash, role))
            return {"id": cur.lastrowid, "username": username, "name": name,
                    "email": email.strip().lower(), "role": role}
    except sqlite3.IntegrityError:
        raise ValueError("That username is already taken.")


def get_user_by_username(username):
    """Return the user row as a dict INCLUDING password_hash, or None."""
    with connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id):
    with connection() as conn:
        row = conn.execute(
            "SELECT id, username, name, email, role FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def update_user_profile(user_id, name, email=""):
    """Update the editable account details used by the profile and notifications."""
    with connection() as conn:
        conn.execute("UPDATE users SET name = ?, email = ? WHERE id = ?",
                     (name.strip(), email.strip().lower(), user_id))


def update_username(user_id, username):
    """Update a username, used by the demo-data migration."""
    with connection() as conn:
        conn.execute("UPDATE users SET username = ? WHERE id = ?",
                     (username.strip().lower(), user_id))


def delete_user(user_id):
    """Remove a participant or organizer and all records owned by that account."""
    with connection() as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


remove_user = delete_user


def update_password_hash(user_id, password_hash):
    with connection() as conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))


def count_students():
    with connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM users WHERE role = 'student'").fetchone()[0]


# --------------------------------------------------------------- profiles
def save_profile(user_id, preferred_role, skills, availability, bio="", github="", year=""):
    """skills: {skill: level 1-5}; availability: list of slot strings."""
    with connection() as conn:
        conn.execute(
            """INSERT INTO profiles (user_id, preferred_role, skills_json, availability_json,
                                     bio, github, year)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                   preferred_role = excluded.preferred_role,
                   skills_json = excluded.skills_json,
                   availability_json = excluded.availability_json,
                   bio = excluded.bio,
                   github = excluded.github,
                   year = excluded.year,
                   updated_at = CURRENT_TIMESTAMP""",
            (user_id, preferred_role, json.dumps(skills), json.dumps(sorted(availability)),
             bio.strip(), github.strip(), year.strip()))


def update_profile_year(user_id, year):
    """Update only the education year without overwriting the rest of a profile."""
    with connection() as conn:
        conn.execute("UPDATE profiles SET year = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                     (year.strip(), user_id))


def _student_from_row(row):
    """Turn a users+profiles row into the student dict the matcher uses."""
    keys = row.keys()
    return {"id": row["id"], "name": row["name"], "username": row["username"],
            "email": row["email"] if "email" in keys else "",
            "role": row["preferred_role"],
            "skills": json.loads(row["skills_json"]),
            "availability": frozenset(json.loads(row["availability_json"])),
            "bio": row["bio"] if "bio" in keys else "",
            "github": row["github"] if "github" in keys else "",
            "year": row["year"] if "year" in keys else ""}


_STUDENT_SQL = """SELECT u.id, u.name, u.username, u.email, p.preferred_role, p.skills_json, p.availability_json,
                         p.bio, p.github, p.year
                  FROM users u JOIN profiles p ON p.user_id = u.id"""


def get_profile(user_id):
    with connection() as conn:
        row = conn.execute(_STUDENT_SQL + " WHERE u.id = ?", (user_id,)).fetchone()
        return _student_from_row(row) if row else None


def list_student_profiles():
    """All students who have completed a profile, as matcher-ready dicts."""
    with connection() as conn:
        rows = conn.execute(_STUDENT_SQL + " WHERE u.role = 'student' ORDER BY u.id").fetchall()
        return [_student_from_row(r) for r in rows]


# ------------------------------------------------- hackathons (projects)
def create_project(name, team_size, required_roles, created_by, submission_form_url=""):
    with connection() as conn:
        cur = conn.execute(
            "INSERT INTO projects (name, team_size, required_roles_json, created_by, submission_form_url) "
            "VALUES (?, ?, ?, ?, ?)",
            (name, team_size, json.dumps(required_roles), created_by, submission_form_url.strip()))
        project_id = cur.lastrowid
        # Every event starts with a practical rubric; organizers can customize it later.
        conn.executemany(
            "INSERT INTO judging_criteria (project_id, name, description, weight, position) "
            "VALUES (?, ?, ?, ?, ?)",
            [(project_id, item["name"], item["description"], item["weight"], position)
             for position, item in enumerate(DEFAULT_JUDGING_CRITERIA)])
        return project_id


def _project(row):
    keys = row.keys()
    return {"id": row["id"], "name": row["name"], "team_size": row["team_size"],
            "required_roles": json.loads(row["required_roles_json"]), "created_at": row["created_at"],
            "created_by": row["created_by"] if "created_by" in keys else None,
            "locked": bool(row["locked"]) if "locked" in keys else False,
            "submission_form_url": row["submission_form_url"] if "submission_form_url" in keys else ""}


def set_project_locked(project_id, locked):
    with connection() as conn:
        conn.execute("UPDATE projects SET locked = ? WHERE id = ?", (1 if locked else 0, project_id))


def update_submission_form_url(project_id, url):
    with connection() as conn:
        conn.execute("UPDATE projects SET submission_form_url = ? WHERE id = ?",
                     ((url or "").strip(), project_id))


def get_email_addresses(user_ids):
    ids = list(dict.fromkeys(int(uid) for uid in user_ids))
    if not ids:
        return []
    marks = ",".join("?" for _ in ids)
    with connection() as conn:
        rows = conn.execute(f"SELECT id, email FROM users WHERE id IN ({marks}) AND email <> ''", ids).fetchall()
    return [dict(r) for r in rows]


def list_projects(created_by=None):
    """List hackathons, optionally limited to the organizer who created them."""
    with connection() as conn:
        query = "SELECT * FROM projects"
        params = ()
        if created_by is not None:
            query += " WHERE created_by = ?"
            params = (created_by,)
        rows = conn.execute(query + " ORDER BY id DESC", params).fetchall()
        return [_project(r) for r in rows]


# -------------------------------------------------------------- judging
def list_judging_criteria(project_id):
    with connection() as conn:
        rows = conn.execute(
            "SELECT id, project_id, name, description, weight, position "
            "FROM judging_criteria WHERE project_id = ? ORDER BY position, id", (project_id,)).fetchall()
        return [dict(r) for r in rows]


def save_judging_criteria(project_id, criteria):
    """Replace an event's rubric and return its criteria.

    Existing criterion ids are updated in place so scores survive edits to names,
    descriptions, and weights. Removed criteria and their scores are deleted.
    """
    cleaned = []
    for position, item in enumerate(criteria):
        name = (item.get("name") or "").strip()
        description = (item.get("description") or "").strip()
        weight = float(item.get("weight", 0))
        if name and weight > 0:
            cleaned.append({"id": item.get("id"), "name": name,
                            "description": description, "weight": weight,
                            "position": position})
    if not cleaned:
        raise ValueError("Add at least one judging criterion.")
    if abs(sum(item["weight"] for item in cleaned) - 100) > 0.01:
        raise ValueError("Judging weights must add up to 100%.")

    with connection() as conn:
        existing = {r[0] for r in conn.execute(
            "SELECT id FROM judging_criteria WHERE project_id = ?", (project_id,)).fetchall()}
        kept = set()
        for item in cleaned:
            criterion_id = item["id"]
            if criterion_id is not None and int(criterion_id) in existing:
                criterion_id = int(criterion_id)
                conn.execute(
                    "UPDATE judging_criteria SET name = ?, description = ?, weight = ?, position = ? "
                    "WHERE id = ? AND project_id = ?",
                    (item["name"], item["description"], item["weight"], item["position"],
                     criterion_id, project_id))
            else:
                criterion_id = conn.execute(
                    "INSERT INTO judging_criteria (project_id, name, description, weight, position) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (project_id, item["name"], item["description"], item["weight"], item["position"])
                ).lastrowid
            kept.add(criterion_id)
        for criterion_id in existing - kept:
            conn.execute("DELETE FROM judging_criteria WHERE id = ? AND project_id = ?",
                         (criterion_id, project_id))
    return list_judging_criteria(project_id)


def _project_team_ids(conn, project_id):
    rows = conn.execute(
        "SELECT id FROM teams WHERE project_id = ? AND run_id = "
        "(SELECT MAX(run_id) FROM teams WHERE project_id = ?)", (project_id, project_id)).fetchall()
    return {r[0] for r in rows}


def save_judge_score(team_id, criterion_id, judge_id, score, comment=""):
    score = int(score)
    if not 1 <= score <= 10:
        raise ValueError("Scores must be between 1 and 10.")
    comment = (comment or "").strip()
    with connection() as conn:
        valid = conn.execute(
            """SELECT 1
               FROM teams t JOIN judging_criteria c ON c.project_id = t.project_id
               JOIN users u ON u.id = ?
               WHERE t.id = ? AND c.id = ? AND u.role = 'organizer'""",
            (judge_id, team_id, criterion_id)).fetchone()
        if not valid:
            raise ValueError("That team, criterion, or judge is not valid.")
        conn.execute(
            """INSERT INTO judge_scores (team_id, criterion_id, judge_id, score, comment)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(team_id, criterion_id, judge_id) DO UPDATE SET
                   score = excluded.score, comment = excluded.comment,
                   created_at = CURRENT_TIMESTAMP""",
            (team_id, criterion_id, judge_id, score, comment))


def get_judge_scores(project_id, judge_id=None):
    """Return saved scores for the latest team run in an event."""
    params = [project_id, project_id]
    judge_filter = ""
    if judge_id is not None:
        judge_filter = " AND js.judge_id = ?"
        params.append(judge_id)
    with connection() as conn:
        rows = conn.execute(
            """SELECT js.team_id, t.team_no, t.project_name, js.criterion_id,
                      c.name AS criterion_name, c.weight, js.judge_id,
                      u.name AS judge_name, js.score, js.comment
               FROM judge_scores js
               JOIN teams t ON t.id = js.team_id
               JOIN judging_criteria c ON c.id = js.criterion_id
               JOIN users u ON u.id = js.judge_id
               WHERE t.project_id = ? AND t.run_id = (
                   SELECT MAX(run_id) FROM teams WHERE project_id = ?)
               """ + judge_filter + " ORDER BY t.team_no, c.position, u.name",
            params).fetchall()
        return [dict(r) for r in rows]


def judging_results(project_id):
    """Calculate weighted team totals from all judges for the latest run.

    The total is on a 0-100 scale. Missing criteria are excluded from the
    partial total and represented by completion_percent, so incomplete entries
    are not mistaken for zero scores.
    """
    criteria = list_judging_criteria(project_id)
    teams = get_latest_teams(project_id)
    scores = get_judge_scores(project_id)
    by_team = {}
    for row in scores:
        by_team.setdefault(row["team_id"], {}).setdefault(row["criterion_id"], []).append(row["score"])
    results = []
    for team in teams:
        criterion_scores = by_team.get(team["id"], {})
        weighted = 0.0
        completed_weight = 0.0
        breakdown = []
        for criterion in criteria:
            values = criterion_scores.get(criterion["id"], [])
            average = sum(values) / len(values) if values else None
            if average is not None:
                weighted += average / 10 * criterion["weight"]
                completed_weight += criterion["weight"]
            breakdown.append({**criterion, "average": average, "judge_count": len(values)})
        results.append({**team, "weighted_score": weighted if completed_weight else None,
                        "completion_percent": completed_weight,
                        "breakdown": breakdown})
    results.sort(key=lambda item: (item["completion_percent"] == 100,
                                   item["weighted_score"] or -1), reverse=True)
    return results


def get_judging_result_for_team(team_id):
    """Return the latest judging result and individual judge scores for one team."""
    with connection() as conn:
        row = conn.execute(
            "SELECT project_id FROM teams WHERE id = ?", (team_id,)).fetchone()
    if not row:
        return None
    result = next((item for item in judging_results(row["project_id"])
                   if item["id"] == team_id), None)
    if result is None:
        return None
    result["judge_scores"] = [score for score in get_judge_scores(row["project_id"])
                               if score["team_id"] == team_id]
    return result


# --------------------------------------------------------------- problems
def add_problem(project_id, title, description, domain, skills):
    with connection() as conn:
        cur = conn.execute(
            """INSERT INTO problems (project_id, title, description, domain, skills_json)
               VALUES (?, ?, ?, ?, ?)""",
            (project_id, title, description, domain, json.dumps(skills)))
        return cur.lastrowid


def _problem(row):
    return {"id": row["id"], "project_id": row["project_id"], "title": row["title"],
            "description": row["description"], "domain": row["domain"],
            "skills": json.loads(row["skills_json"])}


def list_problems(project_id):
    with connection() as conn:
        rows = conn.execute("SELECT * FROM problems WHERE project_id = ? ORDER BY id",
                            (project_id,)).fetchall()
        return [_problem(r) for r in rows]


def delete_problem(problem_id):
    """Removes the problem; teams that were given it keep their name but lose the link."""
    with connection() as conn:
        conn.execute("DELETE FROM problems WHERE id = ?", (problem_id,))


# ------------------------------------------------------------------ teams
def save_teams(project_id, teams):
    """Store a new matching run.

    teams: list of dicts with member_ids, score, explanation, features and (optionally)
    problem_id, project_name, project_idea, tasks, problem_fit, problem_note.
    Older runs are kept (with their feedback); the newest run is the one shown to students."""
    with connection() as conn:
        run_id = conn.execute("SELECT COALESCE(MAX(run_id), 0) + 1 FROM teams WHERE project_id = ?",
                              (project_id,)).fetchone()[0]
        for number, team in enumerate(teams, start=1):
            cur = conn.execute(
                """INSERT INTO teams (project_id, run_id, team_no, score, explanation, features_json,
                                      problem_id, project_name, project_idea, tasks_json,
                                      problem_fit, problem_note)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (project_id, run_id, number, team["score"], team["explanation"],
                 json.dumps(team["features"]), team.get("problem_id"),
                 team.get("project_name", ""), team.get("project_idea", ""),
                 json.dumps(team.get("tasks", [])), team.get("problem_fit"),
                 team.get("problem_note", "")))
            conn.executemany("INSERT INTO team_members (team_id, user_id) VALUES (?, ?)",
                             [(cur.lastrowid, uid) for uid in team["member_ids"]])
        return run_id


def update_team_naming(team_id, project_name, project_idea, tasks):
    """Replace a team's generated project name, idea and task split."""
    with connection() as conn:
        conn.execute("UPDATE teams SET project_name = ?, project_idea = ?, tasks_json = ? WHERE id = ?",
                     (project_name, project_idea, json.dumps(tasks), team_id))


_LATEST_RUN = "t.run_id = (SELECT MAX(run_id) FROM teams WHERE project_id = t.project_id)"

_TEAM_SQL = """SELECT t.*, p.name AS event_name, p.submission_form_url AS submission_form_url,
                      pr.id AS pr_id, pr.title AS pr_title, pr.description AS pr_description,
                      pr.domain AS pr_domain, pr.skills_json AS pr_skills_json
               FROM teams t
               JOIN projects p ON p.id = t.project_id
               LEFT JOIN problems pr ON pr.id = t.problem_id"""


def _members(conn, team_id):
    rows = conn.execute(_STUDENT_SQL + " JOIN team_members tm ON tm.user_id = u.id "
                        "WHERE tm.team_id = ? ORDER BY u.name", (team_id,)).fetchall()
    return [_student_from_row(r) for r in rows]


def _team_dict(conn, r):
    problem = None
    if r["pr_id"] is not None:
        problem = {"id": r["pr_id"], "title": r["pr_title"], "description": r["pr_description"],
                   "domain": r["pr_domain"], "skills": json.loads(r["pr_skills_json"])}
    return {"id": r["id"], "team_no": r["team_no"], "score": r["score"],
            "explanation": r["explanation"], "event_name": r["event_name"],
            "submission_form_url": r["submission_form_url"] if "submission_form_url" in r.keys() else "",
            "project_name": r["project_name"], "project_idea": r["project_idea"],
            "tasks": json.loads(r["tasks_json"]), "problem_fit": r["problem_fit"],
            "problem_note": r["problem_note"], "problem": problem,
            "members": _members(conn, r["id"])}


def get_latest_teams(project_id):
    """Teams from the most recent matching run of a hackathon, with full member details."""
    with connection() as conn:
        rows = conn.execute(
            _TEAM_SQL + f" WHERE t.project_id = ? AND {_LATEST_RUN} ORDER BY t.team_no",
            (project_id,)).fetchall()
        return [_team_dict(conn, r) for r in rows]


def get_teams_for_student(user_id):
    """The student's team in each hackathon (latest run), plus any feedback they already gave."""
    with connection() as conn:
        rows = conn.execute(
            _TEAM_SQL + f""" JOIN team_members tm ON tm.team_id = t.id
                WHERE tm.user_id = ? AND {_LATEST_RUN} ORDER BY p.id DESC""",
            (user_id,)).fetchall()
        result = []
        for r in rows:
            team = _team_dict(conn, r)
            fb = conn.execute("SELECT rating, comment FROM feedback WHERE team_id = ? AND user_id = ?",
                              (r["id"], user_id)).fetchone()
            team["feedback"] = dict(fb) if fb else None
            result.append(team)
        return result


# --------------------------------------------------------------- feedback
def save_feedback(team_id, user_id, rating, comment=""):
    with connection() as conn:
        conn.execute(
            """INSERT INTO feedback (team_id, user_id, rating, comment) VALUES (?, ?, ?, ?)
               ON CONFLICT(team_id, user_id) DO UPDATE SET
                   rating = excluded.rating, comment = excluded.comment""",
            (team_id, user_id, rating, comment))


def get_feedback_rows():
    """Ratings with the team's features: the raw material for retraining on real data."""
    with connection() as conn:
        rows = conn.execute(
            """SELECT f.rating, f.comment, t.score AS predicted_score, t.features_json
               FROM feedback f JOIN teams t ON t.id = f.team_id""").fetchall()
        return [{"rating": r["rating"], "comment": r["comment"],
                 "predicted_score": r["predicted_score"],
                 "features": json.loads(r["features_json"])} for r in rows]


def list_feedback_for_project(project_id):
    with connection() as conn:
        rows = conn.execute(
            """SELECT u.name, f.rating, f.comment, t.team_no, t.project_name
               FROM feedback f
               JOIN teams t ON t.id = f.team_id
               JOIN users u ON u.id = f.user_id
               WHERE t.project_id = ? AND t.run_id = (
                   SELECT MAX(run_id) FROM teams WHERE project_id = t.project_id)
               ORDER BY t.team_no, u.name""",
            (project_id,)).fetchall()
        return [dict(r) for r in rows]


# ----------------------------------------------------------- preferences
def save_preferences(user_id, prefer_ids, avoid_ids):
    prefer_ids = {int(i) for i in prefer_ids if int(i) != user_id}
    avoid_ids = {int(i) for i in avoid_ids if int(i) != user_id} - prefer_ids
    with connection() as conn:
        conn.execute("DELETE FROM preferences WHERE user_id = ?", (user_id,))
        conn.executemany(
            "INSERT INTO preferences (user_id, other_user_id, kind) VALUES (?, ?, ?)",
            [(user_id, oid, "prefer") for oid in prefer_ids]
            + [(user_id, oid, "avoid") for oid in avoid_ids])


def get_preferences(user_id):
    with connection() as conn:
        rows = conn.execute(
            "SELECT other_user_id, kind FROM preferences WHERE user_id = ?", (user_id,)).fetchall()
    prefer, avoid = [], []
    for r in rows:
        (prefer if r["kind"] == "prefer" else avoid).append(r["other_user_id"])
    return {"prefer": prefer, "avoid": avoid}


def matching_constraints():
    """Undirected prefer/avoid pairs for the matcher."""
    with connection() as conn:
        rows = conn.execute("SELECT user_id, other_user_id, kind FROM preferences").fetchall()
    prefer, avoid = set(), set()
    for r in rows:
        pair = tuple(sorted((r["user_id"], r["other_user_id"])))
        (prefer if r["kind"] == "prefer" else avoid).add(pair)
    return {"prefer": sorted(prefer), "avoid": sorted(avoid)}


# -------------------------------------------------------- problem stars
def set_problem_star(user_id, problem_id, starred):
    with connection() as conn:
        if starred:
            conn.execute(
                "INSERT OR IGNORE INTO problem_stars (user_id, problem_id) VALUES (?, ?)",
                (user_id, problem_id))
        else:
            conn.execute("DELETE FROM problem_stars WHERE user_id = ? AND problem_id = ?",
                         (user_id, problem_id))


def starred_problem_ids(user_id):
    with connection() as conn:
        rows = conn.execute(
            "SELECT problem_id FROM problem_stars WHERE user_id = ?", (user_id,)).fetchall()
        return {r["problem_id"] for r in rows}


def favorite_map():
    """user_id -> set of starred problem ids (used when assigning problems)."""
    with connection() as conn:
        rows = conn.execute("SELECT user_id, problem_id FROM problem_stars").fetchall()
    out = {}
    for r in rows:
        out.setdefault(r["user_id"], set()).add(r["problem_id"])
    return out


# -------------------------------------------------------------- messages
def add_message(user_id, body, team_id=None, project_id=None):
    body = (body or "").strip()
    if not body:
        raise ValueError("Message cannot be empty.")
    if len(body) > 800:
        raise ValueError("Keep messages under 800 characters.")
    with connection() as conn:
        conn.execute(
            "INSERT INTO messages (team_id, project_id, user_id, body) VALUES (?, ?, ?, ?)",
            (team_id, project_id, user_id, body))


def list_team_messages(team_id, limit=80):
    with connection() as conn:
        rows = conn.execute(
            """SELECT m.id, m.body, m.created_at, m.user_id, u.name
               FROM messages m JOIN users u ON u.id = m.user_id
               WHERE m.team_id = ? ORDER BY m.id DESC LIMIT ?""",
            (team_id, limit)).fetchall()
        return [dict(r) for r in reversed(rows)]


def list_announcements(project_id, limit=20):
    with connection() as conn:
        rows = conn.execute(
            """SELECT m.id, m.body, m.created_at, m.user_id, u.name
               FROM messages m JOIN users u ON u.id = m.user_id
               WHERE m.project_id = ? AND m.team_id IS NULL
               ORDER BY m.id DESC LIMIT ?""",
            (project_id, limit)).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------- task checks
def set_task_done(team_id, member_name, done):
    with connection() as conn:
        conn.execute(
            """INSERT INTO task_checks (team_id, member_name, done) VALUES (?, ?, ?)
               ON CONFLICT(team_id, member_name) DO UPDATE SET done = excluded.done""",
            (team_id, member_name, 1 if done else 0))


def task_done_map(team_id):
    with connection() as conn:
        rows = conn.execute(
            "SELECT member_name, done FROM task_checks WHERE team_id = ?", (team_id,)).fetchall()
        return {r["member_name"]: bool(r["done"]) for r in rows}


# -------------------------------------------------------- notifications
def add_notifications(user_ids, title, body=""):
    ids = list(dict.fromkeys(user_ids))
    if not ids:
        return
    with connection() as conn:
        conn.executemany(
            "INSERT INTO notifications (user_id, title, body) VALUES (?, ?, ?)",
            [(uid, title, body) for uid in ids])


def unread_notifications(user_id, limit=12):
    with connection() as conn:
        rows = conn.execute(
            """SELECT id, title, body, created_at FROM notifications
               WHERE user_id = ? AND read = 0 ORDER BY id DESC LIMIT ?""",
            (user_id, limit)).fetchall()
        return [dict(r) for r in rows]


def mark_notifications_read(user_id):
    with connection() as conn:
        conn.execute("UPDATE notifications SET read = 1 WHERE user_id = ? AND read = 0", (user_id,))


def list_student_ids():
    with connection() as conn:
        return [r[0] for r in conn.execute("SELECT id FROM users WHERE role = 'student'").fetchall()]
