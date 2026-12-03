"""OKR data model, loading, and scoring.

Inputs are flat CSVs so they can come from a spreadsheet or a Jira export:

* objectives.csv    objective_id, team, objective
* key_results.csv   kr_id, objective_id, description, kind, baseline, target, owner
* checkins.csv      kr_id, date, value, confidence, note
* initiatives.csv   key, kr_id, title, status, owner, due_date, updated
* milestones.csv    milestone, team, due_date, done_date   (planning calendar)

``kind`` is ``increase`` (e.g. adoption 20% -> 60%), ``decrease`` (e.g. cycle
time 10d -> 6d) or ``milestone`` (0 -> 1, done or not).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path


def _d(s: str) -> date | None:
    s = (s or "").strip()
    return date.fromisoformat(s) if s else None


def _rows(p: Path) -> list[dict]:
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


@dataclass(frozen=True)
class Quarter:
    name: str
    start: date
    end: date

    def elapsed(self, as_of: date) -> float:
        total = (self.end - self.start).days
        return min(max((as_of - self.start).days / total, 0.0), 1.0)


@dataclass(frozen=True)
class CheckIn:
    kr_id: str
    date: date
    value: float
    confidence: int  # 1-10, the owner's confidence they will hit the target
    note: str


@dataclass
class KeyResult:
    kr_id: str
    objective_id: str
    description: str
    kind: str
    baseline: float
    target: float
    owner: str
    checkins: list[CheckIn] = field(default_factory=list)

    @property
    def latest(self) -> CheckIn | None:
        return max(self.checkins, key=lambda c: c.date) if self.checkins else None

    def progress(self) -> float:
        """0..1 share of the way from baseline to target (clipped)."""
        c = self.latest
        if c is None or self.target == self.baseline:
            return 0.0
        p = (c.value - self.baseline) / (self.target - self.baseline)
        return min(max(p, 0.0), 1.0)


@dataclass(frozen=True)
class Objective:
    objective_id: str
    team: str
    objective: str


@dataclass(frozen=True)
class Initiative:
    key: str
    kr_id: str       # empty = not linked to any KR
    title: str
    status: str      # todo | in_progress | done | blocked
    owner: str
    due_date: date | None
    updated: date


@dataclass(frozen=True)
class Milestone:
    milestone: str
    team: str
    due_date: date
    done_date: date | None


@dataclass
class Workspace:
    objectives: dict[str, Objective]
    krs: dict[str, KeyResult]
    initiatives: list[Initiative]
    milestones: list[Milestone]


def load(d: Path) -> Workspace:
    objectives = {r["objective_id"]: Objective(r["objective_id"], r["team"], r["objective"])
                  for r in _rows(d / "objectives.csv")}
    krs = {r["kr_id"]: KeyResult(r["kr_id"], r["objective_id"], r["description"], r["kind"],
                                 float(r["baseline"]), float(r["target"]), r["owner"])
           for r in _rows(d / "key_results.csv")}
    for r in _rows(d / "checkins.csv"):
        krs[r["kr_id"]].checkins.append(
            CheckIn(r["kr_id"], _d(r["date"]), float(r["value"]), int(r["confidence"]), r["note"]))
    inits = [Initiative(r["key"], r["kr_id"], r["title"], r["status"], r["owner"],
                        _d(r["due_date"]), _d(r["updated"])) for r in _rows(d / "initiatives.csv")]
    ms = []
    if (d / "milestones.csv").exists():
        ms = [Milestone(r["milestone"], r["team"], _d(r["due_date"]), _d(r["done_date"]))
              for r in _rows(d / "milestones.csv")]
    return Workspace(objectives, krs, inits, ms)
