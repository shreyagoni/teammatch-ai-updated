"""Participant page: browse, search and star problem statements."""
import streamlit as st

import db
import ui
from constants import DOMAINS
from session import require_role

user = require_role("student")

ui.hero("Problem statements", "Star the challenges you care about. When teams are formed, "
        "the matcher prefers problems that teammates starred — if the skills still fit.",
        eyebrow="Hackathon")

events = db.list_projects()
if not events:
    st.info("No hackathon has been created yet. Check back soon.")
    st.stop()

stars = db.starred_problem_ids(user["id"])
query = st.text_input("Search titles and descriptions")
theme = st.selectbox("Theme", ["All"] + DOMAINS)

for event in events:
    st.subheader(event["name"])
    st.caption(f"Teams of {event['team_size']}")
    announcements = db.list_announcements(event["id"], limit=3)
    for note in announcements:
        ui.render(ui.notice_html(f"{note['name']}: {note['body']}"))
    problems = db.list_problems(event["id"])
    if not problems:
        st.write("The organizer hasn't added problem statements yet.")
        continue
    shown = 0
    for problem in problems:
        blob = f"{problem['title']} {problem['description']} {problem['domain']}".lower()
        if query and query.lower() not in blob:
            continue
        if theme != "All" and problem["domain"] != theme:
            continue
        shown += 1
        starred = problem["id"] in stars
        ui.render(ui.problem_card_html(problem, starred=starred))
        label = "Unstar" if starred else "Star this problem"
        if st.button(label, key=f"star_{problem['id']}"):
            db.set_problem_star(user["id"], problem["id"], not starred)
            st.rerun()
    if shown == 0:
        st.caption("No problem statements match that search.")
