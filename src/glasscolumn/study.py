"""Test the detector and the cause finder on operating points they have never seen."""

from __future__ import annotations

import collections
import csv
import itertools
from pathlib import Path

import duckdb
import numpy as np

from . import detector
from .source import NAMES

GRACE = 6  # ticks after a fault ends in which a late alarm still counts
LOOK = 12  # ticks of evidence the cause finder waits for after a fault shows


def load(data: Path, sensors: list[str]) -> tuple[list[dict], list[dict]]:
    """One entry per run with its readings as arrays, and the experimenters' incidents."""
    cols = ", ".join(sensors) + ", " + ", ".join(f"{s}_moved" for s in sensors)
    got = duckdb.sql(f"select run, clock, label, {cols} from '{(data / 'readings.parquet').as_posix()}' order by run, tick").fetchnumpy()
    names, first = np.unique(np.asarray(got["run"]).astype(str), return_index=True)
    ends = [*first[1:], len(got["label"])]
    value = np.column_stack([np.asarray(got[s], float) for s in sensors])
    moved = np.column_stack([np.asarray(got[f"{s}_moved"], float) for s in sensors])
    clock, label = np.asarray(got["clock"]).astype(str), np.asarray(got["label"], int)
    if not np.isfinite(value).all():
        raise ValueError("readings.parquet has gaps")
    with (data / "runs.csv").open(encoding="utf-8") as f:
        about = {r["run"]: r for r in csv.DictReader(f)}
    with (data / "incidents.csv").open(encoding="utf-8") as f:
        incidents = list(csv.DictReader(f))
    runs = [{**about[n], "value": value[a:b], "moved": moved[a:b], "clock": clock[a:b], "label": label[a:b]} for n, a, b in zip(names, first, ends, strict=True)]
    return runs, incidents


def groups(runs: list[dict], folds: int, seed: int) -> dict[str, int]:
    """Whole operating points go into one group, so a test never sees a sister run of what it learnt from."""
    points = sorted({r["operating_point"] for r in runs})
    order = np.random.default_rng(seed).permutation(len(points))
    return {points[i]: int(k % folds) for k, i in enumerate(order)}


def cause_of(run: dict, start: int, end: int, incidents: list[dict]) -> dict | None:
    """The recorded incident that overlaps this marked stretch. One with a known cause wins."""
    a, b = run["clock"][start], run["clock"][end - 1]
    near = [i for i in incidents if i["run"] == run["run"] and i["negligible"] == "0" and i["start"] <= b and i["end"] >= a]
    return min(near, key=lambda i: (i["family"] == "unknown", i["start"]), default=None)


def faults(runs: list[dict], incidents: list[dict], warm_up: int) -> list[dict]:
    """Every stretch the experts marked as a visible fault, once the warm-up is over."""
    out = []
    for n, r in enumerate(runs):
        for a, b in detector.spans(r["label"] == 2):
            if b <= warm_up:
                continue
            i = cause_of(r, a, b, incidents)
            out.append({"run": n, "start": a, "end": b, "family": i["family"] if i else "unknown", "cause": i["cause"] if i else ""})
    return out


def judge(run: dict, alarm: np.ndarray, warm_up: int) -> dict:
    """Compare one run's alarms with the experts' marks. An alarm that was already on when a fault began earns nothing."""
    started = [a for a, _ in detector.spans(alarm)]
    label, hits, used = run["label"], {}, set()
    for a, b in detector.spans(label == 2):
        if b <= warm_up:
            continue
        early = a
        while early > 0 and label[early - 1] == 1:
            early -= 1
        good = [s for s in started if early <= s < b + GRACE]
        hits[a] = None if not good else max(good[0] - a, 0)
        used.update(good)
    quiet = label == 0
    quiet[:warm_up] = False
    # Right after a fault the column is still settling, so that time is reported but not called normal.
    seen = np.maximum.accumulate(label > 0)
    clean = quiet & ~seen
    return {
        "hits": hits,
        "false": sum(1 for s in started if clean[s] and s not in used),
        "clean": int(clean.sum()),
        "false_after": sum(1 for s in started if quiet[s] and seen[s] and s not in used),
        "after": int((quiet & seen).sum()),
    }


def total(parts: list[dict], step: int) -> dict:
    hits = [h for p in parts for h in p["hits"].values()]
    waits = sorted(h * step for h in hits if h is not None)
    hours, after = (sum(p[k] for p in parts) * step / 3600 for k in ("clean", "after"))
    return {
        "faults": len(hits),
        "caught": len(waits),
        "share": len(waits) / len(hits) if hits else 0.0,
        "wait": float(np.median(waits)) if waits else None,
        "false": sum(p["false"] for p in parts),
        "hours": hours,
        "false_per_hour": sum(p["false"] for p in parts) / hours if hours else 0.0,
        "after_per_hour": sum(p["false_after"] for p in parts) / after if after else 0.0,
    }


def all_changes(runs: list[dict], cfg: dict, floor: np.ndarray) -> dict[tuple, list[np.ndarray]]:
    """The changes in every run for each pair of time windows. They do not depend on the split, so they are worked out once."""
    return {k: [detector.changes(r["value"], r["moved"], floor, *k) for r in runs] for k in itertools.product(cfg["recent"], cfg["before"])}


def trial(runs: list[dict], raw: dict, cfg: dict, floor: np.ndarray, learn: np.ndarray) -> dict:
    """Learn what is usual from the normal runs in `learn`, and pick the settings that catch most faults there."""
    best, scores = None, {}
    for k, change in raw.items():
        size = detector.usual_size(np.vstack([change[i][cfg["warm_up"] :] for i in np.flatnonzero(learn) if runs[i]["kind"] == "normal"]), floor)
        sized = [x / size for x in change]
        for agree in cfg["agree"]:
            scores = [detector.score(x, agree) for x in sized]
            for limit in cfg["limit"]:
                t = total(judged(runs, scores, learn, limit, cfg), cfg["step"])
                if t["false_per_hour"] <= cfg["false_alarms"] and (best is None or t["share"] > best["share"]):
                    best = {"share": t["share"], "recent": k[0], "before": k[1], "agree": agree, "limit": limit, "size": size, "sized": sized, "scores": scores}
    if best is None:
        raise ValueError("no setting keeps false alarms low enough; raise false_alarms or limit in config.yml")
    return best


def judged(runs: list[dict], scores: list[np.ndarray], which: np.ndarray, limit: float, cfg: dict) -> list[dict]:
    return [judge(runs[i], detector.alarms(scores[i], limit, cfg["hold"], cfg["warm_up"]), cfg["warm_up"]) for i in np.flatnonzero(which)]


def detect(runs: list[dict], raw: dict, fold: dict[str, int], cfg: dict, floor: np.ndarray) -> dict:
    """For each group, learn and pick settings on the other groups, then test on the one left out."""
    of = np.array([fold[r["operating_point"]] for r in runs])
    parts, picked, curve = [None] * len(runs), [], collections.defaultdict(list)
    for g in range(cfg["folds"]):
        b, test = trial(runs, raw, cfg, floor, of != g), of == g
        for i, p in zip(np.flatnonzero(test), judged(runs, b["scores"], test, b["limit"], cfg), strict=True):
            alarm = detector.alarms(b["scores"][i], b["limit"], cfg["hold"], cfg["warm_up"])
            parts[i] = {**p, "sized": b["sized"][i], "score": b["scores"][i], "alarm": alarm, "limit": b["limit"]}
        for other in cfg["limit"]:
            curve[other] += judged(runs, b["scores"], test, other, cfg)
        picked.append({"group": g, **{k: b[k] for k in ("recent", "before", "agree", "limit")}})
    return {"parts": parts, "picked": picked, "curve": [{"limit": c, **total(p, cfg["step"])} for c, p in curve.items()]}


def by_luck(found: list[dict], per_hour: float, step: int) -> float:
    """Faults that alarms sounding at random, at the measured false-alarm rate, would be expected to land in."""
    return float(sum(1 - np.exp(-per_hour * (f["end"] - f["start"] + GRACE) * step / 3600) for f in found))


def other_splits(runs: list[dict], raw: dict, cfg: dict, floor: np.ndarray, seeds: range) -> list[dict]:
    """Repeat the whole test with the operating points grouped differently."""
    out = []
    for s in seeds:
        t = total(detect(runs, raw, groups(runs, cfg["folds"], s), cfg, floor)["parts"], cfg["step"])
        out.append({"seed": s, "caught": t["caught"], "false_per_hour": t["false_per_hour"]})
    return out

def plain_limits(runs: list[dict], fold: dict[str, int], cfg: dict) -> list[dict]:
    """The usual way: a fixed high and low limit per sensor, set from normal runs of the other groups."""
    out = []
    for r in runs:
        rest = np.vstack([q["value"][cfg["warm_up"]:] for q in runs if q["kind"] == "normal" and fold[q["operating_point"]] != fold[r["operating_point"]]])
        low, high = np.quantile(rest, [0.001, 0.999], axis=0)
        over = ((r["value"] < low) | (r["value"] > high)).any(axis=1).astype(float)
        out.append(judge(r, detector.alarms(over, 0.5, cfg["hold"], cfg["warm_up"]), cfg["warm_up"]))
    return out


def ticks(rows: list[dict], sensors: list[str], step: int) -> dict:
    """Turn one-second rows of a new file into the ticks the detector reads."""
    if len(rows) < step * 2:
        raise ValueError("the file is too short")
    missing = [s for s in ("Time", *sensors) if s not in rows[0]]
    if missing:
        raise ValueError(f"the file has no column {', '.join(missing)}")
    try:
        x = np.array([[float(r[s]) for s in sensors] for r in rows])
    except (TypeError, ValueError) as e:
        raise ValueError("the file has an empty or non-numeric reading") from e
    if not np.isfinite(x).all():
        raise ValueError("the file has an empty or non-numeric reading")
    n = len(x) // step
    part = x[: n * step].reshape(n, step, -1)
    return {"value": part.mean(axis=1).round(3), "moved": part.std(axis=1).round(3), "clock": np.array([rows[i * step]["Time"] for i in range(n)])}


def check(new: dict, runs: list[dict], incidents: list[dict], cfg: dict) -> list[dict]:
    """Learn from every published run, then list the alarms in a new one with the likely causes."""
    floor = np.array(list(cfg["sensors"].values()), float)
    b = trial(runs, all_changes(runs, cfg, floor), cfg, floor, np.ones(len(runs), bool))
    known = [f for f in faults(runs, incidents, cfg["warm_up"]) if f["family"] != "unknown"]
    for f in known:
        f["signature"] = signature(b["sized"][f["run"]], f["start"])
    sized = detector.changes(new["value"], new["moved"], floor, b["recent"], b["before"]) / b["size"]
    alarm = detector.alarms(detector.score(sized, b["agree"]), b["limit"], cfg["hold"], cfg["warm_up"])
    out = []
    for a, e in detector.spans(alarm):
        top = np.argsort(-np.abs(sized[a]))[:3]
        names = list(cfg["sensors"])
        out.append({
            "start": str(new["clock"][a]), "end": str(new["clock"][e - 1]), "causes": rank(signature(sized, a), known),
            "signs": [names[i] if i < len(names) else f"{names[i - len(names)]} noise" for i in top],
        })
    return out


def signature(sized: np.ndarray, start: int) -> np.ndarray:
    """The pattern of changes shortly after a fault shows, scaled to length one."""
    part = np.clip(sized[start : start + LOOK], -8, 8)
    v = part.mean(axis=0)
    return v / (np.linalg.norm(v) or 1.0)


def rank(sign: np.ndarray, known: list[dict], near: int = 5) -> list[str]:
    """The three likeliest causes, voted for by the most similar known faults. Common causes get a smaller vote each."""
    size = collections.Counter(k["family"] for k in known)
    close = sorted(((float(k["signature"] @ sign), k["family"]) for k in known), reverse=True)[: near * 3]
    votes: dict[str, float] = collections.defaultdict(float)
    for n, (alike, cause) in enumerate(close):
        votes[cause] += max(alike, 0.01) / size[cause] ** 0.5 if n < near else 0.001
    return sorted(votes, key=lambda x: -votes[x])[:3]


def name_causes(runs: list[dict], found: list[dict], parts: list[dict], fold: dict[str, int]) -> None:
    """Name each fault from faults at other groups of operating points only."""
    for f in found:
        f["signature"] = signature(parts[f["run"]]["sized"], f["start"])
        f["group"] = fold[runs[f["run"]]["operating_point"]]
    for f in found:
        f["guess"] = rank(f["signature"], [k for k in found if k["family"] != "unknown" and k["group"] != f["group"]])

def run(runs: list[dict], incidents: list[dict], cfg: dict) -> dict:
    sensors, floor = list(cfg["sensors"]), np.array(list(cfg["sensors"].values()), float)
    fold = groups(runs, cfg["folds"], cfg["seed"])
    raw = all_changes(runs, cfg, floor)
    d = detect(runs, raw, fold, cfg, floor)
    found = faults(runs, incidents, cfg["warm_up"])
    name_causes(runs, found, d["parts"], fold)
    for f in found:
        f["wait"] = d["parts"][f["run"]]["hits"][f["start"]]
    known = [f for f in found if f["family"] != "unknown"]
    often = [n for _, n in collections.Counter(f["family"] for f in known).most_common(3)]
    families = []
    for key, name in NAMES.items():
        mine = [f for f in found if f["family"] == key]
        if mine:
            waits = [f["wait"] * cfg["step"] for f in mine if f["wait"] is not None]
            families.append({
                "family": key, "name": name, "faults": len(mine), "runs": len({f["run"] for f in mine}), "caught": len(waits),
                "wait": float(np.median(waits)) if waits else None,
                "first": sum(f["guess"][0] == key for f in mine), "three": sum(key in f["guess"] for f in mine),
            })
    ours, plain = total(d["parts"], cfg["step"]), total(plain_limits(runs, fold, cfg), cfg["step"])
    for t in (ours, plain):
        t["luck"] = by_luck(found, t["false_per_hour"], cfg["step"])
    with_fault = [p for r, p in zip(runs, d["parts"], strict=True) if r["kind"] == "fault" and p["hits"]]
    return {
        "sensors": sensors,
        "runs": len(runs), "normal": sum(r["kind"] == "normal" for r in runs), "points": len(fold),
        "seconds": sum(int(r["seconds"]) for r in runs),
        "ours": ours, "plain": plain, "splits": other_splits(runs, raw, cfg, floor, range(cfg["seed"] + 1, cfg["seed"] + 1 + cfg["other_splits"])),
        "runs_with_fault": len(with_fault), "runs_caught": sum(any(h is not None for h in p["hits"].values()) for p in with_fault),
        "curve": d["curve"], "picked": d["picked"], "families": families,
        "causes": {
            "faults": len(known),
            "first": sum(f["guess"][0] == f["family"] for f in known), "three": sum(f["family"] in f["guess"] for f in known),
            # What you would score by always naming the most frequent causes. This is a strict yardstick: it already knows the counts.
            "always_first": often[0], "always_three": sum(often),
        },
        "faults": found, "parts": d["parts"], "all_runs": runs,
    }
