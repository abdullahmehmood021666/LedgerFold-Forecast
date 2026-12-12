"""Render the README's two-panel chart using the verified result records."""

import csv
import io
import json
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
INK = "#18324b"
TEAL = "#0e746c"
BLUE = "#395c90"
GRID = "#dce5ee"


def archived_mean(attempt):
    path = ROOT / "results" / "archive" / attempt / "reports" / "model_comparison.csv"
    with path.open(newline="", encoding="utf-8") as file:
        return mean(float(row["mean_nrmse"]) for row in csv.DictReader(file) if row["selected"] == "True")


def style(axis):
    axis.set_axisbelow(True)
    axis.yaxis.grid(color=GRID)
    axis.tick_params(axis="both", length=0, pad=6)
    for side in ("top", "right", "left"):
        axis.spines[side].set_visible(False)
    axis.spines["bottom"].set_color(GRID)


def main():
    board = json.loads((ROOT / "docs" / "leaderboard.json").read_text(encoding="utf-8"))
    benchmark = json.loads((ROOT / "docs" / "benchmark.json").read_text(encoding="utf-8"))
    historical = [
        archived_mean("attempt_1"),
        archived_mean("attempt_2"),
        benchmark["historical_validation"]["mean_subject_nrmse"],
    ]
    leaderboard = [float(board["first_place_score"]), float(board["final_score"])]
    with plt.rc_context({
        "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
        "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "svg.hashsalt": "ledgerfold-1.1",
    }):
        fig, (left, right) = plt.subplots(1, 2, figsize=(9.8, 4.0), layout="constrained")
        fig.suptitle("LedgerFold Forecast performance", x=.03, ha="left", fontsize=18, fontweight="bold")

        style(left)
        left.set_title("Official private leaderboard", loc="left", fontweight="bold")
        bars = left.bar(["First place", "Anonymous (10th)"], leaderboard, color=[BLUE, TEAL], width=.55)
        left.set_ylim(0, .211)
        left.set_ylabel("Displayed final score")
        left.bar_label(bars, labels=[f"{value:.4f}" for value in leaderboard], padding=4, fontweight="bold", color=INK)

        style(right)
        right.set_title("Historical chronological validation", loc="left", fontweight="bold")
        right.plot(["Attempt 1", "Attempt 2", "Final"], historical, "o-", color=TEAL, linewidth=2.4, markersize=7)
        right.set_ylim(.2234, .2265)
        right.set_yticks([.2235, .2245, .2255, .2265])
        right.set_ylabel("Mean normalized RMSE (zoomed scale)")
        for index, value in enumerate(historical):
            right.annotate(f"{value:.5f}", (index, value), xytext=(0, 10), textcoords="offset points",
                           ha="center", fontweight="bold", color=INK)

        path = ROOT / "docs" / "figures" / "performance.svg"
        path.parent.mkdir(parents=True, exist_ok=True)
        buffer = io.StringIO()
        fig.savefig(buffer, format="svg", metadata={"Date": None, "Title": "Official and historical LedgerFold Forecast results"})
        svg = "\n".join(line.rstrip() for line in buffer.getvalue().splitlines()) + "\n"
        path.write_text(svg, encoding="utf-8")
        plt.close(fig)


if __name__ == "__main__":
    main()
