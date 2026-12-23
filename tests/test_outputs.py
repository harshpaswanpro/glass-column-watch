import csv
import json
import shutil
from pathlib import Path

import numpy as np
import openpyxl
import pytest

from glasscolumn import __main__ as cli
from glasscolumn import study

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("built")
    shutil.copy(ROOT / "config.yml", root)
    shutil.copytree(ROOT / "data", root / "data")
    return root, cli.run(root)


def page(root):
    text = (root / "docs" / "index.html").read_text(encoding="utf-8")
    start = text.index("const D=") + 8
    return json.loads(text[start : text.index("\n", start)].rstrip(";"))


def test_no_operating_point_is_both_learnt_from_and_tested(built):
    _, found = built
    fold = study.groups(found["all_runs"], 5, 1)
    assert sorted(set(fold.values())) == [0, 1, 2, 3, 4]
    assert all(f["group"] == fold[found["all_runs"][f["run"]]["operating_point"]] for f in found["faults"])


def test_the_detector_beats_fixed_limits_and_luck(built):
    _, found = built
    ours, plain = found["ours"], found["plain"]
    assert ours["caught"] > plain["caught"] and ours["false_per_hour"] < plain["false_per_hour"]
    assert ours["caught"] > 3 * ours["luck"]
    assert min(s["caught"] for s in found["splits"]) > plain["caught"]


def test_the_cause_finder_beats_naming_the_commonest(built):
    c = built[1]["causes"]
    assert c["first"] > c["always_first"] and c["three"] > c["always_three"]


def test_counts_agree_everywhere(built):
    root, found = built
    with (root / "reports" / "fault_log.csv").open(encoding="utf-8") as f:
        log = list(csv.DictReader(f))
    assert len(log) == found["ours"]["faults"] == sum(f["faults"] for f in found["families"])
    assert sum(r["caught"] == "yes" for r in log) == found["ours"]["caught"] == sum(f["caught"] for f in found["families"])
    assert page(root)["ours"]["caught"] == found["ours"]["caught"]
    assert f"| {found['ours']['caught']} | {found['plain']['caught']} |" in (root / "reports" / "handoff.md").read_text(encoding="utf-8")


def test_the_workbook_counts_with_formulas(built):
    book = openpyxl.load_workbook(built[0] / "reports" / "fault_log.xlsx")
    ws = book["By cause"]
    assert ws["B2"].value.startswith("=COUNTIF(") and ws["C2"].value.startswith("=COUNTIFS(")
    assert book["Fault log"].max_row == built[1]["ours"]["faults"] + 1


def test_every_shift_on_the_page_can_be_played(built):
    shifts = page(built[0])["shifts"]
    assert len(shifts) == 11 and sum(s["fault"] is None for s in shifts) == 1
    for s in shifts:
        n = len(s["score"])
        assert all(len(v) == n for v in s["v"].values())
        if s["fault"] is not None:
            assert 30 <= s["fault"] < s["end"] <= n and len(s["signs"]) == 3
            assert s["alarm"] is None or s["fault"] <= s["alarm"] < n
    assert len({s["fault"] for s in shifts}) > 5


def test_a_replay_shows_no_other_fault_first(built):
    root, found = built
    runs = {r["run"]: r for r in found["all_runs"]}
    for s in page(root)["shifts"]:
        r = runs[s["run"]]
        a = list(r["clock"]).index(s["clock"])
        before = r["label"][a : a + (s["fault"] if s["fault"] is not None else len(s["score"]))]
        assert not np.any(before >= 2)


def test_the_page_needs_nothing_from_outside(built):
    text = (built[0] / "docs" / "index.html").read_text(encoding="utf-8")
    assert "<script src" not in text and "@import" not in text and "fetch(" not in text


def test_the_sample_file_gives_the_right_cause():
    found = cli.check(ROOT, ROOT / "data" / "sample_run.csv")
    assert found and "pressure" in found[0]["causes"]
    assert "11:30:00" <= found[0]["start"] <= "11:33:00"


def test_bad_settings_are_refused(tmp_path):
    text = (ROOT / "config.yml").read_text(encoding="utf-8")
    (tmp_path / "config.yml").write_text(text.replace("folds: 5", "folds: 1"), encoding="utf-8")
    with pytest.raises(ValueError, match="folds at least 2"):
        cli.settings(tmp_path)


def test_the_published_files_are_up_to_date(built):
    root, _ = built
    for name in ("reports/summary.json", "reports/fault_log.csv", "reports/handoff.md"):
        assert (root / name).read_text(encoding="utf-8") == (ROOT / name).read_text(encoding="utf-8"), name
