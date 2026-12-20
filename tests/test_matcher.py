import random

import pytest
from sklearn.ensemble import GradientBoostingRegressor

from matching.generate_data import generate_students, generate_training_data
from matching.matcher import (FormulaScorer, ModelScorer, form_teams, partition_sizes,
                              random_baseline)

REQUIRED = ["frontend", "backend", "ML", "testing"]


@pytest.mark.parametrize("n,size,expected", [
    (12, 4, [4, 4, 4]),
    (10, 4, [4, 3, 3]),
    (30, 4, [4, 4, 4, 4, 4, 4, 3, 3]),
    (3, 4, [3]),        # fewer students than a team: one team
    (3, 2, [3]),        # never leave a team of 1
    (2, 4, [2]),
])
def test_partition_sizes(n, size, expected):
    sizes = partition_sizes(n, size)
    assert sizes == expected and sum(sizes) == n


def test_partition_rejects_bad_input():
    with pytest.raises(ValueError):
        partition_sizes(1, 4)
    with pytest.raises(ValueError):
        partition_sizes(10, 1)


@pytest.fixture(scope="module")
def model_scorer():
    X, y = generate_training_data(n_teams=1500, seed=5)
    return ModelScorer(GradientBoostingRegressor(n_estimators=80, random_state=0).fit(X, y))


@pytest.mark.parametrize("n", [2, 5, 13, 31])
def test_every_student_in_exactly_one_team(n, model_scorer):
    students = generate_students(n, seed=n)
    teams = form_teams(students, 4, REQUIRED, model_scorer, iterations=20)
    ids = sorted(m["id"] for t in teams for m in t.members)
    assert ids == sorted(s["id"] for s in students)
    sizes = [len(t.members) for t in teams]
    assert max(sizes) - min(sizes) <= 1 and min(sizes) >= 2
    assert all(t.explanation for t in teams)


def test_matching_beats_random_grouping(model_scorer):
    students = generate_students(32, seed=99)
    teams = form_teams(students, 4, REQUIRED, model_scorer, seed=1)
    matched = sum(t.score for t in teams) / len(teams)
    assert matched > random_baseline(students, 4, REQUIRED, model_scorer, seed=1) + 5


def test_formula_scorer_also_works_and_is_deterministic():
    students = generate_students(16, seed=3)
    a = form_teams(students, 4, REQUIRED, FormulaScorer(), iterations=30, seed=2)
    b = form_teams(students, 4, REQUIRED, FormulaScorer(), iterations=30, seed=2)
    assert [[m["id"] for m in t.members] for t in a] == [[m["id"] for m in t.members] for t in b]


def test_single_team_when_too_few_students(model_scorer):
    teams = form_teams(generate_students(3, seed=1), 4, REQUIRED, model_scorer)
    assert len(teams) == 1 and len(teams[0].members) == 3


def test_no_overlap_is_explained(model_scorer):
    students = generate_students(2, seed=1)
    students[0]["availability"] = frozenset({"Mon morning"})
    students[1]["availability"] = frozenset({"Tue evening"})
    team = form_teams(students, 2, ["backend"], model_scorer)[0]
    assert "No time slot is free for everyone" in team.explanation
