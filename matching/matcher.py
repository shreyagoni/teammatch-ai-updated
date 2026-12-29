"""The matcher: split students into teams, then improve the teams by swapping members.

How it works
1. Decide how many teams are needed and how big each is (sizes differ by at most 1).
2. Start from a random split.
3. Repeat: propose many random swaps (one member from team A <-> one from team B),
   score every changed team with the scorer in ONE batch, and apply the swap that
   improves the overall objective the most. Stop when nothing improves for a while.
4. Write a short plain-English explanation for each team.

The "scorer" is either the trained ML model (ModelScorer) or the hand-written
formula (FormulaScorer). Both take a 2-D array of feature rows and return scores.
"""
import math
import random
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np

from constants import ALL_SLOTS
from matching.features import FEATURE_NAMES, mean_skill, team_features, quality_formula

MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "team_quality_model.joblib"


# ---------------------------------------------------------------- scorers
class FormulaScorer:
    """Scores teams with the hand-written formula (no ML)."""
    name = "formula"

    def score(self, X):
        return np.array([quality_formula(row) for row in X])


class ModelScorer:
    """Scores teams with a trained scikit-learn model."""
    name = "model"

    def __init__(self, model):
        self.model = model

    def score(self, X):
        return np.clip(self.model.predict(np.asarray(X)), 0, 100)


def load_model_scorer(path=MODEL_PATH):
    if not Path(path).exists():
        raise FileNotFoundError(
            "No trained model found. Run  python -m matching.train  once, then try again.")
    # A joblib model can become unreadable when Streamlit Cloud upgrades its
    # Python/scikit-learn runtime.  The formula scorer is the same deterministic
    # quality function used to generate the synthetic training labels, so it is
    # a safe offline fallback for deployments in that situation.
    try:
        return ModelScorer(joblib.load(path)["model"])
    except Exception:
        return FormulaScorer()


# ------------------------------------------------------------- partitions
def partition_sizes(n_students, team_size):
    """Team sizes that add up to n_students, differ by at most 1, and are never below 2."""
    if team_size < 2:
        raise ValueError("Team size must be at least 2.")
    if n_students < 2:
        raise ValueError("Need at least 2 students to form a team.")
    n_teams = max(1, min(math.ceil(n_students / team_size), n_students // 2))
    base, extra = divmod(n_students, n_teams)
    return [base + 1] * extra + [base] * (n_teams - extra)


def random_partition(n_students, sizes, rng):
    """Shuffle student indices and cut them into groups of the given sizes."""
    order = list(range(n_students))
    rng.shuffle(order)
    groups, start = [], 0
    for size in sizes:
        groups.append(order[start:start + size])
        start += size
    return groups


def team_matrix(students, groups, required_roles, target_size):
    """Feature rows (one per group of student indices)."""
    return np.array([team_features([students[i] for i in g], required_roles, target_size)
                     for g in groups])


def objective(scores):
    """What the search maximises: average team score, plus a bonus for lifting the weakest team."""
    return float(np.mean(scores) + 0.25 * np.min(scores))


def constraint_bonus(students, groups, constraints):
    """Reward preferred pairs on the same team; penalise people who asked not to be together."""
    if not constraints:
        return 0.0
    team_of = {}
    for gi, group in enumerate(groups):
        for idx in group:
            team_of[students[idx]["id"]] = gi
    bonus = 0.0
    for a, b in constraints.get("prefer") or ():
        if a in team_of and b in team_of:
            bonus += 8.0 if team_of[a] == team_of[b] else -1.5
    for a, b in constraints.get("avoid") or ():
        if a in team_of and b in team_of and team_of[a] == team_of[b]:
            bonus -= 16.0
    return bonus


def total_objective(scores, students, groups, constraints):
    return objective(scores) + constraint_bonus(students, groups, constraints)


# ----------------------------------------------------------- optimisation
def optimize(students, groups, required_roles, target_size, scorer,
             iterations=150, candidates=60, patience=20, rng=None, constraints=None):
    """Improve a partition by random swaps. Returns (groups, scores)."""
    rng = rng or random.Random(0)
    groups = [list(g) for g in groups]
    scores = scorer.score(team_matrix(students, groups, required_roles, target_size))
    if len(groups) < 2:
        return groups, scores

    stale = 0
    for _ in range(iterations):
        proposals, rows = [], []
        for _ in range(candidates):
            i, j = rng.sample(range(len(groups)), 2)
            a, b = rng.randrange(len(groups[i])), rng.randrange(len(groups[j]))
            gi, gj = groups[i][:], groups[j][:]
            gi[a], gj[b] = groups[j][b], groups[i][a]
            proposals.append((i, j, a, b))
            rows.append(team_features([students[x] for x in gi], required_roles, target_size))
            rows.append(team_features([students[x] for x in gj], required_roles, target_size))
        new_scores = scorer.score(np.array(rows))  # one model call for all proposals

        current = total_objective(scores, students, groups, constraints)
        best_gain, best_k = 1e-9, None
        for k, (i, j, a, b) in enumerate(proposals):
            trial = scores.copy()
            trial[i], trial[j] = new_scores[2 * k], new_scores[2 * k + 1]
            trial_groups = [list(g) for g in groups]
            trial_groups[i][a], trial_groups[j][b] = groups[j][b], groups[i][a]
            gain = total_objective(trial, students, trial_groups, constraints) - current
            if gain > best_gain:
                best_gain, best_k = gain, k

        if best_k is None:
            stale += 1
            if stale >= patience:
                break
            continue
        stale = 0
        i, j, a, b = proposals[best_k]
        groups[i][a], groups[j][b] = groups[j][b], groups[i][a]
        scores[i], scores[j] = new_scores[2 * best_k], new_scores[2 * best_k + 1]
    return groups, scores


# ------------------------------------------------------------ explanations
def explain_team(members, required_roles, f):
    """A short, plain-English reason for this team. `f` is the team's feature dict."""
    parts = []

    required = list(dict.fromkeys(required_roles))
    if required:
        present = {m["role"] for m in members}
        covered = [r for r in required if r in present]
        missing = [r for r in required if r not in present]
        text = f"Covers {len(covered)} of {len(required)} required roles ({', '.join(covered) or 'none'})"
        text += f"; nobody prefers {', '.join(missing)}." if missing else "."
        parts.append(text)

    ranked = sorted(members, key=mean_skill)
    low, high = ranked[0], ranked[-1]
    avg = f["avg_skill"]
    if mean_skill(high) - mean_skill(low) >= 0.8:
        parts.append(f"Skill mix: {high['name']} ({mean_skill(high):.1f}/5) can support "
                     f"{low['name']} ({mean_skill(low):.1f}/5); team average is {avg:.1f}/5.")
    elif avg < 2.5:
        parts.append(f"Team average skill is {avg:.1f}/5 with little spread, so expect a learning-heavy project.")
    else:
        parts.append(f"Members have similar skill levels (team average {avg:.1f}/5).")

    common = set.intersection(*[set(m["availability"]) for m in members])
    if common:
        shown = [s for s in ALL_SLOTS if s in common][:3]
        parts.append(f"Everyone is free together for {f['full_overlap_hours']:.0f} h/week (e.g. {', '.join(shown)}).")
    else:
        parts.append("No time slot is free for everyone; pairs overlap "
                     f"{f['pairwise_overlap_hours']:.0f} h/week on average, so plan some asynchronous work.")

    strong = {}
    for m in members:
        for skill, lvl in m["skills"].items():
            if lvl >= 3:
                strong[skill] = max(strong.get(skill, 0), lvl)
    top = sorted(strong, key=lambda s: (-strong[s], s))[:4]
    if top:
        parts.append(f"Together they cover {len(strong)} skills at level 3+, including {', '.join(top)}.")
    return " ".join(parts)


# -------------------------------------------------------------- public API
@dataclass
class TeamResult:
    members: list       # student dicts
    score: float        # score from the scorer (0-100)
    features: dict      # FEATURE_NAMES -> value
    explanation: str


def form_teams(students, team_size, required_roles, scorer, iterations=150, seed=0,
               constraints=None):
    """Build teams for `students`. Returns a list of TeamResult, best score first."""
    sizes = partition_sizes(len(students), team_size)
    rng = random.Random(seed)
    groups = random_partition(len(students), sizes, rng)
    groups, scores = optimize(students, groups, required_roles, team_size, scorer,
                              iterations=iterations, rng=rng, constraints=constraints)

    results = []
    matrix = team_matrix(students, groups, required_roles, team_size)
    for g, row, score in zip(groups, matrix, scores):
        members = [students[i] for i in g]
        feats = dict(zip(FEATURE_NAMES, [float(v) for v in row]))
        results.append(TeamResult(members, float(score), feats,
                                  explain_team(members, required_roles, feats)))
    results.sort(key=lambda r: -r.score)
    return results


def random_baseline(students, team_size, required_roles, scorer, n=20, seed=0):
    """Average team score you would get from purely random grouping (mean of n random splits)."""
    rng = random.Random(seed)
    sizes = partition_sizes(len(students), team_size)
    means = []
    for _ in range(n):
        groups = random_partition(len(students), sizes, rng)
        means.append(float(np.mean(scorer.score(team_matrix(students, groups, required_roles, team_size)))))
    return float(np.mean(means))
