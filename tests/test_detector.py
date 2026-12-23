import numpy as np
import pytest

from glasscolumn import detector, study

FLOOR = np.array([0.1, 0.1, 0.1])


def flat(n=300, seed=0):
    rng = np.random.default_rng(seed)
    return 50 + rng.normal(0, 0.05, (n, 3)), np.full((n, 3), 0.05)


def test_a_change_never_uses_the_future():
    value, moved = flat()
    whole = detector.changes(value, moved, FLOOR, 3, 30)
    later = value.copy()
    later[200:] += 40
    np.testing.assert_allclose(detector.changes(later, moved, FLOOR, 3, 30)[:200], whole[:200], atol=1e-9)
    np.testing.assert_allclose(detector.changes(value[:150], moved[:150], FLOOR, 3, 30), whole[:150], atol=1e-9)


def test_a_jump_is_measured_at_its_true_size():
    value, moved = np.full((200, 3), 50.0), np.full((200, 3), 0.05)
    value[100:, 0] += 5
    got = detector.changes(value, moved, FLOOR, 3, 30)
    assert got[102, 0] == pytest.approx(5 - 0.05)
    assert got[99, 0] == got[102, 1] == 0


def test_identical_readings_do_not_look_like_a_noise_jump():
    value, moved = np.full((200, 3), 50.0), np.zeros((200, 3))
    moved[150:] = 0.02
    noise = detector.changes(value, moved, FLOOR, 3, 30)[:, 3:]
    assert np.abs(noise).max() < 0.2


def test_one_odd_sign_alone_does_not_raise_the_score():
    sized = np.array([[9.0, 0.1, 0.2], [9.0, -8.0, 0.2]])
    assert detector.score(sized, 2).tolist() == [0.2, 8.0]


def test_an_alarm_needs_the_hold_and_respects_the_warm_up():
    s = np.array([9, 9, 9, 9, 0, 9, 9, 0, 9, 9, 9, 9.0])
    assert detector.spans(detector.alarms(s, 1, 3, 0)) == [(2, 4), (10, 12)]
    assert detector.spans(detector.alarms(s, 1, 3, 4)) == [(10, 12)]


def run_with(label):
    return {"label": np.array(label)}


def test_judging_counts_catches_misses_and_false_alarms():
    label = [0] * 20 + [1] * 2 + [2] * 10 + [3] * 5 + [0] * 23
    alarm = np.zeros(60, bool)
    alarm[5:7] = True
    alarm[24:30] = True
    alarm[50:52] = True
    got = study.judge(run_with(label), alarm, 2)
    assert got["hits"] == {22: 2}
    assert got["false"] == 1 and got["clean"] == 18
    assert got["false_after"] == 1 and got["after"] == 23


def test_an_alarm_already_on_when_the_fault_begins_is_a_miss():
    alarm = np.zeros(40, bool)
    alarm[10:35] = True
    assert study.judge(run_with([0] * 20 + [2] * 20), alarm, 2)["hits"] == {20: None}


def test_an_alarm_in_the_hidden_phase_counts_as_no_wait():
    alarm = np.zeros(40, bool)
    alarm[19:25] = True
    assert study.judge(run_with([0] * 18 + [1] * 4 + [2] * 18), alarm, 2)["hits"] == {22: 0}


def test_luck_grows_with_the_alarm_rate():
    f = [{"start": 0, "end": 60}] * 10
    assert study.by_luck(f, 0, 10) == 0
    assert study.by_luck(f, 1, 10) < study.by_luck(f, 5, 10) < 10


def test_a_new_file_is_checked_before_use():
    row = {"Time": "10:00:00", "A": "1", "B": "2"}
    assert study.ticks([row] * 25, ["A", "B"], 10)["value"].shape == (2, 2)
    with pytest.raises(ValueError, match="no column C"):
        study.ticks([row] * 25, ["A", "C"], 10)
    with pytest.raises(ValueError, match="empty or non-numeric"):
        study.ticks([row] * 24 + [{**row, "B": ""}], ["A", "B"], 10)
    with pytest.raises(ValueError, match="empty or non-numeric"):
        study.ticks([row] * 24 + [{**row, "B": "nan"}], ["A", "B"], 10)
    with pytest.raises(ValueError, match="too short"):
        study.ticks([row], ["A", "B"], 10)
