from datetime import date
from types import SimpleNamespace

import pytest

from okrqbr.ai import check_grounding, draft_summary, facts_payload
from okrqbr.cli import main
from okrqbr.model import CheckIn, Initiative, KeyResult, Milestone, Objective, Quarter, Workspace, load
from okrqbr.readout import facts, qbr_markdown, summary_template
from okrqbr.sample import AS_OF, QUARTER, generate
from okrqbr.status import initiative_hygiene, kr_status, planning_overdue

Q = Quarter("Q", date(2026, 1, 1), date(2026, 4, 1))   # 90 days
MID = date(2026, 2, 15)                                 # 45 days -> 50% elapsed


def kr(kind="increase", base=0, target=100, value=None, conf=8, ago=1, kid="K"):
    k = KeyResult(kid, "O", "desc", kind, base, target, "Ann Lee")
    if value is not None:
        k.checkins.append(CheckIn(kid, date.fromordinal(MID.toordinal() - ago), value, conf, ""))
    return k


# ------------------------------------------------------------------ progress

def test_progress_increase_decrease_and_clip():
    assert kr(value=25).progress() == pytest.approx(0.25)
    assert kr("decrease", 10, 6, value=8).progress() == pytest.approx(0.5)
    assert kr(value=150).progress() == 1.0
    assert kr(value=-5).progress() == 0.0
    assert kr().progress() == 0.0


def test_latest_checkin_wins():
    k = kr(value=10, ago=20)
    k.checkins.append(CheckIn("K", MID, 40, 8, ""))
    assert k.progress() == pytest.approx(0.4)


# -------------------------------------------------------------------- status

@pytest.mark.parametrize("value,conf,ago,expected", [
    (45, 8, 1, "on_track"),     # 5 pts behind, confident
    (35, 8, 1, "at_risk"),      # 15 pts behind
    (20, 8, 1, "off_track"),    # 30 pts behind
    (50, 3, 1, "off_track"),    # on pace but owner has no confidence
    (50, 5, 1, "at_risk"),      # on pace, middling confidence
    (100, 2, 1, "done"),
    (50, 9, 20, "stale"),       # last update 20 days ago
])
def test_kr_status_rules(value, conf, ago, expected):
    assert kr_status(kr(value=value, conf=conf, ago=ago), Q, MID).status == expected


def test_no_checkins_is_stale():
    assert kr_status(kr(), Q, MID).status == "stale"


def test_milestone_uses_confidence_not_calendar():
    assert kr_status(kr("milestone", 0, 1, value=0, conf=8), Q, MID).status == "on_track"
    assert kr_status(kr("milestone", 0, 1, value=0, conf=2), Q, MID).status == "off_track"
    assert kr_status(kr("milestone", 0, 1, value=1, conf=2), Q, MID).status == "done"


def test_quarter_elapsed_is_clipped():
    assert Q.elapsed(date(2025, 12, 1)) == 0.0
    assert Q.elapsed(MID) == pytest.approx(0.5)
    assert Q.elapsed(date(2026, 6, 1)) == 1.0


# ------------------------------------------------------------------ hygiene

def test_initiative_hygiene_and_planning():
    k = kr(value=50)
    ws = Workspace(
        {"O": Objective("O", "T", "obj")}, {"K": k},
        [Initiative("A", "K", "late", "in_progress", "x", date(2026, 2, 1), MID),
         Initiative("B", "K", "done late", "done", "x", date(2026, 2, 1), date(2026, 1, 1)),
         Initiative("C", "", "orphan", "todo", "x", None, MID),
         Initiative("D", "NOPE", "bad link", "blocked", "x", None, date(2026, 1, 2))],
        [Milestone("drafts", "T", date(2026, 2, 1), None),
         Milestone("template", "T", date(2026, 1, 15), date(2026, 1, 14))])
    h = initiative_hygiene(ws, MID)
    assert [i.key for i in h.overdue] == ["A"]          # done work is never overdue
    assert {i.key for i in h.unlinked} == {"C", "D"}     # empty or dangling KR link
    assert [i.key for i in h.blocked] == ["D"]
    assert [i.key for i in h.stale] == ["D"]
    assert [m.milestone for m in planning_overdue(ws, MID)] == ["drafts"]


# --------------------------------------------------------------- grounding

PAYLOAD = {"quarter": "Q4 2026", "elapsed_pct": 67, "key_results_total": 8,
           "risks": [{"owner": "Ava Rossi", "progress_pct": 33, "expected_pct": 67}]}
OWNERS = {"Ava Rossi"}


def test_grounding_accepts_traceable_numbers_and_names():
    text = "Q4 2026 is 67% through. Ava Rossi's KR is at 33% of 8 key results."
    assert check_grounding(text, PAYLOAD, OWNERS).ok


def test_grounding_rejects_invented_number():
    g = check_grounding("We are 70% through Q4 2026.", PAYLOAD, OWNERS)
    assert not g.ok and g.unknown_numbers == ["70"]


def test_grounding_rejects_invented_person():
    g = check_grounding("Mark Stone owns the risk.", PAYLOAD, OWNERS)
    assert not g.ok and g.unknown_owners == ["Mark Stone"]


def test_draft_summary_uses_messages_api():
    calls = []

    def create(**kw):
        calls.append(kw)
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=" Summary. ")])
    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    assert draft_summary(client, PAYLOAD) == "Summary."
    assert calls[0]["model"] == "claude-opus-5-5"
    assert "Facts (JSON)" in calls[0]["messages"][0]["content"]


# ------------------------------------------------------------ end to end

@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    d = tmp_path_factory.mktemp("okr")
    generate(d)
    return d


def test_sample_statuses(sample):
    ws = load(sample)
    f = facts(ws, QUARTER, AS_OF)
    by = {k.kr.kr_id: k.status for o in f["objectives"] for k in o.krs}
    assert by == {"KR1": "on_track", "KR2": "at_risk", "KR3": "on_track", "KR4": "done",
                  "KR5": "off_track", "KR6": "stale", "KR7": "on_track", "KR8": "at_risk"}
    assert f["risks"][0].kr.kr_id == "KR5"          # off track sorts first


def test_template_summary_is_grounded(sample):
    ws = load(sample)
    f = facts(ws, QUARTER, AS_OF)
    payload = facts_payload(f)
    # The deterministic summary must itself pass the check the AI draft faces.
    assert check_grounding(summary_template(f), payload, {k.owner for k in ws.krs.values()}).ok


def test_cli_outputs(sample, tmp_path):
    for cmd in ("qbr", "newsletter", "status"):
        out = tmp_path / f"{cmd}.md"
        assert main([cmd, "--data", str(sample), "--out", str(out)]) == 0
        assert out.read_text()
    assert "Risks and asks" in (tmp_path / "qbr.md").read_text()
