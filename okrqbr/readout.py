"""Build the QBR readout and the newsletter from computed facts.

Everything here is deterministic: the same inputs always produce the same
document. The optional AI step (``ai.py``) only rewrites the *summary* and is
checked against the facts this module produces.
"""
from __future__ import annotations

from collections import Counter
from datetime import date

from .model import Quarter, Workspace
from .status import initiative_hygiene, planning_overdue, rollup

LABEL = {"on_track": "On track", "at_risk": "At risk", "off_track": "Off track",
         "stale": "No recent update", "done": "Done"}


def facts(ws: Workspace, q: Quarter, as_of: date) -> dict:
    """The numbers and lists the summary is allowed to talk about."""
    objs = rollup(ws, q, as_of)
    krs = [k for o in objs for k in o.krs]
    counts = Counter(k.status for k in krs)
    hyg = initiative_hygiene(ws, as_of)
    risks = sorted((k for k in krs if k.status in ("off_track", "at_risk")),
                   key=lambda k: (k.status != "off_track", k.progress - k.expected))
    wins = [k for k in krs if k.status == "done" or (k.status == "on_track" and k.progress >= k.expected)]
    return {
        "quarter": q.name, "as_of": as_of.isoformat(),
        "elapsed_pct": round(q.elapsed(as_of) * 100),
        "objectives": objs, "kr_total": len(krs), "kr_counts": dict(counts),
        "risks": risks, "wins": wins,
        "stale": [k for k in krs if k.status == "stale"],
        "hygiene": hyg, "planning_overdue": planning_overdue(ws, as_of),
    }


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def summary_template(f: dict) -> str:
    c = f["kr_counts"]
    parts = [f"{f['quarter']} is {f['elapsed_pct']}% through. Of {f['kr_total']} key results, "
             f"{c.get('done', 0) + c.get('on_track', 0)} are done or on track, "
             f"{c.get('at_risk', 0)} at risk, {c.get('off_track', 0)} off track, and "
             f"{c.get('stale', 0)} without an update in two weeks."]
    if f["risks"]:
        top = f["risks"][0]
        parts.append(f"The biggest risk is \"{top.kr.description}\" ({top.kr.owner}) at "
                     f"{_pct(top.progress)} against an expected {_pct(top.expected)}.")
    h = f["hygiene"]
    if h.overdue or h.blocked:
        parts.append(f"{len(h.overdue)} initiatives are overdue and {len(h.blocked)} blocked.")
    return " ".join(parts)


def qbr_markdown(f: dict, summary: str) -> str:
    out = [f"# QBR readout: {f['quarter']}", f"_As of {f['as_of']} ({f['elapsed_pct']}% of the quarter elapsed)_", "",
           "## Summary", "", summary, ""]
    out += ["## Objectives", "", "| Team | Objective | Progress | Worst KR status |", "|---|---|---:|---|"]
    for o in f["objectives"]:
        out.append(f"| {o.team} | {o.objective} | {_pct(o.progress)} | {LABEL[o.worst]} |")
    out += ["", "## Key results", "",
            "| KR | Owner | Progress | Expected | Confidence | Status |", "|---|---|---:|---:|---:|---|"]
    for o in f["objectives"]:
        for k in sorted(o.krs, key=lambda k: k.kr.kr_id):
            conf = f"{k.confidence}/10" if k.confidence is not None else "n/a"
            out.append(f"| {k.kr.kr_id}: {k.kr.description} | {k.kr.owner} | {_pct(k.progress)} | "
                       f"{_pct(k.expected)} | {conf} | {LABEL[k.status]} |")
    out += ["", "## Risks and asks", ""]
    if not f["risks"]:
        out.append("No key results at risk.")
    for k in f["risks"]:
        note = k.kr.latest.note if k.kr.latest else ""
        out.append(f"- **{k.kr.description}** ({k.kr.owner}, {LABEL[k.status].lower()}): "
                   f"{_pct(k.progress)} vs {_pct(k.expected)} expected. {note}")
    if f["stale"]:
        out += ["", "Owners to chase for an update: " +
                ", ".join(sorted({f'{k.kr.owner} ({k.kr.kr_id})' for k in f['stale']})) + "."]
    h = f["hygiene"]
    out += ["", "## Initiative hygiene", "",
            f"- Overdue: {len(h.overdue)}" + (" (" + ", ".join(i.key for i in h.overdue) + ")" if h.overdue else ""),
            f"- Blocked: {len(h.blocked)}" + (" (" + ", ".join(i.key for i in h.blocked) + ")" if h.blocked else ""),
            f"- No update in 14+ days: {len(h.stale)}",
            f"- Not linked to any key result: {len(h.unlinked)}" +
            (" (" + ", ".join(i.key for i in h.unlinked) + ")" if h.unlinked else "")]
    if f["planning_overdue"]:
        out += ["", "## Planning calendar: overdue", ""]
        for m in f["planning_overdue"]:
            out.append(f"- {m.team}: {m.milestone} (due {m.due_date})")
    return "\n".join(out) + "\n"


def newsletter_markdown(f: dict) -> str:
    out = [f"# CBP update: {f['quarter']}, week of {f['as_of']}", ""]
    if f["wins"]:
        out += ["**Wins**", ""]
        for k in f["wins"][:5]:
            out.append(f"- {k.kr.description}: {_pct(k.progress)} of the way to target ({k.kr.owner})")
        out.append("")
    if f["risks"]:
        out += ["**Where we need help**", ""]
        for k in f["risks"][:3]:
            out.append(f"- {k.kr.description} ({k.kr.owner})")
        out.append("")
    if f["planning_overdue"]:
        out += ["**Planning reminders**", ""]
        for m in f["planning_overdue"]:
            out.append(f"- {m.team}: {m.milestone} was due {m.due_date}")
    return "\n".join(out).rstrip() + "\n"
