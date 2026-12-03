# okrqbr

OKR tracking for a product organization that turns check-ins, a Jira-style initiative export and a planning calendar into three things a program manager produces every quarter:

1. **A QBR readout**: objective rollup, key-result status, risks and asks, initiative hygiene, and overdue planning milestones. See [`sample_qbr.md`](sample_qbr.md).
2. **A newsletter draft** with wins, where teams need help, and planning reminders. See [`sample_newsletter.md`](sample_newsletter.md).
3. **An optional AI-written summary** (Claude) that is **fact-checked against the data** before it goes into the readout.

Standard library only, plus `anthropic` if you want the AI summary. 20 pytest tests.

## Quick start

```bash
python -m okrqbr sample --out sample_data     # synthetic org (all names fake)
python -m okrqbr status                        # one line per key result
python -m okrqbr qbr --out qbr.md
python -m okrqbr newsletter --out newsletter.md
pip install pytest && python -m pytest

# Optional AI summary (needs `ant auth login` or ANTHROPIC_API_KEY)
pip install anthropic
python -m okrqbr qbr --ai --out qbr.md
```

## Inputs

| File | Columns | Usual source |
|---|---|---|
| `objectives.csv` | objective_id, team, objective | planning doc |
| `key_results.csv` | kr_id, objective_id, description, kind (increase/decrease/milestone), baseline, target, owner | planning doc |
| `checkins.csv` | kr_id, date, value, confidence (1-10), note | weekly owner check-ins (form or sheet) |
| `initiatives.csv` | key, kr_id, title, status, owner, due_date, updated | Jira / Asana export |
| `milestones.csv` | milestone, team, due_date, done_date | annual / quarterly planning calendar |

## How status is decided

The rules are simple on purpose. In a QBR, someone always asks "why is this red?", and the answer has to fit in one sentence.

- **Progress** = how far the latest value has moved from baseline toward target, clipped to 0-100%. The same formula works for "decrease" KRs (cycle time from 10 days to 6 days).
- **Expected** = share of the quarter elapsed.
- **No recent update** if the last check-in is more than 14 days old. This is checked first, because an old number says nothing about today.
- **On track**: within 10 points of expected and owner confidence at least 7/10.
- **Off track**: more than 25 points behind, or confidence 3/10 or lower.
- **At risk**: everything in between.
- **Milestone KRs** (done or not done) use confidence only, since "33% of a launch" means nothing.

Confidence is part of the rule because progress alone lags. An owner who knows their vendor just cut capacity (KR5 in the sample) can flag the risk before the metric moves.

**Initiative hygiene** flags open work that is overdue, blocked, not updated in 14 days, or **not linked to any key result**. That last one is the operating-model check: work that can't say which outcome it serves.

## The AI summary and its fact check (`okrqbr/ai.py`)

Claude (`claude-opus-5-5`) gets a JSON payload of facts. Percentages are pre-computed as whole numbers so the model has no arithmetic to do. It writes the 3-5 sentence summary at the top of the readout.

An executive summary with one wrong number is worse than none, so the draft is used only if it passes a **grounding check**:

- every number in the text must appear in the facts payload, and
- every capitalised "First Last" name must be a real KR owner or appear in the facts.

If the check fails, the readout falls back to the deterministic template summary, and the CLI prints which numbers or names it couldn't trace. The deterministic template is held to the same check in the tests.

The AI step was **not** run while building this (no API credentials in the build environment). The request shape and the grounding check are covered by tests with a fake client.

Limits: the grounding check catches invented numbers and names. It doesn't catch a real number attached to the wrong claim ("KR3 is at 33%" when 33% belongs to KR5). That would need claim-level checking, a natural next step.

## Sample output (synthetic org, as of 2026-12-01, 67% through Q4)

- 4 objectives across 3 teams, 8 key results: 1 done, 3 on track, 2 at risk, 1 off track, 1 without a recent update.
- The top risk surfaced automatically: on-time partner deliveries at 33% vs 67% expected, with owner confidence 3/10 and the ask (budget for a second encoding vendor) taken from the check-in note.
- Hygiene: 2 overdue initiatives, 2 blocked, 1 not linked to any key result. 2 planning milestones overdue.

## Layout

```
okrqbr/
  model.py    data classes, CSV loading, progress
  status.py   KR status rules, objective rollup, initiative hygiene, planning calendar
  readout.py  facts, QBR markdown, newsletter markdown
  ai.py       Claude summary + grounding check
  sample.py   synthetic org
  cli.py      commands
tests/        20 tests
```

All data in this repo is synthetic.
