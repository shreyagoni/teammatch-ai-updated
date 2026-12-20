"""Organizer page: configure the rubric, score teams, and view results."""
import pandas as pd
import streamlit as st

import db
import emailing
import ui
from session import require_role

user = require_role("organizer")

ui.hero("Judging", "Set a fair rubric, score each project, and see the weighted leaderboard.",
        eyebrow="Hackathon results")

events = db.list_projects(user["id"])
if not events:
    st.info("Create a hackathon first (page: Hackathons and problems).")
    st.stop()

event = st.selectbox("Hackathon", events,
                     format_func=lambda p: f"{p['name']} (teams of {p['team_size']})")
criteria = db.list_judging_criteria(event["id"])
teams = db.get_latest_teams(event["id"])

if not criteria:
    st.warning("This hackathon has no judging criteria yet. Add a rubric below.")

with st.expander("Configure judging criteria", expanded=not bool(criteria)):
    st.caption("Weights must add up to 100%. Scores use a 1–10 scale and are converted to a score out of 100.")
    rubric = pd.DataFrame([
        {"id": item["id"], "Criterion": item["name"],
         "Description": item["description"], "Weight (%)": item["weight"]}
        for item in criteria
    ])
    if rubric.empty:
        rubric = pd.DataFrame([{"id": None, "Criterion": "", "Description": "", "Weight (%)": 0}])
    edited = st.data_editor(
        rubric,
        num_rows="dynamic",
        hide_index=True,
        use_container_width=True,
        key=f"rubric_editor_{event['id']}",
        column_config={
            "id": None,
            "Criterion": st.column_config.TextColumn("Criterion", required=True),
            "Description": st.column_config.TextColumn("Description"),
            "Weight (%)": st.column_config.NumberColumn("Weight (%)", min_value=1, max_value=100,
                                                         step=1, format="%d%%"),
        },
    )
    weights = pd.to_numeric(edited["Weight (%)"], errors="coerce").fillna(0)
    st.caption(f"Total weight: {weights.sum():.0f}%")
    if st.button("Save judging rubric", type="primary", key=f"save_rubric_{event['id']}"):
        payload = []
        for row, weight in zip(edited.to_dict("records"), weights.tolist()):
            payload.append({"id": row.get("id"), "name": row.get("Criterion", ""),
                            "description": row.get("Description", ""), "weight": weight})
        if any(not str(item["name"] or "").strip() for item in payload):
            st.error("Every judging row needs a criterion name, or remove the empty row.")
        else:
            try:
                db.save_judging_criteria(event["id"], payload)
                st.success("Judging rubric saved.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

if not teams:
    st.info("Run matching first. Teams will appear here when they are formed.")
    st.stop()
if not criteria:
    st.stop()

st.subheader("Score teams")
st.caption("You are scoring as an organizer. Save once per team; scores can be updated later.")
team = st.selectbox("Team to score", teams,
                    format_func=lambda t: f"Team {t['team_no']} · {t['project_name'] or 'Unnamed project'}")
saved_scores = {
    row["criterion_id"]: row for row in db.get_judge_scores(event["id"], judge_id=user["id"])
    if row["team_id"] == team["id"]
}

with st.form(f"judge_team_{team['id']}"):
    st.markdown(f"**Team {team['team_no']}: {team['project_name'] or 'Unnamed project'}**")
    if team.get("problem"):
        st.caption(f"Problem: {team['problem']['title']}")
    st.write(" · ".join(member["name"] for member in team["members"]))
    entered = []
    for criterion in criteria:
        previous = saved_scores.get(criterion["id"])
        st.markdown(f"**{criterion['name']} — {criterion['weight']:.0f}%**")
        st.caption(criterion["description"] or "Give this criterion a score from 1 to 10.")
        score = st.slider("Score", 1, 10, int(previous["score"]) if previous else 5,
                          key=f"judge_score_{team['id']}_{criterion['id']}")
        comment = st.text_area("Comment (optional)", value=previous["comment"] if previous else "",
                               max_chars=500, key=f"judge_comment_{team['id']}_{criterion['id']}")
        entered.append((criterion, score, comment))
    if st.form_submit_button("Save scores", type="primary"):
        for criterion, score, comment in entered:
            db.save_judge_score(team["id"], criterion["id"], user["id"], score, comment)
        member_ids = [member["id"] for member in team["members"]]
        title = f"Judge scores updated for {team['project_name'] or 'your team'}"
        body = "Open My team, then Judge scores, to view the latest evaluation."
        db.add_notifications(member_ids, title, body)
        emailing.send_notification_emails(member_ids, title, body)
        st.success("Scores saved.")
        st.rerun()

st.subheader("Leaderboard")
results = db.judging_results(event["id"])
leaderboard = []
for index, result in enumerate(results, start=1):
    complete = result["completion_percent"] >= 99.99
    leaderboard.append({
        "Rank": index if complete else "—",
        "Team": f"Team {result['team_no']}",
        "Project": result["project_name"] or "Unnamed project",
        "Weighted score": f"{result['weighted_score']:.1f} / 100" if complete else "Incomplete",
        "Rubric completed": f"{result['completion_percent']:.0f}%",
    })
st.dataframe(pd.DataFrame(leaderboard), hide_index=True, use_container_width=True)

for result in results:
    with st.expander(f"Team {result['team_no']} · {result['project_name'] or 'Unnamed project'} — "
                     f"{result['weighted_score']:.1f}/100" if result["weighted_score"] is not None else
                     f"Team {result['team_no']} · {result['project_name'] or 'Unnamed project'} — incomplete"):
        breakdown = []
        for item in result["breakdown"]:
            breakdown.append({
                "Criterion": item["name"], "Weight": f"{item['weight']:.0f}%",
                "Average": f"{item['average']:.1f}/10" if item["average"] is not None else "—",
                "Judges": item["judge_count"],
            })
        st.dataframe(pd.DataFrame(breakdown), hide_index=True, use_container_width=True)
