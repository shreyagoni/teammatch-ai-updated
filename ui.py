"""Look and feel: one stylesheet plus small HTML builders.

All text that comes from users (names, problem titles...) goes through `esc()` before it
is put into HTML, so nobody can inject markup into the page.
Every builder returns a single line of HTML (no blank lines or indentation), because
Streamlit's markdown would otherwise treat indented lines as a code block.
"""
import html

import streamlit as st

CSS = """
<style>
:root {
  --bg: #0d0e1f; --panel: #16183a; --panel-2: #1d2048; --line: rgba(255,255,255,.09);
  --text: #eceefe; --muted: #a3a8d0; --accent: #8b6cff; --accent-2: #19c3d9; --pink: #ff6fae;
  --good: #3ddc97; --warn: #ffc857;
}
.stApp { background: radial-gradient(1100px 520px at 12% -8%, rgba(139,108,255,.22), transparent 60%),
                     radial-gradient(900px 480px at 100% 0%, rgba(25,195,217,.14), transparent 55%), var(--bg); }
.block-container { padding-top: 2rem; max-width: 1150px; }
[data-testid="stSidebar"] { background: linear-gradient(180deg, #14163a 0%, #0f1029 100%); border-right: 1px solid var(--line); }
h1, h2, h3 { letter-spacing: -.02em; }

/* hero */
.tm-hero { position: relative; overflow: hidden; border-radius: 22px; padding: 34px 38px; margin-bottom: 26px;
  background: linear-gradient(120deg, rgba(139,108,255,.38), rgba(25,195,217,.22) 60%, rgba(255,111,174,.2));
  border: 1px solid var(--line); box-shadow: 0 18px 50px rgba(0,0,0,.35); }
.tm-hero:after { content: ""; position: absolute; right: -60px; top: -60px; width: 240px; height: 240px; border-radius: 50%;
  background: radial-gradient(circle, rgba(255,255,255,.18), transparent 65%); }
.tm-eyebrow { text-transform: uppercase; letter-spacing: .16em; font-size: .72rem; color: var(--muted); font-weight: 600; }
.tm-hero h1 { margin: 6px 0 6px; font-size: 2.3rem; line-height: 1.1; padding: 0; }
.tm-hero p { margin: 0; color: #d6d9f5; font-size: 1.05rem; max-width: 640px; }

/* chips */
.tm-chip { display: inline-block; padding: 3px 11px; margin: 2px 6px 2px 0; border-radius: 999px; font-size: .78rem;
  font-weight: 600; background: rgba(255,255,255,.08); color: var(--text); border: 1px solid var(--line); }
.tm-chip.domain { background: rgba(25,195,217,.16); color: #7fe6f3; border-color: rgba(25,195,217,.35); }
.tm-chip.skill { background: rgba(139,108,255,.16); color: #c4b6ff; border-color: rgba(139,108,255,.35); }
.tm-chip.good { background: rgba(61,220,151,.15); color: var(--good); border-color: rgba(61,220,151,.35); }
.tm-chip.ok { background: rgba(255,200,87,.14); color: var(--warn); border-color: rgba(255,200,87,.35); }
.tm-chip.stretch { background: rgba(255,111,174,.15); color: var(--pink); border-color: rgba(255,111,174,.35); }
.tm-chip.role-frontend { background: rgba(255,111,174,.16); color: #ff9cc7; border-color: rgba(255,111,174,.35); }
.tm-chip.role-backend { background: rgba(25,195,217,.16); color: #7fe6f3; border-color: rgba(25,195,217,.35); }
.tm-chip.role-ML { background: rgba(139,108,255,.18); color: #c4b6ff; border-color: rgba(139,108,255,.4); }
.tm-chip.role-testing { background: rgba(61,220,151,.15); color: var(--good); border-color: rgba(61,220,151,.35); }
.tm-chip.role-docs { background: rgba(255,200,87,.14); color: var(--warn); border-color: rgba(255,200,87,.35); }

/* stat tiles */
.tm-stats { display: flex; gap: 14px; flex-wrap: wrap; margin: 6px 0 22px; }
.tm-stat { flex: 1 1 150px; padding: 16px 18px; border-radius: 16px; background: var(--panel); border: 1px solid var(--line); }
.tm-stat b { display: block; font-size: 1.9rem; line-height: 1.1;
  background: linear-gradient(90deg, #fff, #c4b6ff); -webkit-background-clip: text; background-clip: text; color: transparent; }
.tm-stat span { color: var(--muted); font-size: .82rem; }

/* cards */
.tm-card { position: relative; border-radius: 20px; padding: 22px 24px; margin: 0 0 18px; background: linear-gradient(180deg, var(--panel-2), var(--panel));
  border: 1px solid var(--line); box-shadow: 0 10px 30px rgba(0,0,0,.28); transition: transform .15s ease, border-color .15s ease; }
.tm-card:hover { transform: translateY(-2px); border-color: rgba(139,108,255,.55); }
.tm-card:before { content: ""; position: absolute; left: 0; top: 18px; bottom: 18px; width: 4px; border-radius: 4px;
  background: linear-gradient(180deg, var(--accent), var(--accent-2)); }
.tm-top { display: flex; gap: 18px; align-items: flex-start; justify-content: space-between; }
.tm-team-no { color: var(--muted); font-size: .78rem; text-transform: uppercase; letter-spacing: .12em; font-weight: 600; }
.tm-title { font-size: 1.65rem; font-weight: 800; margin: 2px 0 8px; letter-spacing: -.02em;
  background: linear-gradient(90deg, #fff, #b9a8ff 60%, #7fe6f3); -webkit-background-clip: text; background-clip: text; color: transparent; }
.tm-problem { color: var(--text); font-weight: 600; margin-bottom: 4px; }
.tm-idea { color: #d6d9f5; margin: 10px 0 4px; }
.tm-note { color: var(--muted); font-size: .88rem; margin: 6px 0; }
.tm-section { margin-top: 16px; font-size: .72rem; text-transform: uppercase; letter-spacing: .14em; color: var(--muted); font-weight: 700; }
.tm-members { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 10px; margin-top: 8px; }
.tm-member { padding: 11px 13px; border-radius: 14px; background: rgba(255,255,255,.04); border: 1px solid var(--line); }
.tm-member > b { display: block; margin-bottom: 4px; }
.tm-member small { display: block; color: var(--muted); margin-top: 5px; line-height: 1.35; }
.tm-avatar { display: inline-block; width: 26px; height: 26px; line-height: 26px; text-align: center; border-radius: 50%; margin-right: 8px;
  font-size: .72rem; font-weight: 800; color: #fff; background: linear-gradient(135deg, var(--accent), var(--pink)); }
.tm-why { margin-top: 14px; padding: 12px 14px; border-radius: 12px; background: rgba(139,108,255,.1); border: 1px dashed rgba(139,108,255,.4);
  color: #d6d9f5; font-size: .9rem; }

/* score ring */
.tm-ring { --pct: 70; flex: 0 0 auto; width: 78px; height: 78px; border-radius: 50%; display: grid; place-items: center; position: relative;
  background: conic-gradient(var(--accent-2) calc(var(--pct) * 1%), rgba(255,255,255,.09) 0); }
.tm-ring:before { content: ""; position: absolute; inset: 7px; border-radius: 50%; background: var(--panel-2); }
.tm-ring b { position: relative; font-size: 1.25rem; }
.tm-ring-label { text-align: center; color: var(--muted); font-size: .7rem; margin-top: 4px; text-transform: uppercase; letter-spacing: .1em; }

/* problem card */
.tm-problem-card { border-radius: 18px; padding: 18px 20px; margin-bottom: 14px; background: var(--panel); border: 1px solid var(--line); }
.tm-problem-card h4 { margin: 0 0 6px; font-size: 1.1rem; }
.tm-problem-card p { margin: 4px 0 8px; color: #d6d9f5; }

/* streamlit widgets */
div.stButton > button, div[data-testid="stFormSubmitButton"] > button { border-radius: 12px; font-weight: 700; padding: .55rem 1.2rem; border: 1px solid var(--line); }
div.stButton > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primary"],
div[data-testid="stFormSubmitButton"] > button { background: linear-gradient(90deg, #8b6cff, #5b8cff); border: none; color: #fff; }
div.stButton > button:hover, div[data-testid="stFormSubmitButton"] > button:hover { filter: brightness(1.12); }
[data-testid="stForm"] { border-radius: 18px; border: 1px solid var(--line); background: rgba(255,255,255,.03); padding: 18px 20px; }
.stTabs [data-baseweb="tab-list"] { gap: 6px; }
.stTabs [data-baseweb="tab"] { border-radius: 10px 10px 0 0; padding: 8px 18px; }
[data-testid="stExpander"] { border-radius: 14px; border: 1px solid var(--line); }
.tm-msg { padding: 10px 12px; border-radius: 12px; margin: 0 0 8px; background: rgba(255,255,255,.04); border: 1px solid var(--line); }
.tm-msg b { color: #c4b6ff; }
.tm-msg small { color: var(--muted); float: right; font-weight: 500; }
.tm-slot { display: inline-block; padding: 6px 10px; margin: 0 8px 8px 0; border-radius: 10px;
  background: rgba(61,220,151,.12); border: 1px solid rgba(61,220,151,.3); color: var(--good); font-weight: 600; font-size: .85rem; }
.tm-note-bar { padding: 12px 14px; border-radius: 12px; margin: 0 0 14px; background: rgba(25,195,217,.1);
  border: 1px solid rgba(25,195,217,.3); color: #d6d9f5; }

</style>
"""


def esc(value):
    """Make text safe to put inside HTML."""
    return html.escape(str(value), quote=True)


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def render(markup):
    st.markdown(markup, unsafe_allow_html=True)


def chip(text, kind=""):
    return f'<span class="tm-chip {esc(kind)}">{esc(text)}</span>'


def hero(title, subtitle, eyebrow=""):
    top = f'<div class="tm-eyebrow">{esc(eyebrow)}</div>' if eyebrow else ""
    render(f'<div class="tm-hero">{top}<h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div>')


def stat_tiles(items):
    """items: list of (value, label)."""
    tiles = "".join(f'<div class="tm-stat"><b>{esc(v)}</b><span>{esc(label)}</span></div>' for v, label in items)
    render(f'<div class="tm-stats">{tiles}</div>')


def score_ring(score, label="AI match score"):
    pct = max(0, min(100, round(score)))
    return (f'<div><div class="tm-ring" style="--pct:{pct}"><b>{pct}</b></div>'
            f'<div class="tm-ring-label">{esc(label)}</div></div>')


def _initials(name):
    parts = [p for p in str(name).split() if p]
    return esc("".join(p[0] for p in parts[:2]).upper() or "?")


def _fit_chip(fit):
    if fit is None:
        return ""
    if fit >= 0.7:
        return chip(f"Problem fit {fit:.0%}", "good")
    if fit >= 0.5:
        return chip(f"Problem fit {fit:.0%}", "ok")
    return chip(f"Problem fit {fit:.0%}", "stretch")


def notice_html(text):
    return f'<div class="tm-note-bar">{esc(text)}</div>'


def slots_html(slots):
    if not slots:
        return '<div class="tm-note">No shared block this week — plan async check-ins.</div>'
    return "".join(f'<span class="tm-slot">{esc(s)}</span>' for s in slots)


def message_html(name, body, when, mine=False):
    you = " (you)" if mine else ""
    return (f'<div class="tm-msg"><small>{esc(when)}</small><b>{esc(name)}{you}</b>'
            f'<div>{esc(body)}</div></div>')


def problem_card_html(problem, starred=False):
    skills = "".join(chip(s, "skill") for s in problem["skills"])
    domain = chip(problem["domain"], "domain") if problem["domain"] else ""
    desc = f'<p>{esc(problem["description"])}</p>' if problem["description"] else ""
    star = chip("starred", "good") if starred else ""
    return (f'<div class="tm-problem-card"><h4>{esc(problem["title"])}</h4>{domain}{star}{desc}'
            f'<div class="tm-section">Skills needed</div>{skills or chip("any", "skill")}</div>')


def team_card_html(team, highlight_user_id=None):
    """A team card. `team` is a dict from db.get_latest_teams / get_teams_for_student."""
    tasks = {t["name"]: t["task"] for t in team["tasks"]}
    members = []
    for m in team["members"]:
        top = sorted(m["skills"], key=lambda s: -m["skills"][s])[:3]
        skills = " · ".join(f"{s} {m['skills'][s]}/5" for s in top)
        you = chip("you", "good") if m["id"] == highlight_user_id else ""
        task = f"<small><b>Task:</b> {esc(tasks[m['name']])}</small>" if m["name"] in tasks else ""
        members.append(
            f'<div class="tm-member"><b><span class="tm-avatar">{_initials(m["name"])}</span>{esc(m["name"])} {you}</b>'
            f'{chip(m["role"], "role-" + m["role"])}<small>{esc(skills)}</small>{task}</div>')
    problem = team["problem"]
    problem_html = ""
    if problem:
        problem_html = (f'<div class="tm-problem">Problem: {esc(problem["title"])}</div>'
                        f'{chip(problem["domain"], "domain") if problem["domain"] else ""}{_fit_chip(team["problem_fit"])}')
        if team["problem_note"]:
            problem_html += f'<div class="tm-note">{esc(team["problem_note"])}</div>'
    name = team["project_name"] or f"Team {team['team_no']}"
    idea = f'<div class="tm-idea">{esc(team["project_idea"])}</div>' if team["project_idea"] else ""
    return (
        f'<div class="tm-card"><div class="tm-top"><div>'
        f'<div class="tm-team-no">Team {team["team_no"]}</div><div class="tm-title">{esc(name)}</div>{problem_html}</div>'
        f'{score_ring(team["score"])}</div>{idea}'
        f'<div class="tm-section">Team members</div><div class="tm-members">{"".join(members)}</div>'
        f'<div class="tm-why"><b>Why this team:</b> {esc(team["explanation"])}</div></div>')
