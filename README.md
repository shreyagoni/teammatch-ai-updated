# TeamMatch AI

A hackathon team builder. Participants enter their skills and free time individually.
The AI forms balanced teams, gives each team the problem statement that fits it best,
invents a project name and suggests who does what.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate             # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m matching.train           # trains the model (about 10 seconds), writes models/
python seed_demo.py                # 1 organizer + 30 fake participants + a demo hackathon with 4 problems
streamlit run app.py
```

Demo logins (created by `seed_demo.py`):

| Role | Username | Password |
|------|----------|----------|
| Organizer | `organizer` | `organizer123` |
| Participant | name-based usernames (for example `siddharth_bose`) | `student123` |

Organizer accounts need the organizer code when registering (default `shreya26`; change it with
the `TEAMMATCH_ORGANIZER_CODE` environment variable). Run the tests with `pytest`.

## What each role can do

- **Participant:** see a dashboard with profile readiness and team progress; save a profile (3-6 skills rated 1-5, preferred role, weekly availability, optional bio /
  GitHub / year, and notification email), list people you prefer or would rather not join, star problem statements you care about,
  see your team (project name, problem, AI match score, judge scores, tasks, why they were grouped), pick shared meeting slots, tick off
  tasks, use team chat, submit the project link and presentation through the organizer's Google Form, and rate the team.
  Change your password from the sidebar. In-app updates appear there when teams are ready or someone writes in chat.
- **Organizer:** create hackathons (team size, roles every team should cover), add problem statements
  (title, description, theme, skills needed), import a participant roster from CSV, run matching (honours
  prefer/avoid pairs and starred problems), lock the result so it cannot be overwritten, post announcements,
  review fairness stats and written feedback, configure the Google Form used for project submissions, configure
  judging criteria and weights, score teams from 1-10, view the weighted leaderboard, remove participants,
  update the organizer profile, click **Suggest new names**, and download the teams as CSV.

### Optional email notifications

Users can add an email address when registering or from **My profile**. In-app notifications always work;
email delivery is enabled only when the deployment configures SMTP:

```text
TEAMMATCH_SMTP_HOST=smtp.example.com
TEAMMATCH_SMTP_PORT=587
TEAMMATCH_SMTP_USERNAME=...
TEAMMATCH_SMTP_PASSWORD=...
TEAMMATCH_SMTP_FROM=teammatch@example.com
TEAMMATCH_SMTP_USE_TLS=1
```

Emails contain a generic update notice and never include chat or announcement text. The app sends notices for
new teams, organizer updates, and new team chat messages.

## How it works

```
profiles -> team features (8 numbers) -> ML model scores teams -> matcher swaps members to raise scores
         -> problem assignment (best fit, spread out) -> project name + pitch + task split
```

1. **Features** (`matching/features.py`): average skill, skill spread, strongest member, number of
   skills covered, role coverage, hours when everyone is free, average pairwise overlap, fit to team size.
   A weighted **quality formula** turns them into a 0-100 score.
2. **Synthetic training data** (`matching/generate_data.py`): fake participants and thousands of random
   teams, labelled with the formula plus noise.
3. **Model** (`matching/train.py`): Random Forest and Gradient Boosting, tested on held-out teams
   (R2, MAE); the better one is saved. Charts and `metrics.json` go in `models/`.
4. **Matcher** (`matching/matcher.py`): team sizes differ by at most 1 (never a team of 1). Starting from
   a random split it repeatedly tries 60 random member swaps, scores them all with the model in one call,
   and applies the best one. The objective is the average score plus a bonus for the weakest team.
5. **Problem assignment** (`matching/projects.py`): a team's fit to a problem is the average of its best
   level in each skill the problem needs (0-1). Teams are assigned with the Hungarian algorithm
   (`scipy.optimize.linear_sum_assignment`) so total fit is as high as possible, and no problem gets more
   than `ceil(teams / problems)` teams.
6. **Project names, pitch and tasks** (`matching/naming.py`): rule-based, no AI service needed. The name
   joins a prefix from the team's strongest skills with a word from the problem's theme (for example
   `InsightPantry`); names are unique within a run. The pitch and the per-person task depend on the team's
   roles. The same team always gets the same name until you click **Suggest new names**.
7. **Explanations**: template text built from each team's real numbers.

## Project layout

```
app.py                  login / register and role-based navigation
ui.py                   stylesheet and HTML card builders (all user text is escaped)
.streamlit/config.toml  dark theme
pages/                  student_dashboard, student_profile, student_problems, student_team,
                        organizer_projects, organizer_matching, organizer_judging
db.py                   SQLite tables and queries (older databases are upgraded automatically)
auth.py                 registration and login (scrypt password hashing, standard library only)
seed_demo.py            demo accounts, hackathon and problems
matching/               features, generate_data, train, matcher, projects, naming
tests/                  pytest tests
```

## Honest limitations (use these in your report)

- **The training labels are simulated.** There is no real history of which teams worked well, so the model
  learns the hand-written quality formula (plus noise). Its R2 shows it approximates the formula, not that the
  formula reflects real teamwork.
- **The comparison with random grouping uses the same formula as ground truth**, so it shows the pipeline
  works, not that real people would be happier.
- **Project names, pitches and tasks are templates**, not generated by a language model. They are consistent
  and offline, but repetitive across a very large event. An LLM could write richer pitches (future work).
- **Problem fit only looks at skill names.** It doesn't understand a problem's description text.
- Participants are matched across one pool: a person who joins several hackathons has one profile.
- Availability is coarse (21 four-hour blocks a week, no time zones). Preferred role is a single choice.
- **Team chat and announcements** live in SQLite; optional email only alerts users that an update is waiting.
  There is still no password reset by email,
  OAuth, or a real GitHub API — only a GitHub field on the profile.
- Feedback ratings are stored with each team's features (`db.get_feedback_rows()`), so a future version can
  retrain on real outcomes.
