import sys
from unittest.mock import MagicMock

sys.modules.setdefault("streamlit", MagicMock())  # ui.py only needs streamlit for rendering

import ui  # noqa: E402


def _team(name="<script>alert(1)</script>"):
    member = {"id": 1, "name": name, "role": "ML", "skills": {"Python": 5}}
    return {"team_no": 1, "score": 88.0, "project_name": "<img src=x onerror=alert(1)>",
            "project_idea": "idea <b>", "tasks": [{"name": name, "role": "ML", "task": "<i>do</i>"}],
            "problem": {"title": "<u>Title</u>", "domain": "Food", "description": "", "skills": []},
            "problem_fit": 0.9, "problem_note": "note", "explanation": "why <b>", "members": [member]}


def test_user_text_is_escaped():
    out = ui.team_card_html(_team())
    for raw in ("<script>", "<img", "<u>", "<i>do"):
        assert raw not in out                      # user text never becomes real markup
    for escaped in ("&lt;script&gt;", "&lt;img", "&lt;u&gt;Title", "idea &lt;b&gt;", "why &lt;b&gt;"):
        assert escaped in out


def test_card_is_a_single_line_without_indentation():
    assert "\n" not in ui.team_card_html(_team("Asha Rao"))
    assert "\n" not in ui.problem_card_html({"title": "T", "domain": "", "description": "d", "skills": ["Git"]})


def test_card_without_problem_or_naming():
    team = _team("Asha Rao")
    team.update(problem=None, problem_fit=None, problem_note="", project_name="", project_idea="")
    assert "Team 1" in ui.team_card_html(team)


def test_score_ring_is_clamped():
    assert "--pct:100" in ui.score_ring(250) and "--pct:0" in ui.score_ring(-5)


def test_message_and_notice_escape_user_text():
    msg = ui.message_html("<b>Ada</b>", "<script>x</script>", "now")
    assert "<script>" not in msg and "&lt;script&gt;" in msg and "&lt;b&gt;Ada" in msg
    assert "\n" not in msg
    assert "<i>" not in ui.notice_html("<i>hi</i>")
