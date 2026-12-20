"""Train and evaluate the team-quality model.

    python -m matching.train

Steps
1. Generate synthetic labelled teams (labels = formula + noise; they are SIMULATED).
2. Train two models (Random Forest, Gradient Boosting); test both on held-out teams.
3. Save the better one to models/team_quality_model.joblib.
4. Check the matcher: teams formed with the model vs. the formula vs. random grouping,
   on fresh fake students the model never saw.
5. Save metrics.json and two charts in models/.
"""
import json
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")  # draw to files, no window needed
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

from matching.features import FEATURE_NAMES, quality_formula
from matching.generate_data import generate_students, generate_training_data
from matching.matcher import FormulaScorer, ModelScorer, form_teams, random_baseline

OUT_DIR = Path(__file__).resolve().parent.parent / "models"

# Chart colours (from the validated reference palette, light surface)
SURFACE, INK, INK_2, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
BLUE = "#2a78d6"


def _style(ax):
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=INK_2)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def evaluate_matching(model, n_pools=8, pool_size=32, team_size=4, seed=1000):
    """Average TRUE quality (noise-free formula) of teams formed by each strategy."""
    required = ["frontend", "backend", "ML", "testing"]
    truth = FormulaScorer()
    results = {"random": [], "ml_model": [], "formula_only": []}
    for p in range(n_pools):
        students = generate_students(pool_size, seed=seed + p)  # fresh students
        results["random"].append(random_baseline(students, team_size, required, truth, n=30, seed=p))
        for key, scorer in (("ml_model", ModelScorer(model)), ("formula_only", truth)):
            teams = form_teams(students, team_size, required, scorer, seed=p)
            results[key].append(float(np.mean([quality_formula(list(t.features.values())) for t in teams])))
    return {k: round(float(np.mean(v)), 2) for k, v in results.items()}


def plot_pred_vs_actual(y_true, y_pred, model_name, r2, mae, path):
    fig, ax = plt.subplots(figsize=(6, 5), facecolor=SURFACE)
    _style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.scatter(y_true, y_pred, s=10, color=BLUE, alpha=0.35, edgecolors="none")
    lims = [min(y_true.min(), y_pred.min()) - 2, max(y_true.max(), y_pred.max()) + 2]
    ax.plot(lims, lims, color=MUTED, linewidth=1.5, linestyle="--")
    ax.set_xlim(lims)
    ax.set_ylim(lims)
    ax.set_xlabel("Actual quality (simulated label)", color=INK_2)
    ax.set_ylabel("Predicted quality", color=INK_2)
    ax.set_title(f"{model_name}: predicted vs actual on held-out teams", color=INK, loc="left", fontsize=11)
    ax.text(0.03, 0.95, f"R² = {r2:.3f}   MAE = {mae:.2f} points", transform=ax.transAxes,
            color=INK_2, va="top", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def plot_matching(comparison, path):
    labels = ["Random grouping", "Formula only", "ML model"]
    values = [comparison["random"], comparison["formula_only"], comparison["ml_model"]]
    fig, ax = plt.subplots(figsize=(6, 4.5), facecolor=SURFACE)
    _style(ax)
    colors = [MUTED, BLUE, BLUE]
    bars = ax.bar(labels, values, color=colors, width=0.55)
    for bar, v in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 1, f"{v:.1f}", ha="center", color=INK, fontsize=10)
    ax.set_ylim(0, 100)
    ax.set_ylabel("Average team quality (0-100)", color=INK_2)
    ax.set_title("Team quality by grouping method (fresh students)", color=INK, loc="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def plot_importance(model, path):
    order = np.argsort(model.feature_importances_)
    fig, ax = plt.subplots(figsize=(6.5, 4.5), facecolor=SURFACE)
    _style(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.barh([FEATURE_NAMES[i] for i in order], model.feature_importances_[order], color=BLUE, height=0.6)
    ax.set_xlabel("Importance", color=INK_2)
    ax.set_title("Which team features drive the prediction", color=INK, loc="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def train(n_teams=6000, seed=42):
    OUT_DIR.mkdir(exist_ok=True)
    print(f"Generating {n_teams} synthetic teams...")
    X, y = generate_training_data(n_teams=n_teams, seed=seed)
    print(f"  quality labels: min {y.min():.1f}, mean {y.mean():.1f}, max {y.max():.1f}")
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=seed)

    candidates = {
        "RandomForest": RandomForestRegressor(n_estimators=150, min_samples_leaf=3,
                                              random_state=seed, n_jobs=-1),
        "GradientBoosting": GradientBoostingRegressor(n_estimators=250, max_depth=3,
                                                      learning_rate=0.05, random_state=seed),
    }
    scores, fitted = {}, {}
    for name, model in candidates.items():
        model.fit(X_train, y_train)
        pred = model.predict(X_test)
        scores[name] = {"r2": round(float(r2_score(y_test, pred)), 4),
                        "mae": round(float(mean_absolute_error(y_test, pred)), 3)}
        fitted[name] = (model, pred)
        print(f"  {name:17s} R2 = {scores[name]['r2']:.3f}   MAE = {scores[name]['mae']:.2f}")

    best = min(scores, key=lambda n: scores[n]["mae"])
    model, pred = fitted[best]
    if "n_jobs" in model.get_params():
        model.set_params(n_jobs=1)  # faster for the small batches the matcher sends
    print(f"Best model: {best}")

    print("Comparing grouping methods on fresh students...")
    comparison = evaluate_matching(model)
    gain = (comparison["ml_model"] - comparison["random"]) / comparison["random"] * 100
    print(f"  random {comparison['random']}  |  formula-only {comparison['formula_only']}  "
          f"|  ML model {comparison['ml_model']}  (ML is {gain:.0f}% better than random)")

    metrics = {"n_teams": n_teams, "test_size": len(y_test), "models": scores, "best_model": best,
               "noise_std_in_labels": 3.0, "matching_comparison": comparison,
               "ml_vs_random_improvement_pct": round(gain, 1),
               "note": "Labels are simulated (formula + noise). Comparison uses the noise-free formula."}
    (OUT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2))
    joblib.dump({"model": model, "model_name": best, "feature_names": FEATURE_NAMES,
                 "metrics": metrics}, OUT_DIR / "team_quality_model.joblib")

    plot_pred_vs_actual(y_test, pred, best, scores[best]["r2"], scores[best]["mae"],
                        OUT_DIR / "pred_vs_actual.png")
    plot_matching(comparison, OUT_DIR / "ml_vs_random.png")
    plot_importance(model, OUT_DIR / "feature_importance.png")
    print(f"Saved model, metrics.json and charts to {OUT_DIR}")
    return metrics


if __name__ == "__main__":
    train()
