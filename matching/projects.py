"""Hackathon logic: give each team the problem statement it fits best, then name its project.

Steps (after the teams have been formed by matcher.py):
1. problem_fit: how well a team's skills cover the skills a problem needs (0-1).
2. assign_problems: pick one problem per team so the total fit is as high as possible,
   while no problem gets more than its fair share of teams (optimal assignment).
3. suggest_for_team: project name, pitch, suggested split of work and a short
   explanation of why this problem suits the team.
"""
import math

import numpy as np
from scipy.optimize import linear_sum_assignment

from matching.naming import make_idea, make_name, make_tasks


def problem_fit(team, problem):
    """Return (fit 0-1, covered skills, skills to pick up).

    For each skill the problem needs, take the best level in the team (0 if nobody has it).
    fit = average of those levels / 5.  A skill counts as covered at level 3 or more."""
    skills = problem.get("skills") or []
    if not skills:
        return 0.5, [], []
    best = {s: max((m["skills"].get(s, 0) for m in team), default=0) for s in skills}
    covered = [s for s in skills if best[s] >= 3]
    gaps = [s for s in skills if best[s] < 3]
    return sum(best.values()) / (5 * len(skills)), covered, gaps


def preference_boost(team, problem, favorites):
    """Extra 0-0.18 if teammates starred this problem."""
    if not favorites or not problem.get("id"):
        return 0.0
    hits = sum(1 for m in team if problem["id"] in favorites.get(m["id"], ()))
    return 0.18 * hits / max(len(team), 1)


def assign_problems(teams, problems, favorites=None):
    """For each team (a list of students) return the index of its problem, or None.

    Each problem gets at most ceil(teams / problems) teams, so teams are spread out
    instead of everyone picking the same popular problem."""
    if not problems or not teams:
        return [None] * len(teams)
    capacity = math.ceil(len(teams) / len(problems))
    # One column per (problem, slot); column c belongs to problem c // capacity.
    cost = np.array([[-(problem_fit(team, p)[0] + preference_boost(team, p, favorites))
                      for p in problems for _ in range(capacity)]
                     for team in teams])
    rows, cols = linear_sum_assignment(cost)
    result = [None] * len(teams)
    for r, c in zip(rows, cols):
        result[r] = int(c // capacity)
    return result


def _fit_note(fit, covered, gaps, skills):
    label = "Strong match" if fit >= 0.7 else "Good match" if fit >= 0.5 else "Stretch challenge"
    text = (f"{label}: the team covers {len(covered)} of {len(skills)} skills this problem needs "
            f"({', '.join(covered) or 'none yet'}).")
    text += f" Skills to pick up: {', '.join(gaps)}." if gaps else " No skill gaps."
    return text


def suggest_for_team(team, problem, taken=frozenset(), variant=0, seed=0):
    """Project name, idea, tasks and fit for one team and its (optional) problem."""
    ids = "-".join(str(m["id"]) for m in sorted(team, key=lambda m: m["id"]))
    key = f"{seed}-{variant}-{ids}"
    name = make_name(team, problem["domain"] if problem else "", key, taken)
    result = {
        "problem_id": problem["id"] if problem else None,
        "project_name": name,
        "project_idea": make_idea(name, team, problem, key),
        "tasks": make_tasks(name, team),
        "problem_fit": None,
        "problem_note": "",
    }
    if problem:
        fit, covered, gaps = problem_fit(team, problem)
        result["problem_fit"] = fit
        result["problem_note"] = _fit_note(fit, covered, gaps, problem.get("skills") or [])
    return result


def plan_projects(teams, problems, seed=0, favorites=None):
    """Assign problems and create names. `teams`: list of student lists.
    Returns a list of dicts (see suggest_for_team) in the same order as `teams`."""
    assignment = assign_problems(teams, problems, favorites=favorites)
    taken, plans = set(), []
    for team, index in zip(teams, assignment):
        plan = suggest_for_team(team, problems[index] if index is not None else None,
                                taken=taken, seed=seed)
        taken.add(plan["project_name"])
        plans.append(plan)
    return plans


def regenerate_names(saved_teams, variant):
    """New names and ideas for already-saved teams (db.get_latest_teams format).
    The problem assignment is kept. Returns [(team_id, name, idea, tasks), ...]."""
    taken, updates = set(), []
    for team in saved_teams:
        plan = suggest_for_team(team["members"], team["problem"], taken=taken, variant=variant)
        taken.add(plan["project_name"])
        updates.append((team["id"], plan["project_name"], plan["project_idea"], plan["tasks"]))
    return updates
