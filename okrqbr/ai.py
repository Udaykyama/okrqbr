"""Optional: have Claude write the QBR summary paragraph, then check it.

An executive summary with a wrong number in it is worse than no summary, so
the AI draft is only used if it passes a grounding check:

* every number in the draft (12, 40%, 3.5) must be one of the numbers in the
  facts given to the model, and
* every person named as an owner must be a real owner.

If the check fails, the readout uses the deterministic template summary and
the CLI prints which numbers or names could not be traced back to the facts.

Needs ``pip install anthropic`` and credentials (``ant auth login`` or
ANTHROPIC_API_KEY). The client is passed in so tests use a fake.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

MODEL = "claude-opus-5-5"

SYSTEM = """You write the summary paragraph at the top of a quarterly business review.
Use only the facts provided. Do not compute new numbers, round differently, or estimate.
Three to five sentences, plain language, no bullet points. Lead with the overall picture,
then the most important risk and what is being asked of leadership, then one win."""

NUM = re.compile(r"\d+(?:\.\d+)?")


def facts_payload(f: dict) -> dict:
    """The JSON the model sees. Percentages are pre-computed as integers so the
    model has no reason to do arithmetic."""
    def kr(k):
        return {"kr": k.kr.description, "owner": k.kr.owner, "status": k.status,
                "progress_pct": round(k.progress * 100), "expected_pct": round(k.expected * 100),
                "confidence": k.confidence,
                "note": k.kr.latest.note if k.kr.latest else ""}
    h = f["hygiene"]
    return {
        "quarter": f["quarter"], "elapsed_pct": f["elapsed_pct"],
        "key_results_total": f["kr_total"], "status_counts": f["kr_counts"],
        "risks": [kr(k) for k in f["risks"]],
        "wins": [kr(k) for k in f["wins"]],
        "initiatives_overdue": len(h.overdue), "initiatives_blocked": len(h.blocked),
    }


def _numbers(obj) -> set[str]:
    found: set[str] = set()
    if isinstance(obj, dict):
        for v in obj.values():
            found |= _numbers(v)
    elif isinstance(obj, list):
        for v in obj:
            found |= _numbers(v)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        found.add(_norm(str(obj)))
    elif isinstance(obj, str):
        found |= {_norm(n) for n in NUM.findall(obj)}
    return found


def _norm(n: str) -> str:
    return str(float(n)).rstrip("0").rstrip(".")


@dataclass
class Grounding:
    ok: bool
    unknown_numbers: list[str]
    unknown_owners: list[str]


def check_grounding(text: str, payload: dict, owners: set[str]) -> Grounding:
    allowed = _numbers(payload)
    # Small counting words like "one win" are fine; digits are what we check.
    unknown = sorted({n for n in (_norm(x) for x in NUM.findall(text)) if n not in allowed})
    # Owner names look like "First Last" in this data set; flag capitalised
    # two-word names that are not owners and not words from the facts.
    fact_text = json.dumps(payload)
    names = set(re.findall(r"\b([A-Z][a-z]+ [A-Z][a-z]+)\b", text))
    bad_names = sorted(n for n in names if n not in owners and n not in fact_text)
    return Grounding(not unknown and not bad_names, unknown, bad_names)


def draft_summary(client, payload: dict) -> str:
    resp = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=SYSTEM,
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": "Facts (JSON):\n" + json.dumps(payload, indent=2)}],
    )
    if resp.stop_reason == "refusal":
        return ""
    return "".join(b.text for b in resp.content if b.type == "text").strip()
