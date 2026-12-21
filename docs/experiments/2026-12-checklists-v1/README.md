# Experiment: checklists v1 on the 20-day mock data

**Question:** what changes when the Scout and the Investigator answer a YAML checklist with
signals and guide values (knobs) before deciding?

**Short answer:** accuracy on the answer key stayed about the same (18 of 19, vs 19 of 19).
The Scout now lets through far fewer junk candidates (9 terms judged instead of 32). But
**rising terms are published 2–10 days later**, mostly because the agent treats the growth
guide ("rising for about 2+ weeks") almost as a rule. The Scout's phrase table also has a
design flaw: from day ~9 on it is filled with fragments of one term's sentences.

Everything below comes from one run, so treat small differences as noise. Detailed tables:
[`report.md`](report.md). Every checklist answer, one per line:
[`checklist_runs.jsonl`](checklist_runs.jsonl).

---

## 1. Setup

| | |
|---|---|
| Data | The same 20 days of mock data as the baseline run (Nov 1–20, 2026): 19,860 collected posts. **No new data was generated.** |
| Baseline | `data/slangking.mock.db`, the run from 2026-12-01 (before checklists). Not changed. |
| This run | `data/checklist.mock.db`: a copy of the baseline with its results removed ([`prepare_db.sql`](prepare_db.sql)). Posts and the collector's usage rows were kept, so `collect` read 0 new posts. The agents' tools read from the deterministic mock source, as in the baseline. |
| Model | Claude Haiku 5.5 for every step (Scout, safety, Investigator, Decoder) |
| Checklists | [`scout_v1`](../../../config/checklists/scout_v1.yaml), [`investigator_v1`](../../../config/checklists/investigator_v1.yaml) |
| Knobs | [`knobs_v1`](../../../config/knobs.yaml): Scout `novelty_min 5, min_posts 3, min_accounts 2`; Investigator `growth_weeks 2, min_new_accounts 3, max_top_share 0.5, min_active_days 5, mainstream_trends 20` |
| Commands | `DB_PATH=data/checklist.db slangking daily --date 2026-11-DD` for DD = 01..20, then `slangking checklist-report --baseline data/slangking.mock.db --out docs/experiments/2026-12-checklists-v1` |

**Your YAML, as implemented.** Items are as you wrote them. Knob values moved to
`config/knobs.yaml` (the "one file" rule); each item names its knob. For items that had only
a knob comment, I wrote short guide texts ("rising for about {growth_weeks}+ weeks"). The
Scout prompt dropped "unknown to you" and "acronyms and product names included". The second
conflicted with your `not_junk` item ("not a ... product").

**Fixed during the run:** on day 1 Haiku flattened the nested `{answer, evidence}`
objects in the Investigator's tool call (`"growth": "no", "growth_evidence": ...`). That
failed validation and forced an extra LLM call per term. Answers are now two flat fields
per item (`growth`, `growth_evidence`) for both agents. The run was restarted from a fresh
copy after the fix.

## 2. Results

### Against the answer key

| | Baseline | Checklist run |
|---|---|---|
| Planted rising terms published | 6 of 6 | 5 of 6 |
| Traps judged not_rising or never a candidate | 13 of 13 | 13 of 13 |
| Terms that became candidates | 32 | **9** |
| Investigations | 45 | 22 |

The one miss is **agent drip**: it rises from day 4 and fizzles after day ~10. The
checklist run judged it too_early on days 4, 7 and 9 (it wanted 2 weeks of growth). By
the next check on day 14 the term was falling, so it judged not_rising. The answer key
accepts not_rising "if judged late", but SlangKing never published it while it was rising.

### Publish day and lead time

| Term | Published (baseline → run) | Mainstream (mock) | Days early (baseline → run) |
|---|---|---|---|
| context goblin | Nov 4 → **Nov 12** | Nov 23 | 19 → **11** |
| yapflation | Nov 6 → **Nov 15** | — | |
| ghost prompt | Nov 6 → **Nov 15** | — | |
| agent drip | Nov 7 → **never** | — | |
| evalbaiting | Nov 9 → **Nov 19** | Nov 26 | 17 → **7** |
| sloptimize | Nov 16 → **Nov 18** | Dec 1 | 15 → **13** |

### Cost (tokens; the dollar cost was not re-measured)

| | Baseline | Checklist run |
|---|---|---|
| LLM calls | 191 | 119 |
| Input tokens | 578k | 642k (+11%) |
| Output tokens | 113k | 163k (+44%) |
| Scout output tokens | 63k | 116k (+85%): every picked term now carries 6 answers with evidence |
| Investigator calls | 111 (45 investigations) | 41 + 4 forced (22 investigations) |

The baseline measured $0.113 for its 20 days. This run has fewer calls but more tokens, so
it costs about the same order.

## 3. What happened in the Scout

1. **Far less junk got through.** Established words (rizz, lgtm, sota, rlhf, moe),
   products (quillmesh), the typo, the catchphrase, the bot campaign and generic phrases
   ("evals", "api", "open weights", whole sentences) **never became candidates**. Only the
   two hard traps (orca-9, sparse grafting) and yolo run reached the Investigator, and all
   three were judged not_rising. The Scout rejects mostly on its own knowledge ("established
   ML acronym", "product or model name"), via `not_junk` and `new_meaning`. That brings back
   some of the "known to the model" judgment the novelty signal was meant to replace.
2. **Novelty didn't work in this data.**
   - Days 1–7: `None` for every phrase, because the "4 weeks before" window has no posts yet.
     The novelty item was answered skipped or unclear 196 of 294 times.
   - From day 8 the "before" window is only 1–13 days long, and the ratio swings wildly:
     orca-9 was 84x on Nov 8 and 3.8x on Nov 9.
   - Novelty measures "new compared with before", not "growing". A term rising for 2 weeks
     already looks less novel (evalbaiting 9.2x on Nov 15; context goblin dropped out of the
     table).
3. **The phrase table filled with fragments.** On Nov 15 the 40 slots held "every chart
   starts", "season", "wait", "pure evalbaiting wait" and so on: pieces of evalbaiting's
   template sentences, all with the same counts. The older rising terms (context goblin,
   yapflation, ghost prompt) were not in the table at all. From day 9, 8–16 picked terms a day
   were outside the table, so the Scout answered their signal items from the posts in its
   batch. Twice that made it answer `repeated: no` for sloptimize ("only one post in the
   provided set") while the day's total was 5. Mock posts are templated, which makes this
   worse than real data would, but the flaw is real.
4. **The same terms judged again every day.** After day 2, orca-9 and sparse grafting got
   59 more Scout checklists (45 not_candidate, 14 candidate, which did nothing because both
   were already judged). 100 (day, term) pairs were answered more than once, because the term
   showed up in several batches. The Scout isn't told which terms are already judged.
5. **It went against a guide only twice** (both times the sloptimize issue in point 3).
   `other` was filled in 231 of 294 answers, often with useful notes ("many posts seem to
   be copies of one template").

## 4. What happened in the Investigator

1. **The growth guide acts like a rule.** The agent repeatedly gave too_early with reasons
   like "only 5 days of history, short of the 2+ week guide". In 2 cases it answered
   `growth: yes` and still gave too_early because of the guide. It only went against the
   guide once in the rising direction (sloptimize on Nov 18: "shorter than the 2-week guide,
   but the rise is steady and steep"). In the baseline, terms were published after 3 days.
   This is the main cause of the lost lead time.
2. **Longer waits between checks.** too_early rechecks were 4–7 days (baseline: about 3),
   because the agent aimed for when the 2-week guide could be met. Two too_early checks of
   5–7 days each add 10+ days.
3. **It calls every tool, every time.** All 22 investigations called the same 5 tools
   (post_history, question_history, account_history, trends_lookup, reference_lookup), with
   no item skipped. That is thorough and consistent, but it no longer chooses. It used web
   search only once and get_replies never.
4. **Some items never vary.** `already_mainstream` was no 22 of 22 times (the mock trends
   score only rises after day 18–22, outside this window) and `asked_about` was yes 22 of
   22. In this data they carry no information.
5. **Good reasoning in `other`.** It noticed when the Scout's counts (a daily sample)
   didn't match the platform counts, flagged one-day launch spikes, and on agent drip saw
   the decline ("peak of about 173 on Nov 10, then 159, 156, 162, 122"). 4 of 22 answers
   still needed the forced final call: it ran out of turns after calling 5 tools.
6. **Decoder:** unchanged. 5 terms decoded; ghost prompt again got the lowest confidence
   (0.6) for having two meanings.

## 5. Ideas for improving it (suggestions only; nothing applied)

**Scout**
- **Clean up the phrase table:** drop sub-phrases that occur in exactly the same posts as a
  longer phrase (keep "evalbaiting", drop "pure evalbaiting wait"); always include terms we
  already track; rank by distinct accounts as well as novelty.
- **Measure novelty against a fixed past:** compare with posts from before a gap (e.g. 2–6
  weeks ago, not the days just before), and show "no history" separately from "low". Or
  replace novelty with "first seen in our posts N days ago".
- **Tell the Scout what is already judged**, or have code skip terms judged not_rising
  recently. That saves about 60 repeated checklists and their tokens.
- **Give day totals, not batch counts, for terms outside the table.** Code can compute
  their signals before the answer is used (it already does for the log).
- Decide whether `not_junk` should exclude products and acronyms. Today it does, so
  orca-9-style traps are rejected by the Scout itself instead of being checked.

**Investigator**
- **Rethink the growth guide.** "2+ weeks" is close to the time a term takes to go
  mainstream in the mock (18–22 days). Options: `growth_weeks: 1`, or a guide in days
  ("rising on most of the last 5 days"), or daily_growth as the signal instead of weekly.
- **Say more clearly that guides are not gates**, for example: "a short history is a
  reason for lower confidence, not by itself for too_early".
- **Cap recheck waits** (for example at 3 days) as a budget-style setting, or add a knob.
- **Make items earn their place:** `already_mainstream` and `asked_about` never varied here.
  Keep them for real data, but check them again after the Bluesky test.
- **Allow one more turn, or have it call tools in fewer turns**, to avoid the 4 forced calls.

**Knobs to try first (only a YAML change):** `growth_weeks: 1`, `novelty_min: 3`. Then re-run
this same experiment (a fresh copy, same commands) and compare the reports.

## 6. Caveats

- Mock data written by us, one run per setup: LLM answers vary between runs.
- The mock trends score is invented, and live trends are not available yet.
- "Days early" uses the mainstream dates written into the mock.
- Novelty needs weeks of history, which a 20-day dataset can't give it. The Bluesky
  backtest (with months of history) is a fairer test of that signal.
