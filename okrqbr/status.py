"""Status rules. Kept deliberately simple and visible, because a status
nobody can explain is a status nobody trusts in a QBR.

Key result status:

* ``stale``     no check-in for ``stale_days`` (default 14). Checked first:
                an old number says nothing about today.
* ``done``      progress >= 100%.
* ``on_track``  progress is within 10 points of where the calendar says it
                should be (``elapsed`` share of the quarter) *and* the owner's
                confidence is 7/10 or higher.
* ``off_track`` progress is more than 25 points behind the calendar, or
                confidence is 3/10 or lower.
* ``at_risk``   everything in between.

Milestone KRs jump from 0 to 1, so "behind the calendar" means nothing for
them; they use confidence only until done.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date

from .model import Initiative, KeyResult, Quarter, Workspace

ORDER = ["off_track", "at_risk", "stale", "on_track", "done"]


@dataclass
class KRStatus:
    kr: KeyResult
    status: str
    progress: float
    expected: float
    confidence: int | None
    days_since_checkin: int | None


def kr_status(kr: KeyResult, q: Quarter, as_of: date, stale_days: int = 14) -> KRStatus:
    expected = q.elapsed(as_of)
    c = kr.latest
    p = kr.progress()
    if c is None or (as_of - c.date).days > stale_days:
        return KRStatus(kr, "stale", p, expected, c.confidence if c else None,
                        (as_of - c.date).days if c else None)
    days = (as_of - c.date).days
    if p >= 1.0:
        status = "done"
    elif kr.kind == "milestone":
        status = ("on_track" if c.confidence >= 7 else
                  "off_track" if c.confidence <= 3 else "at_risk")
    else:
        gap = expected - p
        if gap > 0.25 or c.confidence <= 3:
            status = "off_track"
        elif gap <= 0.10 and c.confidence >= 7:
            status = "on_track"
        else:
            status = "at_risk"
    return KRStatus(kr, status, p, expected, c.confidence, days)


@dataclass
class ObjectiveStatus:
    objective_id: str
    team: str
    objective: str
    progress: float          # mean KR progress
    krs: list[KRStatus]

    @property
    def worst(self) -> str:
        return min((k.status for k in self.krs), key=ORDER.index) if self.krs else "stale"


def rollup(ws: Workspace, q: Quarter, as_of: date) -> list[ObjectiveStatus]:
    out = []
    for o in ws.objectives.values():
        ks = [kr_status(k, q, as_of) for k in ws.krs.values() if k.objective_id == o.objective_id]
        prog = statistics.fmean(k.progress for k in ks) if ks else 0.0
        out.append(ObjectiveStatus(o.objective_id, o.team, o.objective, prog, ks))
    return sorted(out, key=lambda s: (s.team, s.objective_id))


@dataclass
class Hygiene:
    overdue: list[Initiative]
    stale: list[Initiative]
    unlinked: list[Initiative]   # not tied to any KR: work with no stated "why"
    blocked: list[Initiative]


def initiative_hygiene(ws: Workspace, as_of: date, stale_days: int = 14) -> Hygiene:
    open_ = [i for i in ws.initiatives if i.status != "done"]
    return Hygiene(
        overdue=[i for i in open_ if i.due_date and i.due_date < as_of],
        stale=[i for i in open_ if (as_of - i.updated).days > stale_days],
        unlinked=[i for i in ws.initiatives if not i.kr_id or i.kr_id not in ws.krs],
        blocked=[i for i in open_ if i.status == "blocked"],
    )


def planning_overdue(ws: Workspace, as_of: date):
    """Planning-calendar milestones past due and not done, oldest first."""
    return sorted((m for m in ws.milestones if m.done_date is None and m.due_date < as_of),
                  key=lambda m: m.due_date)
