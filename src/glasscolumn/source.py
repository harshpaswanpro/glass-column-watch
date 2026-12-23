"""Turn the published archives into the small tables this project uses."""

from __future__ import annotations

import csv
import re
import tempfile
import zipfile
from pathlib import Path

import duckdb
import yaml

QUERIES = Path(__file__).with_name("queries.sql").read_text("utf-8")

# Which part of the plant an incident belongs to. First match wins; "words" are looked for in the notes the experimenters wrote.
FAMILIES = [
    ("sensor", "Sensor giving false readings", ("compromised sensor",)),
    ("foam", "Foam in the column", ("foaming", "detergent")),
    ("gas", "Gas leaking in", ("inert gas", "air ingress")),
    ("cooling", "Condenser cooling changed", ("cooling capacity",)),
    ("pressure", "Vacuum pressure changed", ("vacuum line throttling",)),
    ("level", "Boiler running dry", ("liquid level in reboiler",)),
    ("reflux", "Reflux changed", ("reflux ratio",)),
    ("less_heat", "Less heat to the boiler", ("reduced main heat", "reduced heat input")),
    ("more_heat", "More heat to the boiler", ("increased main heat", "increased heat input")),
    ("drawn", "Liquid drawn off", ("reflux egress", "loss of reboiler", "condensed distillate")),
]
NAMES = {key: name for key, name, _ in FAMILIES} | {"unknown": "Cause not recorded"}


def query(name: str, **values: object) -> str:
    text = re.search(rf"-- name: {name}\n(.*?)(?=\n-- name: |\Z)", QUERIES, re.S).group(1)
    return text.format(**values) if values else text


def family(cause: str | None, effect: str | None) -> str:
    text = f"{effect or ''} {cause or ''}".lower()
    if not text.strip():
        return "unknown"
    # One note says "Increase of heater (H701) power" but is labelled as reduced heat. The heater record shows 210 W going up to 297.5 W.
    if (cause or "").lower().startswith("increase of heater") and "reduced" in (effect or "").lower():
        return "more_heat"
    return next((key for key, _, words in FAMILIES if any(w in text for w in words)), "unknown")


def as_list(value: object) -> list:
    return value if isinstance(value, list) else [value]


def incidents(text: str, run: str) -> list[dict]:
    """Read the experimenters' notes for one run. One incident can be written once per sensor, so repeats are merged."""
    found: dict[tuple, dict] = {}
    for item in (yaml.safe_load(text) or {}).get("anomalies") or []:
        if item.get("class") in (None, "None"):
            continue
        mode = item.get("PerturbationMode") or {}
        cause, effect = item.get("Perturbation"), mode.get("label")
        for start, end in zip(as_list(item["hasBeginning"]), as_list(item["hasEnd"]), strict=True):
            found.setdefault(
                (item["id"], str(start)),
                {
                    "run": run,
                    "incident": item["id"],
                    "start": str(start),
                    "end": str(end),
                    "family": family(cause, effect),
                    "cause": " ".join(str(cause or "").split()),
                    "effect": " ".join(str(effect or "").split()),
                    "negligible": int("negligible" in str(item.get("comment") or "").lower()),
                },
            )
    return list(found.values())


def unpack(archive: Path, folder: Path) -> list[Path]:
    """Unpack only the running phase, and refuse names that would land outside the folder."""
    out = []
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.is_dir() or "/Operation/" not in info.filename:
                continue
            target = (folder / info.filename.split("/Operation/", 1)[1]).resolve()
            if not target.is_relative_to(folder.resolve()):
                raise ValueError(f"unsafe name in {archive.name}: {info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(info))
            out.append(target)
    return out


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def prepare(raw: Path, data: Path, sensors: list[str], step: int) -> dict:
    """Build data/readings.parquet, data/runs.csv and data/incidents.csv from the downloaded archives."""
    labels, readings = next(raw.glob("00_*.zip")), next(raw.glob("01_*.zip"))
    data.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "labels", Path(tmp) / "sensors"
        notes = [p for p in unpack(labels, a) if p.suffix == ".yaml"]
        unpack(readings, b)
        con = duckdb.connect()
        for name, folder in (("labels", a), ("sensors", b)):
            con.execute(
                f"create view {name} as select regexp_extract(replace(filename, '\\', '/'), '/{name}/(.*)\\.csv$', 1) as run, * exclude (filename) "
                f"from read_csv('{folder.as_posix()}/**/*.csv', filename = true, union_by_name = true, all_varchar = true)"
            )
        columns = ", ".join(f"try_cast(s.{c} as double) as {c}" for c in sensors)
        con.execute(f'create table readings as select s.run, s.Time as clock, {columns}, l."Label (anomaly)" as label from sensors s left join labels l using (run, Time)')
        problems = {p: n for p, n in con.execute(query("checks")).fetchall() if n}
        if problems:
            raise ValueError(f"the data failed its checks: {problems}")
        wide = ", ".join(f"round(avg({c}), 3)::float as {c}, round(coalesce(stddev_pop({c}), 0), 3)::float as {c}_moved" for c in sensors)
        ticks = query("ten_seconds", step=step, columns=wide).strip().rstrip(";")
        con.execute(f"copy ({ticks}) to '{(data / 'readings.parquet').as_posix()}' (format parquet, compression zstd, compression_level 19)")
        cur = con.execute(query("run_list"))
        names = [c[0] for c in cur.description]
        runs = [dict(zip(names, r, strict=True)) for r in cur.fetchall()]
        write_csv(data / "runs.csv", runs)
        rows = [i for p in sorted(notes) for i in incidents(p.read_text("utf-8"), p.relative_to(a).with_suffix("").as_posix())]
        write_csv(data / "incidents.csv", rows)
        con.close()
    return {"runs": len(runs), "seconds": sum(r["seconds"] for r in runs), "incidents": len({(r["run"], r["incident"]) for r in rows})}
