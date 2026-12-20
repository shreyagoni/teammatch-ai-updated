# TeamMatch AI - plan

One-week solo class project: forms balanced coding teams for university students.

## Stack
Python, Streamlit (UI), SQLite (storage), scikit-learn (model), pandas/NumPy, matplotlib, pytest.
Login uses Python's built-in `hashlib.scrypt` (no extra auth library).

## Schedule
| Day | Goal |
|-----|------|
| 1 | Setup, database, login with student/organizer roles |
| 2 | Student profile form, role-based pages |
| 3 | Quality formula, synthetic data generator, features |
| 4 | Train and evaluate the model |
| 5 | Matcher that uses the model (random-swap search) |
| 6 | Results page, explanations, feedback, edge cases, comparison charts |
| 7 | README, report notes, demo polish |

## Out of scope (future work)
Password reset by email, email verification, OAuth, a live GitHub API,
retraining on real feedback (the ratings are already stored for it).

Added after the original week: teammate prefer/avoid constraints, starred problems,
team chat, task checklist, shared meeting slots, CSV roster import, lock matching,
announcements, in-app notifications, and password change.
