"""Participant page: skills, preferred role, availability, and teammate preferences."""
import streamlit as st

import db
import ui
from constants import BLOCKS, DAYS, MAX_SKILLS, MIN_SKILLS, ROLES, SKILLS
from session import require_role

user = require_role("student")
profile = db.get_profile(user["id"])
saved_skills = profile["skills"] if profile else {}
saved_slots = set(profile["availability"]) if profile else set()
saved_role = profile["role"] if profile else ROLES[0]
prefs = db.get_preferences(user["id"])

ui.hero("My profile", "Tell the matcher what you are good at, when you can work, and who you "
        "would like (or rather not) to be teamed with.", eyebrow="Participant")
if profile is None:
    st.info("You haven't saved a profile yet, so you can't be put into a team until you do.")

name = st.text_input("Full name", value=user["name"])
email = st.text_input("Email address (optional, for email notifications)",
                      value=user.get("email", ""))
role = st.selectbox("The role I like best", ROLES, index=ROLES.index(saved_role))
year = st.selectbox(
    "Year of study (optional)",
    ["", "1st year", "2nd year", "3rd year", "4th year", "Masters", "PhD"],
    index=max(0, ["", "1st year", "2nd year", "3rd year", "4th year", "Masters", "PhD"].index(
        profile["year"] if profile and profile.get("year") in
        ["", "1st year", "2nd year", "3rd year", "4th year", "Masters", "PhD"] else "")))
bio = st.text_area("Short bio (optional)", value=profile["bio"] if profile else "", max_chars=280)
github = st.text_input("GitHub username or URL (optional)", value=profile["github"] if profile else "")

chosen = st.multiselect(
    f"My skills (pick {MIN_SKILLS} to {MAX_SKILLS})", SKILLS,
    default=[s for s in SKILLS if s in saved_skills], max_selections=MAX_SKILLS)

levels = {}
if chosen:
    st.caption("Rate each skill: 1 = beginner, 3 = comfortable, 5 = expert")
    cols = st.columns(2)
    for i, skill in enumerate(chosen):
        levels[skill] = cols[i % 2].slider(skill, 1, 5, int(saved_skills.get(skill, 3)), key=f"level_{skill}")

st.subheader("Weekly availability")
st.caption("Tick every block when you could work with your team.")
header = st.columns(len(BLOCKS) + 1)
for k, (block, hours) in enumerate(BLOCKS.items()):
    header[k + 1].markdown(f"**{block}**  \n{hours}")

selected_slots = []
for day in DAYS:
    row = st.columns(len(BLOCKS) + 1)
    row[0].write(day)
    for k, block in enumerate(BLOCKS):
        slot = f"{day} {block}"
        if row[k + 1].checkbox(slot, value=slot in saved_slots, key=f"slot_{slot}",
                               label_visibility="collapsed"):
            selected_slots.append(slot)

others = [s for s in db.list_student_profiles() if s["id"] != user["id"]]
st.subheader("Teammate preferences")
st.caption("Optional. The matcher tries to honour these without breaking team balance.")
labels = {s["id"]: f"{s['name']} ({s['role']})" for s in others}
prefer = st.multiselect("Prefer to work with", others,
                        default=[s for s in others if s["id"] in prefs["prefer"]],
                        format_func=lambda s: labels[s["id"]], key="prefer_people")
avoid = st.multiselect("Rather not be grouped with", others,
                       default=[s for s in others if s["id"] in prefs["avoid"]],
                       format_func=lambda s: labels[s["id"]], key="avoid_people")

ui.render("".join(ui.chip(f"{s} {l}/5", "skill") for s, l in levels.items())
          + ui.chip(f"{len(selected_slots)} free blocks", "domain"))

if st.button("Save profile", type="primary"):
    if not MIN_SKILLS <= len(levels) <= MAX_SKILLS:
        st.error(f"Please choose between {MIN_SKILLS} and {MAX_SKILLS} skills.")
    elif not selected_slots:
        st.error("Please tick at least one availability block.")
    else:
        if len(name.strip()) < 2:
            st.error("Please enter your name.")
            st.stop()
        if email.strip() and "@" not in email:
            st.error("Please enter a valid email address.")
            st.stop()
        db.update_user_profile(user["id"], name, email)
        st.session_state["user"].update({"name": name.strip(), "email": email.strip().lower()})
        db.save_profile(user["id"], role, levels, selected_slots, bio=bio, github=github, year=year)
        db.save_preferences(user["id"], [s["id"] for s in prefer], [s["id"] for s in avoid])
        st.success("Profile saved. You're ready to be matched!")
        if len(selected_slots) < 4:
            st.warning("Tip: more free blocks make it easier to find a team with matching times.")
