"""glasscolumn run: test the detector and write the reports, charts and page. glasscolumn check FILE: look for faults in a new sensor file."""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from pathlib import Path

import yaml

from . import source, study
from .source import NAMES

log = logging.getLogger("glasscolumn")


def settings(root: Path) -> dict:
    cfg = yaml.safe_load((root / "config.yml").read_text(encoding="utf-8"))
    whole = [cfg["step"], cfg["warm_up"], cfg["hold"], *cfg["recent"], *cfg["before"], *cfg["agree"]]
    if len(cfg["sensors"]) < 2 or min(cfg["sensors"].values()) <= 0:
        raise ValueError("config.yml: list at least two sensors, each with a floor above 0")
    if not all(isinstance(x, int) and x > 0 for x in whole) or cfg["folds"] < 2 or not cfg["limit"] or min(cfg["limit"]) <= 0:
        raise ValueError("config.yml: step, warm_up, hold, recent, before and agree must be whole numbers above 0, folds at least 2 and every limit above 0")
    if max(cfg["agree"]) > 2 * len(cfg["sensors"]):
        raise ValueError("config.yml: agree cannot be more than twice the number of sensors")
    return cfg


def run(root: Path) -> dict:
    from . import charts, reports, site  # slow to load, and only needed here

    cfg = settings(root)
    found = study.run(*study.load(root / cfg["data"], list(cfg["sensors"])), cfg)
    reports.write(root / "reports", found, cfg["step"])
    charts.draw(found, root / "assets")
    site.write_page(root / "docs" / "index.html", site.page_data(found, cfg))
    o, p = found["ours"], found["plain"]
    log.info("caught %d of %d faults, %.2f false alarms an hour", o["caught"], o["faults"], o["false_per_hour"])
    log.info("fixed limits: caught %d, %.2f false alarms an hour", p["caught"], p["false_per_hour"])
    return found


def check(root: Path, file: Path) -> list[dict]:
    cfg = settings(root)
    with file.open(encoding="utf-8-sig", newline="") as f:
        new = study.ticks(list(csv.DictReader(f)), list(cfg["sensors"]), cfg["step"])
    return study.check(new, *study.load(root / cfg["data"], list(cfg["sensors"])), cfg)


def main() -> None:
    p = argparse.ArgumentParser(prog="glasscolumn", description=__doc__)
    p.add_argument("--root", type=Path, default=Path.cwd(), help="folder with config.yml")
    todo = p.add_subparsers(dest="command", required=True)
    todo.add_parser("run", help="test the detector and write everything")
    todo.add_parser("check", help="look for faults in one sensor file").add_argument("file", type=Path)
    todo.add_parser("prepare", help="rebuild data/ from the downloaded archives").add_argument("raw", type=Path)
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    logging.getLogger("matplotlib").setLevel(logging.WARNING)
    try:
        if a.command == "run":
            run(a.root)
        elif a.command == "prepare":
            cfg = settings(a.root)
            log.info("%s", source.prepare(a.raw, a.root / cfg["data"], list(cfg["sensors"]), cfg["step"]))
        else:
            found = check(a.root, a.file)
            print(f"{len(found)} alarm{'' if len(found) == 1 else 's'}")
            for f in found:
                print(f"{f['start']} to {f['end']}  signs: {', '.join(f['signs'])}  look first at: {'; '.join(NAMES[c] for c in f['causes'])}")
    except (OSError, ValueError) as e:
        log.error("%s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()