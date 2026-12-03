"""Command line entry point.

    python -m okrqbr sample --out sample_data
    python -m okrqbr qbr --data sample_data [--ai] [--out qbr.md]
    python -m okrqbr newsletter --data sample_data [--out newsletter.md]
    python -m okrqbr status --data sample_data        # one line per KR
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .ai import check_grounding, draft_summary, facts_payload
from .model import Quarter, load
from .readout import LABEL, facts, newsletter_markdown, qbr_markdown, summary_template
from .sample import AS_OF, QUARTER, generate


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="okrqbr", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--out", type=Path, default=Path("sample_data"))
    for name in ("qbr", "newsletter", "status"):
        c = sub.add_parser(name)
        c.add_argument("--data", type=Path, default=Path("sample_data"))
        c.add_argument("--as-of", type=date.fromisoformat, default=AS_OF)
        c.add_argument("--quarter", default=QUARTER.name)
        c.add_argument("--start", type=date.fromisoformat, default=QUARTER.start)
        c.add_argument("--end", type=date.fromisoformat, default=QUARTER.end)
        c.add_argument("--out", type=Path)
        if name == "qbr":
            c.add_argument("--ai", action="store_true", help="draft the summary with Claude")
    a = p.parse_args(argv)

    if a.cmd == "sample":
        generate(a.out)
        print(f"wrote {a.out}/")
        return 0

    ws = load(a.data)
    q = Quarter(a.quarter, a.start, a.end)
    f = facts(ws, q, a.as_of)

    if a.cmd == "status":
        lines = [f"{k.kr.kr_id:5} {LABEL[k.status]:17} {k.progress:4.0%} (exp {k.expected:.0%})  {k.kr.description}"
                 for o in f["objectives"] for k in o.krs]
        text = "\n".join(lines) + "\n"
    elif a.cmd == "newsletter":
        text = newsletter_markdown(f)
    else:
        summary = summary_template(f)
        if a.ai:
            import anthropic
            payload = facts_payload(f)
            draft = draft_summary(anthropic.Anthropic(), payload)
            g = check_grounding(draft, payload, {k.owner for k in ws.krs.values()})
            if draft and g.ok:
                summary = draft
                print("AI summary passed the grounding check.", file=sys.stderr)
            else:
                print("AI summary rejected; using the template. Untraceable numbers: "
                      f"{g.unknown_numbers or 'none'}; names: {g.unknown_owners or 'none'}",
                      file=sys.stderr)
        text = qbr_markdown(f, summary)

    if a.out:
        a.out.write_text(text)
        print(f"wrote {a.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
