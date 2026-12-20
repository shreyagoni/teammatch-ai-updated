"""Participant home page: readiness, team progress, and the latest updates."""
import streamlit as st

import db
import ui
from constants import MAX_SKILLS, MIN_SKILLS
from matching.features import shared_slots
from session import require_role


def profile_checklist(profile):
    """Return the required profile checks as (label, complete) pairs."""
    return [
        ("Profile saved", profile is not None),
        ("Enough skills selected", bool(profile and MIN_SKILLS <= len(profile["skills"]) <= MAX_SKILLS)),
        ("Availability added", bool(profile and profile["availability"])),
    ]


def task_progress(team, done):
    """Return completed and total suggested tasks for a team."""
    total = len(team.get("tasks", []))
    completed = sum(1 for item in team.get("tasks", []) if done.get(item["name"], False))
    return completed, total


user = require_role("student")
profile = db.get_profile(user["id"])
teams = db.get_teams_for_student(user["id"])
events = db.list_projects()
checks = profile_checklist(profile)
complete_checks = sum(complete for _, complete in checks)
profile_percent = round(complete_checks / len(checks) * 100)

ui.hero(f"Welcome back, {user['name']}",
        "A quick view of your readiness, team progress, and the latest hackathon updates.",
        eyebrow="Participant dashboard")

outstanding_tasks = 0
for team in teams:
    done = db.task_done_map(team["id"])
    completed, total = task_progress(team, done)
    outstanding_tasks += total - completed

ui.stat_tiles([
    (f"{profile_percent}%", "Profile ready"),
    (len(events), "Hackathons"),
    (len(teams), "Teams formed"),
    (outstanding_tasks, "Open tasks"),
])

left, right = st.columns([1, 1], gap="large")
with left:
    st.subheader("Profile readiness")
    st.progress(profile_percent / 100)
    for label, complete in checks:
        st.write(f"{'✅' if complete else '⬜'} {label}")
    if profile_percent < 100:
        st.caption("Finish these checks before matching so the organizer has enough information to place you well.")
        st.page_link("pages/student_profile.py", label="Complete my profile", icon="🧑‍💻")
    else:
        st.success("Your profile is ready for matching.")

with right:
    st.subheader("What to do next")
    next_steps = []
    if profile_percent < 100:
        next_steps.append("Complete your profile and availability.")
    if not events:
        next_steps.append("Wait for an organizer to create a hackathon.")
    elif not teams:
        next_steps.append("Browse problem statements and star the ones you like.")
    for team in teams:
        done = db.task_done_map(team["id"])
        completed, total = task_progress(team, done)
        if total and completed < total:
            next_steps.append(f"Finish {total - completed} task(s) for {team['event_name']}.")
        if not team.get("feedback"):
            next_steps.append(f"Share feedback about your {team['event_name']} team.")
    if next_steps:
        for item in next_steps[:5]:
            st.write(f"• {item}")
    else:
        st.success("You are all caught up.")

st.subheader("Your team progress")
if not teams:
    st.info("No team has been formed yet. Once an organizer runs matching, your team will appear here.")
else:
    for team in teams:
        done = db.task_done_map(team["id"])
        completed, total = task_progress(team, done)
        title = team["project_name"] or f"Team {team['team_no']}"
        with st.expander(f"{team['event_name']} · {title}", expanded=len(teams) == 1):
            summary = st.columns(4)
            summary[0].metric("Team score", f"{team['score']:.0f}/100")
            summary[1].metric("Members", len(team["members"]))
            summary[2].metric("Tasks", f"{completed}/{total}" if total else "—")
            summary[3].metric("Shared slots", len(shared_slots(team["members"])))
            if team.get("problem"):
                st.caption(f"Problem: {team['problem']['title']}")
            if total:
                st.progress(completed / total)
            latest = db.list_team_messages(team["id"], limit=1)
            if latest:
                st.caption(f"Latest chat: {latest[0]['name']} — {latest[0]['body']}")
            st.page_link("pages/student_team.py", label="Open team workspace", icon="🤝")

st.subheader("Latest announcements")
announcements = []
for event in events:
    for note in db.list_announcements(event["id"], limit=3):
        announcements.append({**note, "event_name": event["name"]})
announcements.sort(key=lambda note: note["id"], reverse=True)
if announcements:
    for note in announcements[:6]:
        ui.render(ui.notice_html(f"{note['event_name']} · {note['name']}: {note['body']}"))
else:
    st.caption("No organizer announcements yet.")
