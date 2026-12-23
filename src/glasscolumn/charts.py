"""Charts for the README."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

INK, SOFT, AMBER, GREY = "#1b1430", "#625a78", "#c2560c", "#b9b2c4"


def _axes(title: str, note: str, tall: float = 4.4, left: float = 0.09):
    fig, ax = plt.subplots(figsize=(9, tall), dpi=150)
    fig.subplots_adjust(top=1 - 0.95 / tall, bottom=0.7 / tall, left=left, right=0.96)
    fig.text(0.02, 1 - 0.33 / tall, title, fontsize=14, fontweight="bold", color=INK)
    fig.text(0.02, 1 - 0.62 / tall, note, fontsize=10, color=SOFT)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#d8d2df")
    ax.tick_params(colors=SOFT, length=0)
    ax.set_axisbelow(True)
    return fig, ax


def _save(fig, out: Path) -> None:
    fig.savefig(out, facecolor="white", metadata={"Software": None})
    plt.close(fig)


def draw(found: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    o, p = found["ours"], found["plain"]
    rows = [f for f in found["families"] if f["family"] != "unknown"]
    rows.sort(key=lambda f: (-f["caught"] / f["faults"], -f["faults"]))
    note = "Faults caught out of all faults with a recorded cause, on operating points not seen before"
    fig, ax = _axes("Which faults the detector catches", note, 1.6 + 0.36 * len(rows), 0.27)
    ax.barh(range(len(rows)), [f["faults"] for f in rows], color="#e6e2ec", height=0.6)
    ax.barh(range(len(rows)), [f["caught"] for f in rows], color=AMBER, height=0.6)
    for i, f in enumerate(rows):
        ax.text(f["faults"] + 0.4, i, f"{f['caught']} of {f['faults']}", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(rows)), [f["name"] for f in rows], color=INK, fontsize=10)
    ax.set_xticks([])
    ax.set_ylim(len(rows) - 0.4, -0.6)
    _save(fig, out / "by_cause.png")

    fig, ax = _axes("A stricter limit rings less but misses more", "Each dot is one alarm limit. The square is the usual method, a fixed high and low limit per sensor")
    c = found["curve"]
    ax.plot([x["false_per_hour"] for x in c], [x["share"] * 100 for x in c], color=AMBER, linewidth=2, marker="o", markersize=7)
    ax.scatter([p["false_per_hour"]], [p["share"] * 100], s=110, color=INK, marker="s", zorder=3)
    ax.annotate("Fixed limits", (p["false_per_hour"], p["share"] * 100), (12, -4), textcoords="offset points", color=INK, fontweight="bold")
    ours = f"Chosen settings: {o['share']:.0%}, {o['false_per_hour']:.2f} an hour"
    ax.annotate(ours, (o["false_per_hour"], o["share"] * 100), (14, -22), textcoords="offset points", color=AMBER, fontweight="bold")
    ax.scatter([o["false_per_hour"]], [o["share"] * 100], s=130, facecolor="white", edgecolor=AMBER, linewidth=2.5, zorder=4)
    ax.set_ylim(0, 100)
    ax.set_xlim(0, None)
    ax.set_xlabel("False alarms an hour", color=SOFT)
    ax.set_ylabel("Faults caught (%)", color=SOFT)
    ax.grid(axis="y", color="#eeeaf2")
    _save(fig, out / "limits.png")
