"""Participant page: team, meetings, tasks, chat, and feedback."""
import streamlit as st

import db
import emailing
import ui
from matching.features import icebreakers, shared_slots
from session import require_role

user = require_role("student")

ui.hero("My team", "Your teammates, shared meeting times, a task checklist and a team chat.",
        eyebrow="Participant")
teams = db.get_teams_for_student(user["id"])
if not teams:
    st.info("No team has been formed for you yet. Make sure your profile is saved, "
            "then check back after the organizer runs the matching.")
    st.stop()

for team in teams:
    st.subheader(team["event_name"])
    if team.get("submission_form_url"):
        st.info("When your project is ready, submit both the project link and presentation through the organizer's form.")
        st.link_button("Submit project link + presentation", team["submission_form_url"])
    else:
        st.caption("The organizer has not added a project submission form yet.")
    ui.render(ui.team_card_html(team, highlight_user_id=user["id"]))
    tab_meet, tab_tasks, tab_chat, tab_judging, tab_rate = st.tabs(
        ["Meet & icebreakers", "Tasks", "Team chat", "Judge scores", "Feedback"])

    with tab_meet:
        slots = shared_slots(team["members"])
        st.markdown("**Everyone is free together**")
        ui.render(ui.slots_html(slots[:12]))
        st.markdown("**First-meeting prompts**")
        for q in icebreakers(team["members"]):
            st.write(f"- {q}")
        githubs = [m.get("github") for m in team["members"] if m.get("github")]
        if githubs:
            st.caption("GitHub: " + " · ".join(githubs))

    with tab_tasks:
        done = db.task_done_map(team["id"])
        if not team["tasks"]:
            st.caption("No suggested tasks yet.")
        for item in team["tasks"]:
            name = item["name"]
            checked = st.checkbox(
                f"{name}: {item['task']}",
                value=done.get(name, False),
                key=f"task_{team['id']}_{name}")
            if checked != done.get(name, False):
                db.set_task_done(team["id"], name, checked)
                st.rerun()
        finished = sum(1 for item in team["tasks"] if done.get(item["name"]))
        if team["tasks"]:
            st.caption(f"{finished} of {len(team['tasks'])} tasks marked done.")

    with tab_chat:
        for msg in db.list_team_messages(team["id"]):
            ui.render(ui.message_html(msg["name"], msg["body"], msg["created_at"],
                                      mine=msg["user_id"] == user["id"]))
        with st.form(f"chat_{team['id']}", clear_on_submit=True):
            body = st.text_input("Message the team", max_chars=800)
            if st.form_submit_button("Send"):
                try:
                    db.add_message(user["id"], body, team_id=team["id"])
                    others = [m["id"] for m in team["members"] if m["id"] != user["id"]]
                    db.add_notifications(others, f"New chat in {team['project_name'] or 'your team'}",
                                         body[:120])
                    emailing.send_notification_emails(
                        others, f"New chat in {team['project_name'] or 'your team'}",
                        "A teammate posted a new message. Open TeamMatch AI to read it.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

    with tab_judging:
        judging = db.get_judging_result_for_team(team["id"])
        if not judging or not judging["judge_scores"]:
            st.info("Judges have not submitted scores for this team yet.")
        else:
            if judging["weighted_score"] is not None:
                st.metric("Weighted judge score", f"{judging['weighted_score']:.1f} / 100")
            st.caption(f"Rubric completed: {judging['completion_percent']:.0f}%")
            scores_by_criterion = {}
            for score in judging["judge_scores"]:
                scores_by_criterion.setdefault(score["criterion_id"], []).append(score)
            for criterion in judging["breakdown"]:
                st.markdown(f"**{criterion['name']}** · {criterion['weight']:.0f}%")
                scores = scores_by_criterion.get(criterion["id"], [])
                if not scores:
                    st.caption("No score submitted yet.")
                    continue
                st.write(" · ".join(
                    f"{score['judge_name']}: {score['score']}/10" for score in scores))
                st.caption(f"Average: {criterion['average']:.1f}/10")

    with tab_rate:
        previous = team["feedback"]
        with st.form(f"feedback_{team['id']}"):
            st.write("How is this team working out?" if not previous else "Your feedback (you can update it):")
            rating = st.slider("Rating (1 = poor, 5 = great)", 1, 5,
                               previous["rating"] if previous else 4)
            comment = st.text_area("Comments (optional)", value=previous["comment"] if previous else "")
            if st.form_submit_button("Submit feedback"):
                db.save_feedback(team["id"], user["id"], rating, comment.strip())
                st.success("Thanks! Your feedback was saved.")
