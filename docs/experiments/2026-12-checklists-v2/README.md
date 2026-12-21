# Experiment: checklists v2: a growth item that measures speed, plus full traces

**Date:** Dec 21, 2026 · **Data:** the same 20-day mock run as v1 (Nov 1–20, 19,860 posts)
· **Model:** Claude Haiku 5.5 · **Checklists:** `scout_v1` + `investigator_v2`, `knobs_v2`

## What changed from v1 (one item)

In v1 the Investigator treated the growth guide "rising for about 2+ weeks" as a wall. Its
own evidence said so ("rose every day from 150 to 450, but only 6 days of history, short of
the 2+ week guide"). The guide measured how **long** a term had been rising, so a fast new
term could not meet it until day 14.

| | v1 | v2 |
|---|---|---|
| Question | Are mentions going up? | Is use growing fast right now? |
| Signal | `weekly_mentions` (7-day sums) | `growth_ratio` = (last 7 days + 1) ÷ (the 7 days before + 1) |
| Knob | `growth_weeks: 2` | `min_growth_ratio: 2` |
| Guide | rising for about 2+ weeks | usually this week >= 2x last week. A steep rise over a few days can count; do not wait for more weeks just to meet this guide |

Nothing else changed. The Scout checklist, the prompts, the other items, the budgets and the
data are the same. `post_history` still shows `weekly_mentions` and the daily counts.

**New: full tracing.** Every step of every Scout batch and agent run is saved in
`agent_trace`: system prompt, prompt, the model's **thinking summary** (`display:
"summarized"`; the same cost, as the token table shows), its text, each tool call and
its **full** result, and the answer. `slangking trace --term X` prints one term's story.

## Results

**19 of 19 on the answer key** (v1: 18; it missed agent drip).

| Term | Published: baseline | v1 | **v2** | Mainstream (mock) | Days early: baseline / v1 / **v2** |
|---|---|---|---|---|---|
| context goblin | Nov 4 | Nov 12 | **Nov 4** | Nov 23 | 19 / 11 / **19** |
| ghost prompt | Nov 6 | Nov 15 | **Nov 6** | — | |
| agent drip | Nov 7 | never | **Nov 7** | — | |
| yapflation | Nov 6 | Nov 15 | **Nov 8** | — | |
| evalbaiting | Nov 9 | Nov 19 | **Nov 11** | Nov 26 | 17 / 7 / **15** |
| sloptimize | Nov 16 | Nov 18 | **Nov 17** | Dec 1 | 15 / 13 / **14** |

The three traps that reached the Investigator (yolo run, sparse grafting, orca-9) were all
judged not_rising. The other traps never became candidates.

**Cost:** 113 LLM calls (v1: 119, baseline: 191). Tokens: 606k in / 155k out (v1: 642k /
163k). The Scout's tokens are almost identical to v1 (366,477 in for both; 118k vs 116k
out), so asking for the thinking summary costs nothing extra. Forced final answers dropped
from 4 to 1 (that one was the Decoder).

## Why it worked: the agent now judges the numbers

Every Investigator `growth` answer (all 15 are in `report.md`):
- **Day 1 of a term:** growth_ratio is 31–151 (from 0 to 30–150 posts), and the agent says
  `unclear`, not `yes`: *"this is a single day of use after 27 days of zero, so the ratio
  reflects a start from nothing"*. Verdict `too_early`. The +1 smoothing makes a brand-new
  term's ratio huge, and the agent saw through it on its own.
- **Days 3–5:** daily counts rising every day (30, 38, 47, 59…) → `yes` → `rising`.
- **Persistence** (guide: 5 active days) went from a blocker to a judgment call: *"Active on
  4 of 4 days since first use, short of the usual 5 days only because the term is that
  new"* (ghost prompt, 11-06).

Only 1 of 59 yes/no answers went against a guide (context goblin's new_adopters on day 1).
So the agent mostly agrees with the guides, and now the guides are worded so that agreeing
with them doesn't mean waiting.

## Case studies (full traces with notes)

- [`case_positive.md`](case_positive.md): **ghost prompt.** Scout on day 3 (found even
  though it wasn't in the phrase table) → too_early (one day of data) → rising on day 6 →
  the Decoder finds both meanings → published. Same day as the baseline; v1 took until
  day 15.
- [`case_negative.md`](case_negative.md): **orca-9.** Every signal looks like rising slang
  (growth 2494x, 25 of 25 new accounts, 1,246 questions), but a reference entry makes the
  agent use its one web search. The search finds the news of a model codename leak →
  not_rising, product_or_name.

Each file starts with my notes, followed by the generated trace: thinking, tool calls,
full tool results, checklist answers.

## What's still off (for v3)

1. **too_early waits are still 3–5 days.** yapflation (11-03 → recheck 11-08) and
   evalbaiting (11-06 → 11-11) waited 5 days and lost 2 days against the baseline. The
   agent picks `recheck_in_days` with no guide. Idea: a knob `recheck_days: 2` on a new
   item, or a short guide on the `too_early` verdict itself.
2. **The Scout re-judges decided terms.** 219 of the 300 Scout checklists were for terms
   the Investigator had already decided (ghost prompt: 39 times after it was published).
   That's most of the Scout's output tokens. Idea: code tells the Scout which terms are
   already decided, or leaves them out of the phrase table.
3. **The Scout disagrees with itself between batches.** orca-9 on 11-08: candidate in batch
   1, not_candidate in batch 3, with the same table row. "Any candidate wins" hides this.
   Idea: log it as a disagreement, or give the Investigator both answers.
4. **The Scout rejected orca-9 for 6 days as "product junk".** That was right for this
   term, but the `not_junk` item lists "product" next to handles and URLs. The Investigator
   is better at telling products from slang (it has lookups and web search), so the
   Investigator could own that question.
5. **The Scout rarely thinks.** At low effort only 13 of 53 Scout batches returned any
   thinking, and some of that was about JSON formatting (*"Each entry needs all 18
   fields"*). Its checklist evidence is the useful record. More effort costs more, so I
   wouldn't change it without a reason.
6. **The same 5 tools, every time.** All 15 investigations started with post_history,
   question_history, trends_lookup, reference_lookup and account_history. web_search was
   used 3 times, each when it mattered (yolo run, ghost prompt, orca-9). get_replies was
   never used. This is fine while those tools are free or cheap.
7. **"First seen" in the first message means "first a candidate".** For orca-9 it said
   11-08, while posts go back to 11-02. Rename it, or use the real first day.
8. **Items that never vary:** `already_mainstream` (no 15/15; the mock Trends score is 0
   until a term goes mainstream) and `asked_about` (yes 15/15).

## Files

| File | What |
|---|---|
| `README.md` | this write-up |
| `report.md` | generated tables (`checklist-report`): answer key, publish days for all three runs, per-day Scout numbers, per-item answer counts, answers against guides, tool use, every Investigator checklist in full |
| `case_positive.md`, `case_negative.md` | the two case studies |
| `case_agent_drip.md` | agent drip's full trace (generated, no notes): too_early on day 1, rising on day 4, then it fizzles while staying published (no Lifecycle Manager yet) |
| `checklist_runs.jsonl` | every checklist answer (300 Scout, 15 Investigator) with signals and knobs |
| `agent_trace.jsonl` | every trace row (74 runs: 53 Scout batches, 15 Investigator, 6 Decoder), about 1.1 MB |

## How to reproduce

```bash
sqlite3 data/slangking.mock.db ".backup data/checklist_v2.mock.db"
sqlite3 data/checklist_v2.mock.db < docs/experiments/2026-12-checklists-v1/prepare_db.sql
for d in $(seq -w 1 20); do DB_PATH=data/checklist_v2.db slangking daily --date 2026-11-$d; done
DB_PATH=data/checklist_v2.db slangking checklist-report --baseline data/slangking.mock.db \
  --compare data/checklist.mock.db --out docs/experiments/2026-12-checklists-v2
DB_PATH=data/checklist_v2.db slangking trace --term "ghost prompt"   # any term
```

`prepare_db.sql` is the v1 script: it keeps the collected posts and removes the old run's
results. The baseline (`slangking.mock.db`) and v1 (`checklist.mock.db`) DBs were opened
read-only.
