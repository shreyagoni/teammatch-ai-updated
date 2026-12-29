"""TeamMatch AI - entry point.   Run with:  streamlit run app.py

Shows a login/register screen. After login, participants and organizers each get
their own set of pages (defined with st.navigation, files live in pages/).
"""
import streamlit as st
import os

import auth
import db
import ui
from session import current_user, login, logout

st.set_page_config(page_title="TeamMatch AI", page_icon="\U0001F680", layout="wide")
ui.inject_css()
db.init_db()


def _secret(name):
    """Read a deployment secret without requiring it in local development."""
    value = os.environ.get(name)
    if value:
        return value
    try:
        return st.secrets.get(name, "")
    except Exception:
        return ""


def _bootstrap_deployment_accounts():
    """Create optional hosted demo accounts from private Streamlit secrets."""
    accounts = [
        ("TEAMMATCH_PARTICIPANT_USERNAME", "TEAMMATCH_PARTICIPANT_NAME",
         "TEAMMATCH_PARTICIPANT_PASSWORD", "student"),
        ("TEAMMATCH_ORGANIZER_USERNAME", "TEAMMATCH_ORGANIZER_NAME",
         "TEAMMATCH_ORGANIZER_PASSWORD", "organizer"),
    ]
    organizer_id = None
    for username_key, name_key, password_key, role in accounts:
        username = _secret(username_key).strip().lower()
        name = _secret(name_key).strip()
        password = _secret(password_key)
        if not username or not name or not password or db.get_user_by_username(username):
            if role == "organizer" and username:
                existing = db.get_user_by_username(username)
                organizer_id = existing["id"] if existing else organizer_id
            continue
        created = db.create_user(username, name, auth.hash_password(password), role)
        if role == "organizer":
            organizer_id = created["id"]

    # The committed demo event is owned by the hosted organizer account when
    # one is configured, so it appears immediately in the organizer dashboard.
    if organizer_id:
        with db.connection() as conn:
            conn.execute("UPDATE projects SET created_by = ? WHERE name = ?",
                         (organizer_id, "Campus Hackathon 2026"))


_bootstrap_deployment_accounts()


def _ensure_builtin_demo_state():
    """Make a fresh hosted instance start with the complete demo experience."""
    from seed_demo import main as seed_demo
    from matching.matcher import FormulaScorer, form_teams
    from matching.projects import plan_projects

    seed_demo()
    organizer_username = _secret("TEAMMATCH_ORGANIZER_USERNAME").strip().lower()
    organizer = db.get_user_by_username(organizer_username) if organizer_username else None
    projects = db.list_projects()
    if not projects:
        return
    project = next((item for item in projects if item["name"] == "Campus Hackathon 2026"), projects[0])
    if organizer:
        with db.connection() as conn:
            conn.execute("UPDATE projects SET created_by = ? WHERE id = ?",
                         (organizer["id"], project["id"]))

    if db.get_latest_teams(project["id"]):
        return
    students = db.list_student_profiles()
    problems = db.list_problems(project["id"])
    if len(students) < 2:
        return
    results = form_teams(students, project["team_size"], project["required_roles"],
                         FormulaScorer(), constraints=db.matching_constraints())
    plans = plan_projects([result.members for result in results], problems,
                          favorites=db.favorite_map())
    db.save_teams(project["id"], [
        {"member_ids": [member["id"] for member in result.members],
         "score": result.score, "explanation": result.explanation,
         "features": result.features, **plan}
        for result, plan in zip(results, plans)
    ])


_ensure_builtin_demo_state()


def login_screen():
    ui.hero("TeamMatch AI",
            "Share your skills. We build a balanced team, pick the problem statement that fits "
            "you best and name your project.", eyebrow="Hackathon team builder")
    left, right = st.columns([1, 1], gap="large")

    with left:
        tab_login, tab_register = st.tabs(["Log in", "Create account"])
        with tab_login:
            with st.form("login_form"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Log in")
            if submitted:
                user = auth.authenticate(username, password)
                if user:
                    login(user)
                    st.rerun()
                else:
                    st.error("Wrong username or password.")

        with tab_register:
            with st.form("register_form"):
                name = st.text_input("Full name")
                email = st.text_input("Email address (optional, for notifications)")
                username = st.text_input("Choose a username")
                password = st.text_input("Choose a password (8+ characters)", type="password")
                role = st.selectbox("I am a", ["student", "organizer"],
                                    format_func=lambda r: "participant" if r == "student" else "organizer")
                code = st.text_input("Organizer code (organizers only)", type="password")
                submitted = st.form_submit_button("Create account")
            if submitted:
                try:
                    login(auth.register(username, name, password, role, code, email=email))
                    st.rerun()
                except auth.AuthError as e:
                    st.error(str(e))

    with right:
        ui.render(
            '<div class="tm-problem-card"><h4>How it works</h4>'
            '<p><b>1.</b> Participants save their skills, free time and teammate preferences.</p>'
            '<p><b>2.</b> Organizers add the hackathon problem statements (participants can star favourites).</p>'
            '<p><b>3.</b> The AI forms balanced teams, gives each team the problem it fits best, '
            'invents a project name and suggests who does what — then the team can chat and meet.</p></div>')


user = current_user()
if user is None:
    login_screen()
    st.stop()

with st.sidebar:
    st.markdown("### \U0001F680 TeamMatch AI")
    st.write(f"**{user['name']}**")
    st.caption("Participant" if user["role"] == "student" else "Organizer")
    notes = db.unread_notifications(user["id"])
    if notes:
        st.markdown(f"**{len(notes)} new updates**")
        for n in notes[:5]:
            st.caption(f"{n['title']} — {n['body']}")
        if st.button("Mark updates as read"):
            db.mark_notifications_read(user["id"])
            st.rerun()
    with st.expander("Change password"):
        current = st.text_input("Current password", type="password", key="pw_old")
        new_pw = st.text_input("New password", type="password", key="pw_new")
        if st.button("Update password"):
            try:
                auth.change_password(user["id"], current, new_pw)
                st.success("Password updated.")
            except auth.AuthError as e:
                st.error(str(e))
    if st.button("Log out"):
        logout()
        st.rerun()

if user["role"] == "student":
    pages = [
        st.Page("pages/student_dashboard.py", title="Dashboard", icon="📊", default=True),
        st.Page("pages/student_profile.py", title="My profile", icon="\U0001F9D1‍\U0001F4BB"),
        st.Page("pages/student_problems.py", title="Problem statements", icon="\U0001F4A1"),
        st.Page("pages/student_team.py", title="My team", icon="\U0001F91D"),
    ]
else:
    pages = [
        st.Page("pages/organizer_projects.py", title="Hackathons and problems", icon="\U0001F3C6", default=True),
        st.Page("pages/organizer_matching.py", title="Run matching", icon="⚡"),
        st.Page("pages/organizer_judging.py", title="Judging", icon="🏆"),
        st.Page("pages/organizer_profile.py", title="My profile", icon="🧑‍💼"),
    ]

st.navigation(pages).run()
