"""Write the findings as JSON, a fault log, an Excel workbook with live formulas and a handoff note."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .source import NAMES


def tidy(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {str(k): tidy(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [tidy(v) for v in x]
    return x


def fault_rows(found: dict, step: int) -> list[dict]:
    out = []
    for f in found["faults"]:
        run = found["all_runs"][f["run"]]
        out.append({
            "run": run["run"], "starts": str(run["clock"][f["start"]]), "minutes": round((f["end"] - f["start"]) * step / 60, 1), "cause_recorded": NAMES[f["family"]],
            "caught": "yes" if f["wait"] is not None else "no", "seconds_to_alarm": "" if f["wait"] is None else f["wait"] * step,
            "first_guess": NAMES[f["guess"][0]], "other_guesses": "; ".join(NAMES[g] for g in f["guess"][1:]), "notes": f["cause"],
        })
    return out


def table(book: Workbook, title: str, head: list[str], rows: list[list], widths: list[int]):
    ws = book.create_sheet(title)
    for r in (head, *rows):
        ws.append(r)
    for cell in ws[1]:
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1B1430")
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    return ws


def workbook(found: dict, log: list[dict], out: Path) -> None:
    """The summary sheet counts the fault log with formulas, so a corrected row changes the totals."""
    book = Workbook()
    book.remove(book.active)
    last = len(log) + 1
    names = [r["name"] for r in found["families"]]
    cause, caught = f"'Fault log'!D$2:D${last}", f"'Fault log'!E$2:E${last}"
    rows = [[n, f"=COUNTIF({cause},A{i})", f"=COUNTIFS({cause},A{i},{caught},\"yes\")", f"=IF(B{i}=0,0,C{i}/B{i})"] for i, n in enumerate(names, 2)]
    end = len(names) + 1
    rows.append(["All faults", f"=SUM(B2:B{end})", f"=SUM(C2:C{end})", f"=C{end + 1}/B{end + 1}"])
    ws = table(book, "By cause", ["Cause", "Faults", "Caught", "Share caught"], rows, [34, 10, 10, 14])
    for cell in ws["D"][1:]:
        cell.number_format = "0%"
    for cell in ws[end + 1]:
        cell.font = Font(bold=True)
    head = ["Run", "Starts", "Minutes", "Cause recorded", "Caught", "Seconds to alarm", "First guess", "Other guesses", "Experimenters' notes"]
    table(book, "Fault log", head, [list(r.values()) for r in log], [70, 10, 10, 30, 9, 17, 30, 55, 90])
    table(book, "Alarm limits", ["Limit", "Faults caught", "Share caught", "Median seconds to alarm", "False alarms an hour"],
          [[c["limit"], c["caught"], round(c["share"], 3), c["wait"], round(c["false_per_hour"], 2)] for c in found["curve"]], [9, 15, 14, 25, 22])
    book.save(out)


def handoff(found: dict) -> str:
    o, p, c = found["ours"], found["plain"], found["causes"]
    low, high = min(s["caught"] for s in (*found["splits"], o)), max(s["caught"] for s in (*found["splits"], o))
    missed = [f["name"].lower() for f in found["families"] if f["family"] != "unknown" and f["caught"] * 2 < f["faults"]]
    lines = "\n".join(f"| {f['name']} | {f['faults']} | {f['caught']} | {'' if f['wait'] is None else round(f['wait'])} |" for f in found["families"])
    return f"""# Handoff note

This file is written by `glasscolumn run`, so its numbers always match the data.

## Brief

A distillation column drifts slowly all day, so fixed high and low limits either miss faults or ring all the time.
The question was: can the sensors alone show that something has just changed, and suggest where to look first?

## Data

- {found['runs']} runs of a real laboratory batch column, {found['normal']} normal and {found['runs'] - found['normal']} with faults, {found['seconds']:,} seconds in all.
- Faults were marked by the people who ran the column. Those marks are expert judgement, not exact times.

## Method

1. Average each sensor over ten seconds. Compare the last minute or less with the time before it.
2. Divide each change by the size it normally stays under. That size is learnt from normal runs only.
3. Sound an alarm when two signs are too large for 30 seconds.
4. Suggest causes from the most similar known faults.

Heater, pump and valve settings are not used, because reading them would give the answer away.
Every score comes from operating points the detector had not seen.

## Shown on this data

| | This detector | Fixed limits |
|---|---|---|
| Faults caught, of {o['faults']} | {o['caught']} | {p['caught']} |
| Expected by luck alone | {o['luck']:.0f} | {p['luck']:.0f} |
| False alarms an hour | {o['false_per_hour']:.2f} | {p['false_per_hour']:.2f} |
| Median seconds to alarm | {o['wait']:.0f} | {p['wait']:.0f} |

- With the operating points grouped in {len(found['splits'])} other ways, it caught between {low} and {high}. Quote the range, not one number.
- It caught at least one fault in {found['runs_caught']} of the {found['runs_with_fault']} runs with a marked fault.
- The first cause it named was right for {c['first']} of {c['faults']} faults with a known cause. Always naming the commonest cause would be right {c['always_first']} times.
- The right cause was in its top three {c['three']} times, against {c['always_three']} for always naming the three commonest.

| Cause | Faults | Caught | Median seconds to alarm |
|---|---|---|---|
{lines}

## Not shown

- Nothing here was tested on a full-size plant. This column is 30 mm wide.
- No saving in money, energy or product was measured, so none is claimed.
- Several causes have fewer than ten examples. Treat their rows as hints.
- Causes were named from the moment the experts marked, not from the alarm.

## Limits to know about

- It misses more than half of these: {', '.join(missed)}.
- A very slow change is taken as normal, because the "before" window drifts with it.
- An alarm that was already on when a fault began is counted as a miss.
- Right after a fault the column is still settling. Alarms then are {o['after_per_hour']:.2f} an hour, and are counted apart.

## Next steps

1. Run it beside the operators on one column for a few weeks without acting on it, and log every alarm.
2. Add the heater and pump settings, so a planned change does not look like a fault.
3. Collect more examples of the causes it misses before trusting it with them.

## How to run it again

`glasscolumn run` rebuilds everything. `glasscolumn check FILE.csv` checks one new sensor file.
Settings are in `config.yml`, and each one has a comment.
"""


def write(out: Path, found: dict, step: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    log = fault_rows(found, step)
    keep = {k: v for k, v in found.items() if k not in ("faults", "parts", "all_runs")}
    (out / "summary.json").write_text(json.dumps(tidy(keep), indent=2) + "\n", encoding="utf-8", newline="\n")
    with (out / "fault_log.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, log[0], lineterminator="\n")
        w.writeheader()
        w.writerows(log)
    (out / "handoff.md").write_text(handoff(found), encoding="utf-8", newline="\n")
    workbook(found, log, out / "fault_log.xlsx")