import pytest

import gate
import gate_events

W = H = 1000
A = (300, 100, 700, 900)        # a person well inside the frame (32% of it)
B = (50, 100, 450, 900)         # a different person: barely overlaps A
CUT_OFF = (300, 300, 700, 1000)  # box touches the bottom edge: the feet are not visible


def person(box, ok=True, missing=None):
    return {"box": box, "ok": ok, "missing": [] if ok else (missing or ["goggles 0/1"])}


@pytest.fixture(autouse=True)
def fresh_gate():
    gate.state.update(mode="IDLE", until=0.0, last_box=None, started=0.0, reason="", last_missing=None, last_issue="")
    gate.state["history"].clear()
    yield


def run(people_list, t):
    return gate.update(people_list, W, H, t)


def feed(box, n, t0=0.0, ok=True):
    out = None
    for i in range(n):
        out = run([person(box, ok)], t0 + i)
    return out


def test_grants_after_a_full_window_of_compliant_checks():
    for i in range(gate.WINDOW - 1):
        assert run([person(A)], i)[0] == "CHECKING"
    mode, reason, missing, n = run([person(A)], 10)
    assert (mode, reason, n) == ("GRANTED", "", 1)


def test_does_not_grant_when_mostly_missing_items():
    mode = feed(A, gate.WINDOW * 2, ok=False)[0]
    assert mode == "CHECKING"


def test_two_people_block_with_reason_and_never_pass():
    for i in range(gate.WINDOW * 2):
        mode, reason, missing, n = run([person(A), person(B)], i)
        assert (mode, reason, n) == ("CHECKING", gate.REASON_MULTIPLE, 2)


def test_distant_person_is_ignored():
    far = (10, 10, 110, 300)           # small box: not close enough to be checked
    mode, reason, _, n = run([person(A), person(far)], 0)
    assert (mode, reason, n) == ("CHECKING", "", 1)


def test_cut_off_person_blocks_but_still_reports_missing_items():
    mode, reason, missing, n = run([person(CUT_OFF, ok=False, missing=["shoes 0/2"])], 0)
    assert (mode, reason, missing, n) == ("CHECKING", gate.REASON_PARTIAL, ["shoes 0/2"], 1)
    assert feed(CUT_OFF, gate.WINDOW * 2)[0] == "CHECKING"


def test_full_body_check_needs_a_tall_enough_box():
    squat = (300, 600, 800, 900)       # inside the frame, but wider than tall
    assert not gate.is_full_body(squat, W, H)
    assert gate.is_full_body(A, W, H)


def test_new_person_does_not_inherit_the_previous_persons_results():
    feed(A, gate.WINDOW - 1)                       # A is one check away from a grant
    mode = run([person(B)], 20)[0]                 # B steps in instead
    assert mode == "CHECKING"                      # would be GRANTED if A's results were inherited
    assert len(gate.state["history"]) == 1
    assert feed(B, gate.WINDOW - 1, t0=21)[0] == "GRANTED"


def test_same_person_walking_keeps_their_results():
    feed(A, gate.WINDOW - 1)
    nudged = (A[0] + 20, A[1], A[2] + 20, A[3])
    assert run([person(nudged)], 30)[0] == "GRANTED"


def test_leaving_resets_the_check():
    feed(A, 5)
    assert run([], 10)[0] == "IDLE"
    assert len(gate.state["history"]) == 0


def test_pass_result_clears_after_hold_seconds():
    feed(A, gate.WINDOW)
    t = gate.state["until"]
    assert run([], t - 0.1)[0] == "GRANTED"
    assert run([], t + 0.1)[0] == "IDLE"


def test_pass_stays_and_clearing_is_retried_if_it_fails(monkeypatch):
    feed(A, gate.WINDOW)
    t = gate.state["until"]
    monkeypatch.setattr(gate, "clear_pass", lambda: False)
    assert run([], t + 1)[0] == "GRANTED"
    assert gate.state["until"] > t + 1             # retry scheduled
    monkeypatch.setattr(gate, "clear_pass", lambda: True)
    assert run([], gate.state["until"] + 0.1)[0] == "IDLE"


def test_no_pass_if_signal_pass_fails(monkeypatch):
    monkeypatch.setattr(gate, "signal_pass", lambda: False)
    assert feed(A, gate.WINDOW * 2)[0] == "CHECKING"


# ---------- events sent to the server ----------
@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(gate_events.uplink, "put", lambda channel, kind, data: out.append((kind, data)))
    gate_events.state.update(mode="IDLE", session=None, started=0.0, last_issue=[])
    return out


def test_events_for_a_passed_check(sent):
    gate_events.track("CHECKING", "", ["goggles 0/1"], 1)
    gate_events.track("CHECKING", "", ["goggles 0/1"], 1)
    gate_events.track("GRANTED", "", ["goggles 0/1"], 1)
    gate_events.track("GRANTED", "", [], 0)
    gate_events.track("IDLE", "", [], 0)
    kinds = [k for k, _ in sent]
    assert kinds == ["check_started", "access_granted"]
    granted = sent[1][1]
    assert granted["missing_at_grant"] == ["goggles 0/1"] and granted["session"] == sent[0][1]["session"]


def test_events_for_an_abandoned_check_keep_the_last_issue(sent):
    gate_events.track("CHECKING", gate.REASON_MULTIPLE, [], 2)
    gate_events.track("CHECKING", "", ["gloves 1/2"], 1)
    gate_events.track("IDLE", "", [], 0)
    assert [k for k, _ in sent] == ["check_started", "check_abandoned"]
    assert sent[1][1]["last_issue"] == ["gloves 1/2"]
