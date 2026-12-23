"""Write docs/index.html: one self-contained page, a night shift beside the glass column, replaying real runs."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .reports import tidy
from .source import NAMES, query

BEFORE, AFTER = 90, 60  # ticks shown before a fault begins and after


def window(run: dict, found: dict | None, warm_up: int) -> tuple[int, int]:
    """The stretch to replay. It never includes an earlier fault, so there is only one thing to spot."""
    if found is None:
        return warm_up, warm_up + BEFORE + AFTER
    marked = np.flatnonzero(run["label"][: found["start"]] >= 2)
    first = int(marked[-1]) + 1 if len(marked) else 0
    return max(first, warm_up, found["start"] - BEFORE), min(len(run["label"]), found["start"] + AFTER)


def shifts(found: dict, warm_up: int) -> list[dict]:
    """One replay per kind of fault, plus one normal run. Picked by rule: the longest quiet lead-in, and typical of whether the detector catches that kind."""
    runs, out = found["all_runs"], []
    for row in found["families"]:
        if row["family"] == "unknown":
            continue
        usual = row["caught"] * 2 >= row["faults"]
        mine = [f for f in found["faults"] if f["family"] == row["family"]]
        options = [f for f in mine if (f["wait"] is not None) == usual] or mine
        out.append((max(options, key=lambda f: (f["start"] - window(runs[f["run"]], f, warm_up)[0], -f["run"])), row["family"]))
    calm = max((i for i, r in enumerate(runs) if r["kind"] == "normal" and not found["parts"][i]["alarm"].any()), key=lambda i: len(runs[i]["label"]))
    out.append((None, "normal"))
    result = []
    for turn, (f, family) in enumerate(out):
        n = calm if f is None else f["run"]
        run, part = runs[n], found["parts"][n]
        a, b = window(run, f, warm_up)
        if f is not None:
            a = max(a, f["start"] - 42 - turn * 23 % 49)  # a different lead-in each time, so the moment cannot be guessed
            b = min(len(run["label"]), a + BEFORE + AFTER)
        alarm = None if f is None or f["wait"] is None else f["start"] + f["wait"] - a
        false = [int(s - a) for s in np.flatnonzero(np.diff(part["alarm"].astype(int), prepend=0) == 1) if a <= s < b and (f is None or s < f["start"])]
        signs = []
        if f is not None:
            strength = np.abs(part["sized"][f["start"] : f["start"] + 12]).mean(axis=0)
            half = len(found["sensors"])
            for i in np.argsort(-strength):
                if (s := found["sensors"][i % half]) not in signs:
                    signs.append(s)
        result.append({
            "family": family, "run": run["run"], "mixture": run["mixture"], "clock": str(run["clock"][a]), "fault": None if f is None else f["start"] - a,
            "end": None if f is None else min(f["end"], b) - a, "alarm": alarm, "false": false, "cause": "" if f is None else f["cause"],
            "guess": [] if f is None else f["guess"], "signs": signs[:3], "limit": part["limit"],
            "score": [round(float(x), 2) for x in np.minimum(part["score"][a:b], 20)],
            "v": {s: [round(float(x), 2) for x in run["value"][a:b, i]] for i, s in enumerate(found["sensors"])},
        })
    return result


def page_data(found: dict, cfg: dict) -> dict:
    keep = ("ours", "plain", "curve", "splits", "families", "causes", "runs", "normal", "points", "seconds", "runs_with_fault", "runs_caught")
    sql = {k: query(k).strip() for k in ("ten_seconds", "checks")}
    return tidy({**{k: found[k] for k in keep}, "names": NAMES, "step": cfg["step"], "shifts": shifts(found, cfg["warm_up"]), "sql": sql})


def write_page(out: Path, data: dict) -> None:
    template = Path(__file__).with_name("site.html").read_text(encoding="utf-8")
    if template.count("/*DATA*/null") != 1:
        raise ValueError("the page template has no single data slot")
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("/*DATA*/null", text), encoding="utf-8", newline="\n")