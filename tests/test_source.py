import csv
import zipfile

import pytest

from glasscolumn import source

NOTE = """anomalies:
  - class: ConfirmedAnomaly
    id: X1
    hasBeginning: ['10:01:00', '10:03:00']
    hasEnd: ['10:01:30', '10:03:30']
    Perturbation: Turn off of heater (H701)
    PerturbationMode: {label: Reduced main heat input to reboiler vessel (V001)}
  - class: ConfirmedAnomaly
    id: X1
    hasBeginning: ['10:01:00', '10:03:00']
    hasEnd: ['10:01:30', '10:03:30']
    Perturbation: Turn off of heater (H701)
    PerturbationMode: {label: Reduced main heat input to reboiler vessel (V001)}
"""


@pytest.mark.parametrize(("cause", "effect", "want"), [
    ("Turn off of heater (H701)", "Reduced main heat input to reboiler vessel (V001)", "less_heat"),
    ("Increase of heater (H701) power by 25 % to 297.5 W", "Reduced main heat input to reboiler vessel (V001)", "more_heat"),
    ("Injection of nitrogen", "Leaking into system (inert gas ingress)", "gas"),
    ("Superimposition of noise", "Compromised sensor output (noise)", "sensor"),
    ("Turn off of reflux pump (P701)", "Decreased reflux ratio", "reflux"),
    (None, None, "unknown"),
])
def test_causes_are_grouped(cause, effect, want):
    assert source.family(cause, effect) == want


def test_repeated_notes_are_merged_and_every_start_is_kept():
    rows = source.incidents(NOTE, "a/b/c")
    assert [(r["start"], r["end"], r["family"]) for r in rows] == [("10:01:00", "10:01:30", "less_heat"), ("10:03:00", "10:03:30", "less_heat")]


def test_a_run_without_faults_has_no_incidents():
    assert source.incidents("anomalies:\n  - class: None\n", "r") == []


def test_unpacking_refuses_to_write_outside_the_folder(tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("x/Operation/../../../evil.csv", "1")
    (tmp_path / "in").mkdir()
    with pytest.raises(ValueError, match="unsafe name"):
        source.unpack(bad, tmp_path / "in")


def archives(folder, labels):
    run = "mix/operating_point_001/test_anormal_experiment_001"
    with zipfile.ZipFile(folder / "00_labels.zip", "w") as z:
        z.writestr(f"00/Operation/{run}.csv", "Time,Label (anomaly)\n" + "".join(f"10:00:{i:02d},{x}\n" for i, x in enumerate(labels)))
        z.writestr(f"00/Operation/{run}.yaml", NOTE)
    with zipfile.ZipFile(folder / "01_sensors.zip", "w") as z:
        z.writestr(f"01/Operation/{run}.csv", "Time,T703,PY23\n" + "".join(f"10:00:{i:02d},{i},500\n" for i in range(20)))
        z.writestr(f"01/Startup/{run}.csv", "Time,T703,PY23\n09:00:00,1,1\n")


def test_preparing_averages_ten_seconds_and_keeps_only_the_running_phase(tmp_path):
    import duckdb

    archives(tmp_path, [0] * 15 + [2] * 5)
    got = source.prepare(tmp_path, tmp_path / "data", ["T703", "PY23"], 10)
    assert got == {"runs": 1, "seconds": 20, "incidents": 1}
    rows = duckdb.sql(f"select tick, label, T703, PY23_moved from '{(tmp_path / 'data' / 'readings.parquet').as_posix()}' order by tick").fetchall()
    assert rows == [(0, 0, 4.5, 0.0), (1, 2, 14.5, 0.0)]
    with (tmp_path / "data" / "runs.csv").open(encoding="utf-8") as f:
        assert next(csv.DictReader(f))["fault_seconds"] == "5"


def test_missing_labels_stop_the_build(tmp_path):
    archives(tmp_path, [0] * 12)
    with pytest.raises(ValueError, match="seconds without a label"):
        source.prepare(tmp_path, tmp_path / "data", ["T703", "PY23"], 10)
