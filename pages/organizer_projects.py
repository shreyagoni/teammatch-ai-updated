"""Organizer page: create hackathons, add problem statements, import participants."""
import csv
import io
from urllib.parse import urlparse

import pandas as pd
import streamlit as st

import auth
import db
import ui
from constants import DOMAINS, ROLES, SKILLS
from matching.features import mean_skill
from session import require_role

user = require_role("organizer")


def valid_google_form_url(value):
    parsed = urlparse((value or "").strip())
    return parsed.scheme in {"http", "https"} and (
        parsed.netloc == "forms.gle" or parsed.netloc == "google.com" or
        parsed.netloc.endswith(".google.com"))

ui.hero("Hackathons and problems", "Create an event, add its problem statements, import a roster, "
        "and see who has joined.", eyebrow="Organizer")

with st.expander("Create a new hackathon", expanded=not db.list_projects(user["id"])):
    with st.form("new_project"):
        name = st.text_input("Hackathon name")
        team_size = st.number_input("Team size", min_value=2, max_value=8, value=4, step=1)
        required = st.multiselect("Roles every team should cover", ROLES, default=ROLES[:3])
        submission_form_url = st.text_input(
            "Google Form URL for project link + presentation (optional)",
            placeholder="https://forms.gle/...")
        if st.form_submit_button("Create hackathon"):
            if not name.strip():
                st.error("Please enter a name.")
            elif len(required) > team_size:
                st.error("You asked for more roles than there are seats in a team.")
            elif submission_form_url.strip() and not valid_google_form_url(submission_form_url):
                st.error("Please enter a Google Forms link (forms.gle or google.com/forms).")
            else:
                db.create_project(name.strip(), int(team_size), required, user["id"],
                                  submission_form_url.strip())
                st.success(f"Created '{name.strip()}'.")
                st.rerun()

events = db.list_projects(user["id"])
if not events:
    st.info("Create your first hackathon above.")
    st.stop()

event = st.selectbox("Hackathon", events,
                     format_func=lambda p: f"{p['name']} (teams of {p['team_size']})")
problems = db.list_problems(event["id"])
students = db.list_student_profiles()

ui.stat_tiles([(db.count_students(), "Participants registered"), (len(students), "With a complete profile"),
               (len(problems), "Problem statements"), (event["team_size"], "Team size")])
if event.get("locked"):
    ui.render(ui.notice_html("This hackathon is locked. Unlock it on the matching page to run matching again."))

with st.expander("Project submission form", expanded=not bool(event.get("submission_form_url"))):
    st.caption("Create a Google Form with fields for the project link and presentation link, then paste it here. "
               "Participants will see the submission button in their team workspace.")
    with st.form("submission_form_settings"):
        submission_url = st.text_input("Google Form URL", value=event.get("submission_form_url", ""),
                                       placeholder="https://forms.gle/...")
        if st.form_submit_button("Save submission form"):
            if submission_url.strip() and not valid_google_form_url(submission_url):
                st.error("Please enter a Google Forms link (forms.gle or google.com/forms).")
            else:
                db.update_submission_form_url(event["id"], submission_url)
                st.success("Submission form saved.")
                st.rerun()

tab_problems, tab_people, tab_import = st.tabs(
    ["Problem statements", "Participants", "Import roster"])

with tab_problems:
    with st.form("new_problem", clear_on_submit=True):
        title = st.text_input("Problem title")
        description = st.text_area("Short description (optional)")
        col_a, col_b = st.columns(2)
        domain = col_a.selectbox("Theme", DOMAINS)
        needed = col_b.multiselect("Skills this problem needs (up to 6)", SKILLS, max_selections=6)
        if st.form_submit_button("Add problem statement"):
            if not title.strip():
                st.error("Please enter a title.")
            elif not needed:
                st.error("Pick at least one skill, so the AI can match teams to the problem.")
            else:
                db.add_problem(event["id"], title.strip(), description.strip(), domain, needed)
                st.success("Problem added.")
                st.rerun()

    if not problems:
        st.info("No problem statements yet. Without any, teams still get a project name, "
                "but no problem is assigned.")
    for problem in problems:
        ui.render(ui.problem_card_html(problem))
        if st.button("Remove", key=f"del_{problem['id']}"):
            db.delete_problem(problem["id"])
            st.rerun()

with tab_people:
    if students:
        st.dataframe(pd.DataFrame([{
            "Name": s["name"], "Username": s["username"], "Preferred role": s["role"],
            "Email": s.get("email") or "",
            "Year": s.get("year") or "",
            "Avg skill": round(mean_skill(s), 1),
            "Skills": ", ".join(f"{k} ({v})" for k, v in s["skills"].items()),
            "Free blocks": len(s["availability"]),
            "GitHub": s.get("github") or ""} for s in students]), hide_index=True)
        st.warning("Removing a participant deletes their account and removes them from future matching. "
                   "Run matching again after removing someone from an existing event.")
        person = st.selectbox("Participant to remove", students,
                              format_func=lambda s: f"{s['name']} (@{s['username']})",
                              key="remove_participant")
        confirm_remove = st.checkbox("I understand this permanently removes the participant account.",
                                     key="confirm_remove_participant")
        if st.button("Remove participant", key="remove_participant_button", disabled=not confirm_remove):
            db.delete_user(person["id"])
            st.success(f"Removed {person['name']}.")
            st.rerun()
    else:
        st.info("Nobody has completed a profile yet.")

with tab_import:
    st.markdown("Upload a CSV with columns **username**, **name**, optional **email** and **password**. "
                "Existing usernames are skipped. Default password is `welcome123`.")
    st.download_button(
        "Download CSV template",
        "username,name,email,password\nasha,Asha Rao,asha@example.com,welcome123\n",
        file_name="teammatch_roster.csv", mime="text/csv")
    uploaded = st.file_uploader("Roster CSV", type=["csv"])
    if uploaded and st.button("Import participants"):
        text = uploaded.getvalue().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames or "username" not in {h.strip().lower() for h in reader.fieldnames}:
            st.error("CSV needs a username column.")
        else:
            created, skipped, errors = 0, 0, []
            for row in reader:
                lookup = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
                username = lookup.get("username", "")
                name = lookup.get("name") or username
                email = lookup.get("email", "")
                password = lookup.get("password") or "welcome123"
                if not username:
                    continue
                if db.get_user_by_username(username.lower()):
                    skipped += 1
                    continue
                try:
                    auth.register(username, name, password, "student", email=email)
                    created += 1
                except auth.AuthError as e:
                    errors.append(f"{username}: {e}")
            st.success(f"Imported {created} accounts. Skipped {skipped} existing usernames.")
            for err in errors[:8]:
                st.warning(err)
