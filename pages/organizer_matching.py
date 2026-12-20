"""Organizer page: form teams, lock results, announce, and review fairness."""
import pandas as pd
import streamlit as st

import db
import emailing
import ui
from matching.features import shared_slots
from matching.matcher import form_teams, load_model_scorer, random_baseline
from matching.projects import plan_projects, regenerate_names
from session import require_role

user = require_role("organizer")

ui.hero("Run matching", "One click: balanced teams, the best-fitting problem for each, "
        "a project name and a suggested split of work. Preferences and starred problems "
        "are taken into account.", eyebrow="Organizer")

events = db.list_projects(user["id"])
if not events:
    st.info("Create a hackathon first (page: Hackathons and problems).")
    st.stop()

event = st.selectbox("Hackathon", events, format_func=lambda p: f"{p['name']} (teams of {p['team_size']})")
students = db.list_student_profiles()
problems = db.list_problems(event["id"])
constraints = db.matching_constraints()
n_pref, n_avoid = len(constraints["prefer"]), len(constraints["avoid"])

ui.stat_tiles([(len(students), "Participants ready"), (len(problems), "Problem statements"),
               (event["team_size"], "Team size"),
               (f"{n_pref}/{n_avoid}", "Prefer / avoid pairs")])
if not problems:
    st.warning("This hackathon has no problem statements yet. Teams will still get project names.")
if event.get("locked"):
    ui.render(ui.notice_html("Matching is locked for this hackathon. Unlock to run it again."))

run_col, lock_col = st.columns(2)
if run_col.button("Run matching", type="primary", disabled=bool(event.get("locked"))):
    if len(students) < 2:
        st.error("At least 2 participants with a completed profile are needed.")
    else:
        try:
            scorer = load_model_scorer()
        except FileNotFoundError as e:
            st.error(str(e))
            st.stop()
        with st.spinner("Forming teams, honouring preferences, choosing problems..."):
            results = form_teams(students, event["team_size"], event["required_roles"], scorer,
                                 constraints=constraints)
            plans = plan_projects([r.members for r in results], problems, favorites=db.favorite_map())
            baseline = random_baseline(students, event["team_size"], event["required_roles"], scorer)
            db.save_teams(event["id"], [
                {"member_ids": [m["id"] for m in r.members], "score": r.score,
                 "explanation": r.explanation, "features": r.features, **plan}
                for r, plan in zip(results, plans)])
        st.session_state[f"baseline_{event['id']}"] = baseline
        st.session_state[f"variant_{event['id']}"] = 0
        for result in results:
            member_ids = [member["id"] for member in result.members]
            score = round(result.score)
            notification_title = f"Your team is ready for {event['name']}"
            notification_body = (
                f"Your AI match score is {score}/100. Open My team to see your teammates, "
                "problem and tasks.")
            db.add_notifications(member_ids, notification_title, notification_body)
            emailing.send_notification_emails(
                member_ids, notification_title,
                f"Your hackathon team is ready. Your AI match score is {score}/100. "
                "Open TeamMatch AI to see your teammates, problem and tasks.")
        st.success(f"Formed {len(results)} teams. Participants can now see them.")
        if len(students) < event["team_size"]:
            st.warning(f"Only {len(students)} participants for teams of {event['team_size']}: "
                       "everyone was put in a single team.")

if event.get("locked"):
    if lock_col.button("Unlock matching"):
        db.set_project_locked(event["id"], False)
        st.rerun()
else:
    if lock_col.button("Lock these teams"):
        db.set_project_locked(event["id"], True)
        st.rerun()

teams = db.get_latest_teams(event["id"])
if not teams:
    st.info("No teams yet for this hackathon. Click 'Run matching'.")
    st.stop()

scores = [t["score"] for t in teams]
fits = [t["problem_fit"] for t in teams if t["problem_fit"] is not None]
overlap = sum(1 for t in teams if shared_slots(t["members"]))
tiles = [(len(teams), "Teams"), (f"{sum(scores) / len(scores):.0f}", "Average team score"),
         (f"{min(scores):.0f}", "Lowest team score"),
         (f"{overlap}/{len(teams)}", "Teams with a shared slot")]
if fits:
    tiles.append((f"{sum(fits) / len(fits):.0%}", "Average problem fit"))
ui.stat_tiles(tiles)

baseline = st.session_state.get(f"baseline_{event['id']}")
if baseline is not None:
    st.caption("Same model, same participants: average score of TeamMatch AI teams vs purely random grouping.")
    st.bar_chart(pd.DataFrame({"Average team score": [baseline, sum(scores) / len(scores)]},
                              index=["Random grouping", "TeamMatch AI"]), color="#8b6cff")

roles = {}
for t in teams:
    for m in t["members"]:
        roles[m["role"]] = roles.get(m["role"], 0) + 1
if roles:
    st.caption("Preferred-role mix across the latest run")
    st.bar_chart(pd.DataFrame({"People": roles}), color="#19c3d9")

col_a, col_b, _ = st.columns([1, 1, 2])
if col_a.button("Suggest new names"):
    key = f"variant_{event['id']}"
    st.session_state[key] = st.session_state.get(key, 0) + 1
    for team_id, name, idea, tasks in regenerate_names(teams, st.session_state[key]):
        db.update_team_naming(team_id, name, idea, tasks)
    st.rerun()

rows = [{"Team": t["team_no"], "Project": t["project_name"],
         "Problem": t["problem"]["title"] if t["problem"] else "",
         "Problem fit": f"{t['problem_fit']:.0%}" if t["problem_fit"] is not None else "",
         "Team score": round(t["score"], 1),
         "Shared slots": ", ".join(shared_slots(t["members"])[:4]),
         "Members": "; ".join(f"{m['name']} ({m['role']})" for m in t["members"])} for t in teams]
col_b.download_button("Download CSV", pd.DataFrame(rows).to_csv(index=False).encode("utf-8"),
                      file_name=f"{event['name']}_teams.csv".replace(" ", "_"), mime="text/csv")

st.subheader("Announcement")
with st.form("announce", clear_on_submit=True):
    note = st.text_area("Message every participant about this hackathon", max_chars=800)
    if st.form_submit_button("Post announcement"):
        try:
            db.add_message(st.session_state["user"]["id"], note, project_id=event["id"])
            db.add_notifications(db.list_student_ids(), f"Update: {event['name']}", note[:160])
            emailing.send_notification_emails(
                db.list_student_ids(), f"Update: {event['name']}",
                "Your organizer posted a new hackathon update. Open TeamMatch AI to read it.")
            st.success("Posted. Participants will see it on Problem statements.")
        except ValueError as e:
            st.error(str(e))
for note in db.list_announcements(event["id"], limit=5):
    ui.render(ui.notice_html(f"{note['name']}: {note['body']}"))

feedback = db.list_feedback_for_project(event["id"])
if feedback:
    st.subheader("Team feedback")
    avg = sum(r["rating"] for r in feedback) / len(feedback)
    st.caption(f"{len(feedback)} ratings · average {avg:.1f} / 5")
    st.dataframe(pd.DataFrame(feedback), hide_index=True)

for team in teams:
    ui.render(ui.team_card_html(team))
    chats = db.list_team_messages(team["id"], limit=3)
    if chats:
        st.caption("Latest chat: " + " | ".join(f"{m['name']}: {m['body'][:60]}" for m in chats[-3:]))
