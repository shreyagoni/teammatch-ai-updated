from constants import ALL_SLOTS
from matching.features import FEATURE_NAMES, mean_skill, quality_formula, team_features


def student(role, level, slots, skills=None):
    return {"id": 0, "name": f"{role}{level}", "role": role,
            "skills": skills or {"Python": level, "Git": level, "SQL": level},
            "availability": frozenset(slots)}


def test_feature_vector_has_expected_length():
    team = [student("backend", 3, ALL_SLOTS[:5]), student("frontend", 4, ALL_SLOTS[:5])]
    assert len(team_features(team, ["backend", "frontend"], 2)) == len(FEATURE_NAMES)


def test_mean_skill():
    assert mean_skill(student("docs", 1, [], {"Git": 2, "SQL": 4})) == 3.0


def test_role_coverage_and_overlap():
    a = student("backend", 3, ["Mon morning", "Tue morning"])
    b = student("frontend", 3, ["Mon morning", "Wed morning"])
    f = dict(zip(FEATURE_NAMES, team_features([a, b], ["backend", "frontend", "ML", "testing"], 2)))
    assert f["role_coverage"] == 0.5          # 2 of 4 required roles
    assert f["full_overlap_hours"] == 4       # one shared 4-hour block
    assert f["pairwise_overlap_hours"] == 4


def test_size_fit():
    team = [student("backend", 3, ALL_SLOTS)] * 3
    assert dict(zip(FEATURE_NAMES, team_features(team, [], 4)))["size_fit"] == 0.75


def test_formula_is_between_0_and_100():
    team = [student("backend", 5, ALL_SLOTS), student("frontend", 1, [])]
    assert 0 <= quality_formula(team_features(team, ["backend", "frontend"], 2)) <= 100


def test_good_team_beats_bad_team():
    good = [student("frontend", 4, ALL_SLOTS[:10]), student("backend", 2, ALL_SLOTS[:10]),
            student("ML", 3, ALL_SLOTS[:10]), student("testing", 3, ALL_SLOTS[:10])]
    bad = [student("backend", 1, ["Mon morning"]), student("backend", 1, ["Tue evening"]),
           student("backend", 1, ["Wed afternoon"]), student("backend", 1, ["Sun evening"])]
    required = ["frontend", "backend", "ML", "testing"]
    assert quality_formula(team_features(good, required, 4)) > quality_formula(team_features(bad, required, 4)) + 30
