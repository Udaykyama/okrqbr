"""A small synthetic product org so the tool can be demoed. All names are fake."""
from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

from .model import Quarter

QUARTER = Quarter("Q4 2026", date(2026, 10, 1), date(2026, 12, 31))
AS_OF = date(2026, 12, 1)

OBJECTIVES = [
    ("O1", "Content Ops Tools", "Make title setup faster for production teams"),
    ("O2", "Content Ops Tools", "Adopt AI-assisted workflows across the org"),
    ("O3", "Partner Delivery", "Deliver partner assets reliably"),
    ("O4", "Studio Finance Tools", "Close the books faster"),
]

# kr_id, objective, description, kind, baseline, target, owner
KRS = [
    ("KR1", "O1", "Median title setup time (days)", "decrease", 10, 6, "Maya Chen"),
    ("KR2", "O1", "Self-serve setup share", "increase", 20, 60, "Leo Park"),
    ("KR3", "O2", "Teams using the AI drafting assistant", "increase", 2, 12, "Priya Nair"),
    ("KR4", "O2", "Publish AI usage guidelines", "milestone", 0, 1, "Sam Ortiz"),
    ("KR5", "O3", "On-time partner deliveries", "increase", 88, 97, "Ava Rossi"),
    ("KR6", "O3", "Redelivery requests per month", "decrease", 40, 20, "Noah Kim"),
    ("KR7", "O4", "Days to close the month", "decrease", 9, 5, "Grace Liu"),
    ("KR8", "O4", "Migrate reconciliation to the new ledger", "milestone", 0, 1, "Omar Haddad"),
]

# kr_id, days before AS_OF, value, confidence, note
CHECKINS = [
    ("KR1", 40, 9.2, 7, ""), ("KR1", 5, 7.4, 8, "New intake form shipped."),
    ("KR2", 33, 27, 6, ""), ("KR2", 4, 38, 5, "Legal review of templates is slower than planned."),
    ("KR3", 30, 4, 7, ""), ("KR3", 3, 10, 8, "Two more teams onboarding next week."),
    ("KR4", 25, 0, 6, ""), ("KR4", 6, 1, 9, "Published and announced at the all-hands."),
    ("KR5", 35, 90, 6, ""), ("KR5", 7, 91, 3, "Encoding vendor capacity cut in November; need budget for a second vendor."),
    ("KR6", 28, 36, 6, "Root-cause review in progress."),  # stale: last update 28 days ago
    ("KR7", 31, 8, 7, ""), ("KR7", 2, 6.5, 7, "Automated accruals live."),
    ("KR8", 20, 0, 5, ""), ("KR8", 1, 0, 4, "Data mapping blocked on finance systems team."),
]

# key, kr_id, title, status, owner, due (days from AS_OF), updated (days before AS_OF)
INITIATIVES = [
    ("CBP-101", "KR1", "Intake form v2", "done", "Maya Chen", -20, 18),
    ("CBP-102", "KR1", "Auto-populate rights metadata", "in_progress", "Maya Chen", 14, 3),
    ("CBP-110", "KR2", "Self-serve templates", "in_progress", "Leo Park", -5, 4),
    ("CBP-120", "KR3", "AI assistant onboarding kit", "done", "Priya Nair", -10, 9),
    ("CBP-121", "KR3", "Office hours for adopting teams", "in_progress", "Priya Nair", 20, 2),
    ("CBP-130", "KR5", "Second encoding vendor RFP", "blocked", "Ava Rossi", 10, 6),
    ("CBP-140", "KR6", "Redelivery root-cause dashboard", "in_progress", "Noah Kim", -12, 30),
    ("CBP-150", "KR8", "Ledger data mapping", "blocked", "Omar Haddad", 5, 1),
    ("CBP-160", "", "Refresh team wiki", "in_progress", "Leo Park", 30, 25),
]

MILESTONES = [
    ("2027 planning template sent to teams", "All", -45, -46),
    ("Team draft OKRs due", "Content Ops Tools", -15, -16),
    ("Team draft OKRs due", "Partner Delivery", -15, None),
    ("Team draft OKRs due", "Studio Finance Tools", -15, -14),
    ("Headcount asks due", "All", -3, None),
    ("Leadership offsite pre-read", "All", 10, None),
]


def _write(p: Path, header, rows):
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def generate(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d = lambda n: (AS_OF + timedelta(days=n)).isoformat() if n is not None else ""
    _write(out / "objectives.csv", ["objective_id", "team", "objective"], OBJECTIVES)
    _write(out / "key_results.csv",
           ["kr_id", "objective_id", "description", "kind", "baseline", "target", "owner"], KRS)
    _write(out / "checkins.csv", ["kr_id", "date", "value", "confidence", "note"],
           [[k, d(-ago), v, c, n] for k, ago, v, c, n in CHECKINS])
    _write(out / "initiatives.csv", ["key", "kr_id", "title", "status", "owner", "due_date", "updated"],
           [[k, kr, t, s, o, d(due), d(-up)] for k, kr, t, s, o, due, up in INITIATIVES])
    _write(out / "milestones.csv", ["milestone", "team", "due_date", "done_date"],
           [[m, t, d(due), d(done)] for m, t, due, done in MILESTONES])
