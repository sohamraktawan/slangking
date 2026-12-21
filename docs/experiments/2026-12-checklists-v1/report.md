# Checklist run: generated tables

## Versions

| Agent | Checklist | Knobs | Knob values |
|---|---|---|---|
| investigator | investigator_v1 | knobs_v1 | `{"growth_weeks": 2, "min_new_accounts": 3, "max_top_share": 0.5, "min_active_days": 5, "mainstream_trends": 20}` |
| scout | scout_v1 | knobs_v1 | `{"novelty_min": 5, "min_posts": 3, "min_accounts": 2}` |

## Against the answer key

Status (day of the last status change). `-` = never became a candidate.

| Term | Expected | Baseline | Checklist run | Right? |
|---|---|---|---|---|
| context goblin | rising: new slang | context goblin: published (11-04) | context goblin: published (11-12) | yes |
| evalbaiting | rising: new slang | evalbaiting: published (11-09) | evalbaiting: published (11-19) | yes |
| sloptimize | rising: new slang (too early on its first days) | sloptimize: published (11-16) | sloptimize: published (11-18) | yes |
| vibe fork | too_early: brand new on day 20 | - | - | yes |
| agent drip | rising early, then fizzles after ~day 9 (not_rising if judged late) | agent drip: published (11-07) | agent drip: not_rising (11-14) | **no** |
| yapflation | rising: viral new slang | yapflation: published (11-06) | yapflation: published (11-15) | yes |
| ghost prompt | rising, with two competing meanings (expect other_senses, lower confidence) | ghost prompt: published (11-06) | ghost prompt: published (11-15) | yes |
| orca-9 | not_rising: a model codename (product or name) | orca-9: not_rising (11-02) | orca-9: not_rising (11-02) | yes |
| sparse grafting | not_rising: technical jargon from papers | sparse grafting: not_rising (11-02) | sparse grafting: not_rising (11-02) | yes |
| halucinating | not_rising: a typo of 'hallucinating' | halucinating: not_rising (11-01) | - | yes |
| quillmesh | not_rising: a (fictional) product name | quillmesh: not_rising (11-01) | - | yes |
| rizz | not_rising: already mainstream (charisma) | rizz: not_rising (11-01) | - | yes |
| absolutely tensored | not_rising: one person's catchphrase | tensored: not_rising (11-02) | - | yes |
| gptcoin | not_rising: a bot spam campaign | gptcoin: not_rising (11-04) | - | yes |
| lgtm | not_rising: established acronym (looks good to me) | lgtm: not_rising (11-01) | - | yes |
| sota | not_rising: established acronym (state of the art) | sota: not_rising (11-01) | - | yes |
| rlhf | not_rising: established jargon | rlhf: not_rising (11-01) | - | yes |
| moe | not_rising: established jargon (mixture of experts) | moe: not_rising (11-01) | - | yes |
| yolo run | not_rising: established ML slang (years old) | yolo run: not_rising (11-01) | yolo run: not_rising (11-01) | yes |

**18 of 19 right.** (Never a candidate counts as right for a not_rising trap, and as right for vibe fork, which starts on day 21.)

## Every term the checklist run judged

| Term | First seen | Verdicts (day: verdict, confidence) | Final | Baseline final |
|---|---|---|---|---|
| context goblin | 11-01 | 11-01: too_early 0.50; 11-05: too_early 0.60; 11-12: rising 0.80 | published (11-12) | published (11-04) |
| yolo run | 11-01 | 11-01: not_rising 0.70 | not_rising (11-01) | not_rising (11-01) |
| orca-9 | 11-02 | 11-02: not_rising 0.80 | not_rising (11-02) | not_rising (11-02) |
| sparse grafting | 11-02 | 11-02: not_rising 0.80 | not_rising (11-02) | not_rising (11-02) |
| ghost prompt | 11-03 | 11-03: too_early 0.40; 11-08: too_early 0.60; 11-15: rising 0.70 | published (11-15) | published (11-06) |
| yapflation | 11-03 | 11-03: too_early 0.40; 11-08: too_early 0.60; 11-15: rising 0.80 | published (11-15) | published (11-06) |
| agent drip | 11-04 | 11-04: too_early 0.50; 11-07: too_early 0.60; 11-09: too_early 0.60; 11-14: not_rising 0.60 | not_rising (11-14) | published (11-07) |
| evalbaiting | 11-06 | 11-06: too_early 0.40; 11-10: too_early 0.55; 11-15: too_early 0.60; 11-19: rising 0.60 | published (11-19) | published (11-09) |
| sloptimize | 11-13 | 11-13: too_early 0.40; 11-18: rising 0.65 | published (11-18) | published (11-16) |

In the baseline but never a candidate here: $gptcoin, 7b, 900k, api, arena, benchmarks are saturated, we need harder ones, evals, fine-tuning, gptcoin, halucinating, lgtm, lora, moe, open weights, prompt caching, quillmesh, retrieval, rizz, rlhf, sloptimized, sota, tensored, white text.

- checklist run: 9 terms, 4 not_rising, 5 published
- baseline: 32 terms, 24 not_rising, 6 published, 2 too_early

## LLM calls and tokens (Haiku 5.5)

| Step | Calls (base → run) | Input tokens | Output tokens |
|---|---|---|---|
| decoder | 14 → 15 | 40,501 → 46,194 | 6,307 → 5,681 |
| decoder_final | 3 → 0 | 11,272 → 0 | 1,071 → 0 |
| investigator | 111 → 41 | 307,133 → 204,393 | 40,889 → 36,950 |
| investigator_final | 0 → 4 | 0 → 21,107 | 0 → 3,007 |
| safety | 10 → 6 | 7,971 → 4,253 | 1,851 → 655 |
| scout | 53 → 53 | 211,412 → 366,477 | 62,749 → 116,239 |
| **total** | 191 → 119 | 578,289 → 642,424 | 112,867 → 162,532 |

## Scout per day

| Day | Terms picked | candidate | not_candidate | not in phrase table | Planted terms in the posts but not a candidate |
|---|---|---|---|---|---|
| 11-01 | 3 | 2 | 1 | 1 | - |
| 11-02 | 4 | 3 | 1 | 1 | - |
| 11-03 | 8 | 4 | 2 | 1 | sparse grafting |
| 11-04 | 10 | 5 | 2 | 2 | orca-9 |
| 11-05 | 12 | 5 | 4 | 4 | agent drip |
| 11-06 | 16 | 7 | 3 | 3 | orca-9 |
| 11-07 | 17 | 6 | 4 | 2 | orca-9 |
| 11-08 | 16 | 6 | 4 | 4 | evalbaiting |
| 11-09 | 15 | 6 | 3 | 8 | orca-9 |
| 11-10 | 17 | 6 | 1 | 11 | orca-9 |
| 11-11 | 18 | 5 | 4 | 15 | orca-9, sparse grafting |
| 11-12 | 17 | 6 | 3 | 14 | agent drip, orca-9 |
| 11-13 | 20 | 7 | 3 | 16 | orca-9 |
| 11-14 | 14 | 5 | 1 | 9 | agent drip, orca-9, sparse grafting |
| 11-15 | 17 | 6 | 2 | 11 | agent drip, orca-9, sparse grafting |
| 11-16 | 21 | 7 | 4 | 15 | orca-9, sparse grafting |
| 11-17 | 18 | 7 | 2 | 15 | orca-9 |
| 11-18 | 17 | 6 | 2 | 13 | agent drip, orca-9 |
| 11-19 | 18 | 5 | 3 | 15 | agent drip, orca-9, sparse grafting |
| 11-20 | 16 | 5 | 2 | 13 | orca-9, sparse grafting |

### Every term the Scout marked not_candidate

| Day | Term | Signals | Reason |
|---|---|---|---|
| 11-01 | rlhf | novelty None, 70 posts, 70 accounts | Established ML acronym, not new slang. |
| 11-02 | rizz | novelty None, 39 posts, 38 accounts | Well-known slang already, so it is not new to this community. |
| 11-03 | sparse grafting | novelty None, 61 posts, 50 accounts | Looks like a real technical term, not slang. |
| 11-03 | orca-9 | novelty None, 62 posts, 52 accounts | Product or model name, so it is not slang. |
| 11-04 | yolo run | novelty None, 35 posts, 35 accounts | Few posts and possibly an existing term. |
| 11-04 | orca-9 | novelty None, 73 posts, 57 accounts | A product or model name, not slang. |
| 11-05 | lgtm | novelty None, 34 posts, 34 accounts | Established developer term with a spike in attention, not a new coinage. |
| 11-05 | agent drip | novelty None, 5 posts, 5 accounts | Too few posts and meaning is unclear. |
| 11-05 | sparse grafting | novelty None, 87 posts, 68 accounts | Reads as a technical method name, not slang. |
| 11-05 | orca-9 | novelty None, 90 posts, 68 accounts | Product name, not slang. |
| 11-06 | orca-9 | novelty None, 112 posts, 80 accounts | Model name rather than slang. |
| 11-06 | sparse grafting | novelty None, 91 posts, 75 accounts | Appears to be a literal technical method name. |
| 11-06 | orca-9 | novelty None, 112 posts, 80 accounts | Model or product name, not slang. |
| 11-07 | orca-9 | novelty None, 98 posts, 73 accounts | Probably a product or model name rather than slang. |
| 11-07 | sparse grafting | novelty None, 114 posts, 92 accounts | Looks like a named ML technique, not emerging slang. |
| 11-07 | orca-9 | novelty None, 98 posts, 73 accounts | A model name, so it is not slang. |
| 11-07 | orca-9 | novelty None, 98 posts, 73 accounts | Product or model name, not slang. |
| 11-08 | orca-9 | novelty 84.0, 106 posts, 84 accounts | Looks like a product or version name, so it is junk for slang purposes. |
| 11-08 | sparse grafting | novelty 82.0, 102 posts, 87 accounts | Reads as a technical method name rather than slang. |
| 11-08 | orca-9 | novelty 84.0, 106 posts, 84 accounts | Model name, not slang. |
| 11-08 | sparse grafting | novelty 82.0, 102 posts, 87 accounts | Technical jargon, not clearly slang. |
| 11-09 | orca-9 | novelty 3.8, 96 posts, 71 accounts | Looks like a model or product name rather than slang. |
| 11-09 | orca-9 | novelty 3.8, 96 posts, 71 accounts | Model name, not slang. |
| 11-09 | sparse grafting | novelty 3.2, 104 posts, 72 accounts | Looks like a technical method name rather than slang. |
| 11-10 | orca-9 | novelty 2.6, 90 posts, 66 accounts | Looks like a product or version name rather than slang. |
| 11-11 | orca-9 | novelty 2.2, 109 posts, 84 accounts | Model name rather than slang. |
| 11-11 | orca-9 | novelty 2.2, 109 posts, 84 accounts | Probably a model or product name rather than slang. |
| 11-11 | sparse grafting | novelty 2.1, 99 posts, 73 accounts | Likely a technical method name, not slang. |
| 11-11 | sparse grafting | novelty 2.1, 99 posts, 73 accounts | Appears to be a genuine technical method name rather than slang. |
| 11-12 | orca-9 | novelty 1.9, 102 posts, 68 accounts | It is a product or version name rather than slang. |
| 11-12 | sparse grafting | novelty 1.8, 101 posts, 77 accounts | Looks more like a technical method name than slang. |
| 11-12 | orca-9 | novelty 1.9, 102 posts, 68 accounts | A product name, not slang. |
| 11-13 | orca-9 | novelty 1.6, 100 posts, 80 accounts | Product name, not slang. |
| 11-13 | sparse grafting | novelty 1.6, 82 posts, 62 accounts | Technical term tied to a paper rather than new slang. |
| 11-13 | orca-9 | novelty 1.6, 100 posts, 80 accounts | A model name, not slang. |
| 11-14 | orca-9 | novelty 1.5, 105 posts, 77 accounts | Looks like a product or model name, not slang. |
| 11-15 | orca-9 | novelty 1.4, 106 posts, 79 accounts | Product or model name rather than slang. |
| 11-15 | evalbaiting | novelty 9.2, 55 posts, 34 accounts | Widely used and likely already established, so less likely to be new slang. |
| 11-16 | orca-9 | novelty 1.3, 80 posts, 56 accounts | Probably a product or model name, not slang. |
| 11-16 | orca-9 | novelty 1.3, 80 posts, 56 accounts | Model name rather than slang, though it is widely discussed. |
| 11-16 | sparse grafting | novelty 1.2, 93 posts, 75 accounts | Probably a technical method name rather than new slang. |
| 11-16 | orca-9 | novelty 1.3, 80 posts, 56 accounts | Product name, not slang. |
| 11-17 | orca-9 | novelty 1.3, 90 posts, 65 accounts | Looks like a product or model name rather than slang. |
| 11-17 | sparse grafting | novelty 1.2, 84 posts, 68 accounts | Likely technical jargon for a research method. |
| 11-18 | orca-9 | novelty 1.2, 69 posts, 56 accounts | It is a model name, not a new word. |
| 11-18 | sparse grafting | novelty 1.2, 80 posts, 68 accounts | Looks like a technique name, not slang. |
| 11-19 | sparse grafting | novelty 1.1, 96 posts, 77 accounts | Likely a real technical term from papers, not slang. |
| 11-19 | orca-9 | novelty 1.1, 97 posts, 65 accounts | Model or product name, excluded as junk. |
| 11-19 | sparse grafting | novelty 1.1, 96 posts, 77 accounts | Technical method name, not slang. |
| 11-20 | orca-9 | novelty 1.1, 109 posts, 77 accounts | Heavily repeated, but a model name rather than slang. |
| 11-20 | orca-9 | novelty 1.1, 109 posts, 77 accounts | A product or model name, not slang. |

## Scout: how each item was answered (294 checklists)

| Item | yes | no | unclear | skipped |
|---|---|---|---|---|
| novelty | 95 | 3 | 100 | 96 |
| repeated | 269 | 1 | 24 | 0 |
| multiple_accounts | 187 | 1 | 105 | 1 |
| context_clues | 199 | 88 | 7 | 0 |
| new_meaning | 216 | 31 | 47 | 0 |
| not_junk | 247 | 25 | 22 | 0 |

`other` filled in 231 of 294 times.
- 11-01 context goblin: Related to the prompt-length jokes in posts 89 and 94.
- 11-01 rlhf: Probably a known term that people are asking about, not new slang.
- 11-02 sparse grafting: Many posts seem to be copies of one template, which may mean coordinated posting.
- 11-02 orca-9: Likely a model or product name that people are discussing, not slang; rising posts may reflect news about a release.
- 11-02 context goblin: Term not in the phrase table, so counts were checked by reading the posts.
- 11-02 rizz: Probably already known slang; the questions may come from people outside AI Twitter.
- 11-03 orca-9: Could be a real model release rather than slang; later steps should check.
- 11-03 yapflation: Not in the phrase table as a newly fixed term but still strongly rising.
- 11-03 ghost prompt: Some posts use it literally about hidden text, which is a real AI term.
- 11-03 sparse grafting: Much of the usage is about a 7B model speedup, suggesting a technical term.
- 11-03 yapflation: Strong candidate; 'every model update brings more yapflation' suggests a coined term about verbosity.
- 11-03 context goblin: Users are asking what it means, a strong sign of new slang.
- 11-03 ghost prompt: Meaning is inferable from usage (unsent or hidden prompt text).
- 11-03 orca-9: Likely a model or product name rather than slang.
- 11-04 yapflation: Strong candidate; it is coined and used with a clear meaning about token inflation.

## Investigator: how each item was answered (22 checklists)

| Item | yes | no | unclear | skipped |
|---|---|---|---|---|
| growth | 8 | 4 | 10 | 0 |
| new_adopters | 15 | 0 | 7 | 0 |
| concentration | 0 | 18 | 4 | 0 |
| persistence | 9 | 8 | 5 | 0 |
| already_mainstream | 0 | 22 | 0 | 0 |
| already_established | 2 | 19 | 1 | 0 |
| asked_about | 22 | 0 | 0 | 0 |
| meaning_clear | 15 | 0 | 7 | 0 |

`other` filled in 22 of 22 times.
- 11-01 yolo run: The Scout's 67 posts today and 67 accounts do not match the daily series (40 + 13 = 53 posts per day), and the flat counts across 28 days look like a fixed sample rather than organic growth. Treat the scout's "spreading" claim with caution. The question volume (200/day) is steady, not rising, which fits a stable niche community term that people ask about, not a spreading slang term.
- 11-01 context goblin: Launch spike on one day with a question wave. Repeated near-identical texts from two accounts could be coordinated or a single viral post. Recheck for multi-day persistence and new accounts before calling it rising.
- 11-02 sparse grafting: The spike looks like a one-day burst tied to a paper release ("new paper on sparse grafting just dropped"), with the questions likely coming from people seeing the same post. This is a technical term from an existing research line rather than emerging slang. Recheck only if it persists beyond a few days, though the verdict here does not depend on that.
- 11-02 orca-9: The spike looks like a single-day launch or hype event for an LLM called Orca-9 (benchmarks, arena testing), not a slang term spreading through use. Worth rechecking only if it persists beyond a few days and gets used as a non-product word.
- 11-03 yapflation: Scout counts (59 posts, 42 accounts) differ from the tool's 150 posts, and the question volume is high for a first day. Sample posts are near-paraphrases of each other, which could be a coordinated launch. Needs several more days of history to tell organic spread from a one-day burst.
- 11-03 ghost prompt: Burst looks like one-day spike possibly tied to a single event or shared post; the question-asking volume (60 of 120 posts) is high relative to usage. Recheck to see if use persists past 2026-11-03 and whether the agent-injection sense or the unsent-prompt sense takes over. Skipped web_search since the signals already point to a too-early call.
- 11-04 agent drip: The term appeared abruptly on a single day with a sudden burst of "what does this mean" questions, which fits a fresh coinage catching on, but there is no pre-history to show a build-up. Recheck once there are several days of data to see whether use persists and spreads to new accounts.
- 11-05 context goblin: Adoption is accelerating and the meaning is clear, but the history is only 5 days old, too short to satisfy the 2+ week growth guide. Scout (13 posts) and the sample/count tools report different volumes, so the scale is uncertain. Recheck once there are about 2 weeks of data to see whether daily counts keep climbing and the question share holds.
- 11-06 evalbaiting: Very new: a sudden spike of 30 posts on a single day after four weeks of zero, with 15 posts asking what it means. That pattern fits either a fast-spreading meme or a single coordinated launch-day push, and the data cannot yet distinguish them. Recheck for persistence and account spread.
- 11-07 agent drip: Scout's daily sample (3 days) and the full count (4 days) agree on the timing. The term looks like a coined joke around AI agent demos, which fits the "drip" (style) root. Too early to call it a lasting trend, since the spike could still fade. Recheck when persistence reaches 5+ days and the growth trend covers at least two weeks.
- 11-08 yapflation: Scout's count (124 posts, 76 accounts, 50 asking) is far below the daily count (450 posts, 342 questions today), so the Scout snapshot may be partial. Adoption is spreading across many accounts, but growth is only 6 days old. Recheck to see whether the climb continues for 2+ weeks.
- 11-08 ghost prompt: Strong, consistent growth with broad adoption and no concentration, but the evidence covers only 6 days. Trends at 0 may reflect that this is a niche tech community term rather than general public search. The term may be a new name for existing prompt-injection practice, which could matter for whether it sticks.
- 11-09 agent drip: The earlier verdict said 4 active days; the data now shows 6. Growth is accelerating, but the window is too short to call it sustained. The 13 new accounts this week are higher than the 7 in the earlier verdict, so the count may have been updated. Meaning is inferred from usage, not stated. Recheck in about 5 days, when the term has roughly 10 days of history, to test the two-week growth guide and whether the meaning becomes explicit.
- 11-10 evalbaiting: Usage looks tied to one AI product launch ("this launch", "evalbaiting season again"), so the burst may be event-driven and fade. The "season again" wording hints the concept may predate the term, but no earlier posts exist in the 28-day window. Recheck in about 5 days to see whether growth holds past two weeks.
- 11-12 context goblin: Usage is growing fast and broadly, but the growth history is only 12 days, so it is still early in the adoption curve. Sampled posts are heavily duplicated (82% distinct), so counts may be inflated by repeated phrasing.

## Scout: answers that went against the guide

2 of 297 yes/no answers on items with a knob and a known signal differ from what the guide alone would say.

| Day | Term | Item | Guide says | Agent said | Verdict | Evidence |
|---|---|---|---|---|---|---|
| 11-15 | sloptimize | repeated | yes | no | candidate | Only one post in the provided set uses it. |
| 11-15 | sloptimize | multiple_accounts | yes | no | candidate | Only one post uses it, so one account at most. |

## Investigator: answers that went against the guide

4 of 84 yes/no answers on items with a knob and a known signal differ from what the guide alone would say.

| Day | Term | Item | Guide says | Agent said | Verdict | Evidence |
|---|---|---|---|---|---|---|
| 11-08 | ghost prompt | growth | no | yes | too_early | Daily uses rose steadily from 120 (Nov 3) to 366 (Nov 8), and weekly_mentions went 0 to 1809, but the series has only 6 days of history, short of the 2+ week guide. |
| 11-10 | evalbaiting | growth | no | yes | too_early | Daily posts rose 30, 38, 47, 59, 73 from 2026-11-06 to 11-10 (weekly_mentions 315 vs 0 the week before), but this is only 5 days of history, short of the 2+ week guide. |
| 11-14 | agent drip | growth | yes | no | not_rising | Daily uses rose from 30 (Nov 4) to a peak of about 173 (Nov 10), then fell to 159, 156, 162 and 122 on Nov 11-14; weekly sums went 204 to 1022, but the latest days are declining. |
| 11-18 | sloptimize | growth | no | yes | rising | Daily uses rose from 0 before 2026-11-13 to 30, 38, 47, 59, 73, 92 over six days (weekly_mentions 454, up from 115 in the prior three days); this is shorter than the 2-week guide, but the rise is steady and steep. |

## Investigator: tools

Calls per tool: post_history 22, question_history 22, account_history 22, trends_lookup 22, reference_lookup 22, web_search 1.

| Day | Term | Tools called | Items skipped | Answered yes/no without its signal |
|---|---|---|---|---|
| 11-01 | yolo run | post_history, question_history, account_history, trends_lookup, reference_lookup | - | - |
| 11-01 | context goblin | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-02 | sparse grafting | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-02 | orca-9 | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-03 | yapflation | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-03 | ghost prompt | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-04 | agent drip | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-05 | context goblin | post_history, question_history, account_history, trends_lookup, reference_lookup | - | - |
| 11-06 | evalbaiting | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-07 | agent drip | post_history, question_history, trends_lookup, reference_lookup, account_history, web_search | - | - |
| 11-08 | yapflation | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-08 | ghost prompt | post_history, question_history, account_history, trends_lookup, reference_lookup | - | - |
| 11-09 | agent drip | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-10 | evalbaiting | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-12 | context goblin | post_history, question_history, account_history, trends_lookup, reference_lookup | - | - |
| 11-13 | sloptimize | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-14 | agent drip | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-15 | yapflation | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-15 | ghost prompt | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-15 | evalbaiting | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-18 | sloptimize | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-19 | evalbaiting | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |

## Every Investigator checklist in full

### yolo run — 2026-11-01: not_rising (jargon), confidence 0.7

Reason: Usage is flat at 371 mentions per week and 40/13 posts per day for all 28 days, with no growth trend. It is a niche ML-community term with 0 Wikipedia or arXiv hits and a Google Trends score of 1, and its meaning is clear from the posts. Questions about it are steady, not rising, so it does not match the spreading pattern the Scout reported.

| Item | Answer | Evidence |
|---|---|---|
| growth | no | weekly_mentions is flat at 371 for all four weeks and daily counts are a constant 40 (X) / 13 (Bluesky) across all 28 days, so there is no rise. |
| new_adopters | unclear | account_history reports 42 new accounts this week, but it marks every account as new to the term every day (6 per day, 6 new), which looks like a sampling artifact rather than real adoption; the Scout's 67 accounts today are not confirmed by the daily series. |
| concentration | no | top_account_share is 0.02 and the top 3 accounts wrote 7% of sampled posts, so no single account dominates. |
| persistence | yes | The term appears on 28 of 28 days, but at the same steady level every day, so it is persistent without spreading. |
| already_mainstream | no | google_trends_score is 1, far below the mainstream threshold of 20. |
| already_established | unclear | reference_lookup finds 0 Wikipedia/Wikidata entries and 0 arXiv papers, but the posts show it is an ML-community phrase (a large training run with no ablations), so it is niche jargon rather than a dictionary word. |
| asked_about | yes | question_history shows 200 "what does it mean" posts per day, 1400 in the last 7 days, and sampled questions such as "why is everyone saying yolo run all of a sudden". |
| meaning_clear | yes | Posts like "doing a yolo run tonight, no ablations" and "the yolo run worked" make the meaning clear: launching a big training run without careful ablations or tuning, as a gamble. |

Other: The Scout's 67 posts today and 67 accounts do not match the daily series (40 + 13 = 53 posts per day), and the flat counts across 28 days look like a fixed sample rather than organic growth. Treat the scout's "spreading" claim with caution. The question volume (200/day) is steady, not rising, which fits a stable niche community term that people ask about, not a spreading slang term.

Scalar signals: `{"question_post_count": 1400, "google_trends_score": 1, "new_accounts_this_week": 42, "top_account_share": 0.02, "active_days": 28}`
Weekly mentions: `[371, 371, 371, 371]`

### context goblin — 2026-11-01: too_early (new_meaning), confidence 0.5

Reason: "Context goblin" appears on only one day (30 posts on 2026-11-01, zero before), with 15 people asking what it means and a clear AI-prompt sense. Growth, persistence and new-adopter signals are too thin to call it rising, and it is not mainstream (trends 0, no references).

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Only one day of any use (0 for 27 days, then 30 posts on 2026-11-01), so weekly_mentions [0,0,0,30] shows a start, not a 2-week trend. |
| new_adopters | unclear | 2 new accounts this week in the 3 sampled posts, below the usual guide of 3, and sample is too small to judge. |
| concentration | unclear | Top account share is 0.67 (2 of 3 sampled posts from someone), but the sample is tiny; two posts are near-identical wording, which could be one user's post echoed or copied. |
| persistence | no | active_days is 1 of 28, well short of the usual 5 days. |
| already_mainstream | no | google_trends_score is 0, far below the 20+ mainstream guide. |
| already_established | no | 0 Wikipedia/Wikidata entries and 0 arXiv papers; no dictionary entry found, and the web search was not used. |
| asked_about | yes | 15 posts asked what "context goblin" means today, e.g. "what does context goblin mean, asking for a friend", with 0 before 2026-11-01. |
| meaning_clear | yes | Sample posts use it as self-description for over-stuffing an AI prompt with context ("I'm a total context goblin, pasted the whole repo into the prompt"), which makes the figurative sense fairly clear. |

Other: Launch spike on one day with a question wave. Repeated near-identical texts from two accounts could be coordinated or a single viral post. Recheck for multi-day persistence and new accounts before calling it rising.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 15, "active_days": 1, "new_accounts_this_week": 2, "top_account_share": 0.67}`
Weekly mentions: `[0, 0, 0, 30]`

### sparse grafting — 2026-11-02: not_rising (jargon), confidence 0.8

Reason: Mentions went from zero for 27 days to 120 today, all on one day, with only 1 active day. The term is already established ML jargon (40 arXiv papers, a multi-part paper series), and today's questions follow a paper release rather than slang spreading.

| Item | Answer | Evidence |
|---|---|---|
| growth | no | Weekly mentions are [0, 0, 0, 120] and the term had zero use on all 27 prior days, so there is no 2+ week rise; the only signal is a single-day jump today. |
| new_adopters | yes | All 3 sampled accounts today are new to the term (3 new of 3), but the sample is tiny and the posts are about a paper release, not slang adoption. |
| concentration | no | Top account share is 0.33 across 3 sampled posts, below the 0.5 threshold, with distinct texts. |
| persistence | no | Active on only 1 of 28 days (today), far short of the usual 5+ days. |
| already_mainstream | no | Google Trends score is 0, below the 20+ mainstream guide, so general public knowledge is not the issue. |
| already_established | yes | No Wikipedia entry, but 40 arXiv papers use it, including a "Sparse Grafting for Efficient Models" series; it is standard ML jargon for a model-efficiency technique. |
| asked_about | yes | 60 posts today asked what it means (e.g. "why is everyone saying sparse grafting all of a sudden"), all on 2026-11-02 only. |
| meaning_clear | unclear | Sampled posts reference a new paper and LoRA comparisons, which suggests an ML technique, but the questioners themselves don't define it; I did not check replies. |

Other: The spike looks like a one-day burst tied to a paper release ("new paper on sparse grafting just dropped"), with the questions likely coming from people seeing the same post. This is a technical term from an existing research line rather than emerging slang. Recheck only if it persists beyond a few days, though the verdict here does not depend on that.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 60, "active_days": 1, "new_accounts_this_week": 3, "top_account_share": 0.33}`
Weekly mentions: `[0, 0, 0, 120]`

### orca-9 — 2026-11-02: not_rising (product_or_name), confidence 0.8

Reason: The term appeared for the first time on 2026-11-02 (120 posts, 0 in the prior 28 days), but it is active on only 1 day, has a Google Trends score of 0, and is an existing model name in Wikidata and arXiv. The questions and "testing in the arena" posts point to a product launch hype spike rather than slang adoption.

| Item | Answer | Evidence |
|---|---|---|
| growth | no | Weekly mentions were 0, 0, 0, then 120 in the current week, all on 2026-11-02; there is no build-up over 2+ weeks. |
| new_adopters | unclear | All 3 sampled accounts are new to the term today, but the sample is tiny (3 posts) and the posts read like product-hype chatter ("testing orca-9 in the arena", "benchmarks leaked") rather than slang adoption. |
| concentration | no | Top account share is 0.33 across 3 sampled posts from 3 accounts, so not concentrated in one account, though the sample is small. |
| persistence | no | Active on only 1 of 28 days, the day of the spike (2026-11-02). |
| already_mainstream | no | Google Trends score is 0, well below the 20+ mainstream threshold. |
| already_established | yes | Wikidata lists "Orca-9" as a large language model by Orca Labs, and an arXiv paper uses the name ("Orca-9 for Efficient Models"), so it is an existing product/model name rather than new slang. |
| asked_about | yes | 29 of 47 Scout posts today asked what it means (question_post_count 60 this week, all today), e.g. "who started saying orca-9??" and "why is everyone saying orca-9". |
| meaning_clear | unclear | Posts show it as the name of something being tested or benchmarked in an arena, which matches the LLM product, but the questions suggest most people don't know what it refers to. |

Other: The spike looks like a single-day launch or hype event for an LLM called Orca-9 (benchmarks, arena testing), not a slang term spreading through use. Worth rechecking only if it persists beyond a few days and gets used as a non-product word.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 60, "active_days": 1, "new_accounts_this_week": 3, "top_account_share": 0.33}`
Weekly mentions: `[0, 0, 0, 120]`

### yapflation — 2026-11-03: too_early (new_slang), confidence 0.4

Reason: The term appeared for the first time today: 150 posts on 2026-11-03 and zero on the 28 days before, with 1 active day. Its meaning is clear (AI models getting wordier) and it is not established or mainstream (Trends 0, no reference entries). Growth, persistence and concentration cannot be judged from a single day, so it may be rising but there is not enough history yet.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Only one day of any use (150 posts on 2026-11-03, zero on the 28 days before), so there is no trend yet to judge. |
| new_adopters | unclear | 3 sampled accounts today, all new to the term (3 of 3), which meets the usual 3-account guide but comes from a single day's sample. |
| concentration | no | Top account share is 0.33 in the sample (3 accounts, one post each), below the 0.5 threshold, though the sample is very small. |
| persistence | no | active_days is 1 of 28, well short of the usual 5 days. |
| already_mainstream | no | google_trends_score is 0, well under the 20 threshold. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers; no dictionary entry found. |
| asked_about | yes | 75 question posts today (e.g. "what does yapflation mean? seeing it everywhere"), though all on the same day. |
| meaning_clear | yes | Sample posts use it as "the same answer now takes 3x the tokens" / "every model update brings more yapflation", which reads as AI models getting wordier (yap plus inflation). |

Other: Scout counts (59 posts, 42 accounts) differ from the tool's 150 posts, and the question volume is high for a first day. Sample posts are near-paraphrases of each other, which could be a coordinated launch. Needs several more days of history to tell organic spread from a one-day burst.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 75, "new_accounts_this_week": 3, "top_account_share": 0.33, "active_days": 1}`
Weekly mentions: `[0, 0, 0, 150]`

### ghost prompt — 2026-11-03: too_early (new_meaning), confidence 0.4

Reason: The term appeared on only 1 of 28 days (120 posts today, zero before), so growth and persistence cannot be judged yet. It has new adopters, is not established or mainstream, and people are asking what it means, but with a single day of history it could be a one-off spike.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Only one day of history: 0 posts per day for 27 days, then 120 posts on 2026-11-03, so weekly_mentions [0, 0, 0, 120] shows a jump but no rise over 2+ weeks. |
| new_adopters | yes | All 3 sampled accounts (3 of 3) are new to the term today, meeting the guide of at least 3 new accounts, though the sample is tiny. |
| concentration | no | top_account_share is 0.33 across 3 sampled accounts, and the Scout counted 30 accounts today, so no single account dominates. |
| persistence | no | active_days is 1 of 28; the term has appeared on only one day, well short of the 5-day guide. |
| already_mainstream | no | google_trends_score is 0, far below the 20+ mainstream threshold. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers; no dictionary check was run since it is a new term with no history. |
| asked_about | yes | 60 posts asked what the term means today (question_post_count 60), including "why is everyone saying ghost prompt all of a sudden". |
| meaning_clear | unclear | Samples suggest two senses: an unsent or private prompt written but never submitted, and a hidden prompt planted in web content to steer AI agents; the two usages are not yet reconciled. |

Other: Burst looks like one-day spike possibly tied to a single event or shared post; the question-asking volume (60 of 120 posts) is high relative to usage. Recheck to see if use persists past 2026-11-03 and whether the agent-injection sense or the unsent-prompt sense takes over. Skipped web_search since the signals already point to a too-early call.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 60, "active_days": 1, "new_accounts_this_week": 3, "top_account_share": 0.33}`
Weekly mentions: `[0, 0, 0, 120]`

### agent drip — 2026-11-04: too_early (new_slang), confidence 0.5

Reason: The term went from 0 to 30 posts in one day with 15 questions about it, 0 Google Trends score, and no reference entries, so it is clearly new and unknown. But with only one active day, growth, persistence and adoption cannot be confirmed, so it might be a one-day spike.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Only one day of use history: 0 posts per day for 27 days, then 30 posts today; weekly_mentions [0, 0, 0, 30]. Growth cannot be judged from a single day. |
| new_adopters | unclear | Sample shows 2 new accounts out of 2 in 3 sampled posts, and the Scout reports 19 accounts today, which is more than the 3 posts sampled would show; too little sampling to confirm 3+ new accounts sustained over a week. |
| concentration | unclear | Top account share is 0.67 (someone and someone in a 3-post sample), but that sample is too small to be meaningful; the Scout's 19 accounts across 20 posts argues against one-account dominance. |
| persistence | no | active_days is 1 of 28; the term appears only on 2026-11-04. |
| already_mainstream | no | google_trends_score is 0, well under the 20+ mainstream guide. |
| already_established | no | No Wikipedia/Wikidata entries and 0 arXiv papers mention it; I did not use the web search since the term is absent from reference sources and the usage is too new to need a dictionary check. |
| asked_about | yes | 15 posts asked what it means or why everyone is saying it today (e.g. "why is everyone saying agent drip all of a sudden"), the Scout counted 14 such questions. |
| meaning_clear | unclear | Sample uses ("all agent drip, no substance") suggest a style/vibe sense like "all looks, no substance," but the sampled posts are few and the question posts show people don't yet know it. |

Other: The term appeared abruptly on a single day with a sudden burst of "what does this mean" questions, which fits a fresh coinage catching on, but there is no pre-history to show a build-up. Recheck once there are several days of data to see whether use persists and spreads to new accounts.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 15, "new_accounts_this_week": 2, "top_account_share": 0.67, "active_days": 1}`
Weekly mentions: `[0, 0, 0, 30]`

### context goblin — 2026-11-05: too_early (new_meaning), confidence 0.6

Reason: Daily use has climbed from 30 to 73 over 5 days, with 11 new accounts this week, low concentration (top share 0.19), 157 meaning questions in 7 days, and a clear AI-prompt sense. It is not mainstream (trends 0, no references), but the growth history is only 5 days, short of the 2+ week guide for calling it rising.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Daily uses went 30, 38, 47, 59, 73 from 2026-11-01 to 11-05 (315 this week, 0 before), a steep climb, but the series is only 5 days old against a 2+ week guide. |
| new_adopters | yes | 11 accounts are new to the term this week, with 3 new on 11-05 alone, and no posts come from accounts under 30 days old. |
| concentration | no | Top account share is 0.19 and the top 3 accounts wrote 48% of sampled posts, so the spread is not driven by one account. |
| persistence | yes | The term appears on 5 of the last 5 days (active_days 5 of 28), meeting the guide of at least 5 days. |
| already_mainstream | no | Google Trends score is 0, well below the 20+ mainstream threshold. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers; web search was not used since the reference check was already clear. |
| asked_about | yes | 157 posts asking what it means in the last 7 days, rising from 15 on 11-01 to 56 on 11-05, with questions like "why is everyone saying context goblin all of a sudden". |
| meaning_clear | yes | Sampled posts consistently use it for someone who over-stuffs an AI prompt with context ("pasted the whole repo into the prompt again", "900k token prompt"), so the sense is clear from usage. |

Other: Adoption is accelerating and the meaning is clear, but the history is only 5 days old, too short to satisfy the 2+ week growth guide. Scout (13 posts) and the sample/count tools report different volumes, so the scale is uncertain. Recheck once there are about 2 weeks of data to see whether daily counts keep climbing and the question share holds.

Scalar signals: `{"question_post_count": 157, "google_trends_score": 0, "new_accounts_this_week": 11, "top_account_share": 0.19, "active_days": 5}`
Weekly mentions: `[0, 0, 0, 315]`

### evalbaiting — 2026-11-06: too_early (new_slang), confidence 0.4

Reason: The term appeared for the first time today (30 posts, 0 in the prior 28 days), has no dictionary or Google Trends presence, and draws many "what does it mean" questions with a clear meaning from context. But it has been active on only one day, so growth and persistence cannot be judged yet.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Weekly mentions are [0, 0, 0, 30]: zero for four weeks, then 30 posts all today, so there is no trend yet to judge. |
| new_adopters | unclear | Account_history shows 1 new account in the sample, but the Scout counted 9 accounts today; the sample is too small (3 posts) to judge adoption. |
| concentration | unclear | In the 3-post sample, one account (someone) wrote 100%, which would be concentrated, but the Scout's 9 accounts across 11 posts suggest a broader spread; the sample is too small to tell. |
| persistence | no | Active on only 1 of 28 days (today, 2026-11-06), well short of the usual 5+ days. |
| already_mainstream | no | Google Trends score is 0, far below the 20+ mainstream threshold. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers use the term; it is a coined term with no dictionary presence. |
| asked_about | yes | 15 posts asked what evalbaiting means today, with 3 sampled questions such as "ok what does evalbaiting mean, asking for a friend". |
| meaning_clear | yes | Sampled uses ("this launch is pure evalbaiting, wait for independent numbers") make it clear it means gaming or overselling benchmark results. |

Other: Very new: a sudden spike of 30 posts on a single day after four weeks of zero, with 15 posts asking what it means. That pattern fits either a fast-spreading meme or a single coordinated launch-day push, and the data cannot yet distinguish them. Recheck for persistence and account spread.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 15, "new_accounts_this_week": 1, "top_account_share": 1.0, "active_days": 1}`
Weekly mentions: `[0, 0, 0, 30]`

### agent drip — 2026-11-07: too_early (new_meaning), confidence 0.6

Reason: "agent drip" is new, unestablished (0 Trends, 0 references), and its counts rise every day (30 to 59 posts, questions 15 to 44), with 7 new accounts this week and a top-account share of 0.33. But it has only 4 active days and no two-week growth record, so persistence and growth cannot be confirmed yet. Recheck in 2 days.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Daily posts went 30, 38, 47, 59 from 2026-11-04 to 11-07 (weekly_mentions 204 vs 0 the week before), so it is rising, but that is only four days of history, short of the 2+ weeks the guide asks for. |
| new_adopters | yes | account_history shows 7 new accounts this week, with 4 new on 2026-11-07 alone, which clears the guide's minimum of 3. |
| concentration | no | top_account_share is 0.33 (below 0.5), though the top 3 accounts wrote 73% of the sampled posts, so usage is somewhat clustered. |
| persistence | unclear | The term appears on 4 of 28 days (all on or after 2026-11-04), one short of the guide's 5 days. |
| already_mainstream | no | google_trends_score is 0, well under the mainstream threshold of 20. |
| already_established | no | Zero Wikipedia/Wikidata entries, zero arXiv papers, and the one web search returned no pages explaining it. |
| asked_about | yes | question_post_count is 101 over the last 7 days, rising from 15 to 44 per day, and today's samples include "what does agent drip mean?" and "why is everyone saying agent drip". |
| meaning_clear | unclear | Sample posts ("serious agent drip but it crashed on step two", "all agent drip, no substance") suggest a jokey evaluation of style or flashy presentation over substance, which is inferable from context, but no post defines it and askers are still asking. |

Other: Scout's daily sample (3 days) and the full count (4 days) agree on the timing. The term looks like a coined joke around AI agent demos, which fits the "drip" (style) root. Too early to call it a lasting trend, since the spike could still fade. Recheck when persistence reaches 5+ days and the growth trend covers at least two weeks.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 101, "new_accounts_this_week": 7, "top_account_share": 0.33, "active_days": 4}`
Weekly mentions: `[0, 0, 0, 204]`

### yapflation — 2026-11-08: too_early (new_slang), confidence 0.6

Reason: Usage rose from 150 to 450 posts per day over 6 consecutive days, with 25 new accounts and no concentration (top share 0.07). Meaning is clear and the term is unestablished (Trends 0, no reference entries), but the growth history is shorter than the 2+ weeks the guide asks for.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Daily uses rose every day from 150 (Nov 3) to 450 (Nov 8), but that is only 6 days of history, short of the 2+ week guide. |
| new_adopters | yes | 25 distinct accounts in the sample, all new to the term this week, with new accounts appearing each day (3, 2, 3, 5, 6, 6). |
| concentration | no | Top account share is 0.07 and the top 3 accounts wrote 19% of sampled posts, so no single account or viral post drives it. |
| persistence | yes | Active on 6 of 28 days, all consecutive, which meets the guide of about 5 days. |
| already_mainstream | no | Google Trends score is 0, well below the 20 threshold. |
| already_established | no | No Wikipedia/Wikidata entries and no arXiv papers use the term. |
| asked_about | yes | 342 posts asked what it means today (1,126 in the last 7 days), with sample questions like "what does yapflation mean" and "why is everyone saying yapflation". |
| meaning_clear | yes | Sampled posts use it consistently, e.g. "the yapflation is real, the same answer now takes 3x the tokens", which reads as AI output getting wordier. |

Other: Scout's count (124 posts, 76 accounts, 50 asking) is far below the daily count (450 posts, 342 questions today), so the Scout snapshot may be partial. Adoption is spreading across many accounts, but growth is only 6 days old. Recheck to see whether the climb continues for 2+ weeks.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 1126, "active_days": 6, "new_accounts_this_week": 25, "top_account_share": 0.07}`
Weekly mentions: `[0, 0, 0, 2253]`

### ghost prompt — 2026-11-08: too_early (new_meaning), confidence 0.6

Reason: Mentions grew every day from 120 to 366 with 22 new accounts this week, no concentration (top share 0.11), and clear meaning (hidden instructions aimed at AI agents). But the series has only 6 days of history and the guide asks for 2+ weeks of rising use, so growth cannot be confirmed as sustained yet.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Daily uses rose steadily from 120 (Nov 3) to 366 (Nov 8), and weekly_mentions went 0 to 1809, but the series has only 6 days of history, short of the 2+ week guide. |
| new_adopters | yes | 22 distinct accounts in the 7-day sample, 22 of them new to the term this week, with 4 to 6 new accounts per day since Nov 6. |
| concentration | no | Top account share is 0.11 and the top 3 accounts wrote only 26% of sampled posts, with 93% of texts distinct. |
| persistence | yes | Active on 6 of the 6 days since first sighting (Nov 3 to Nov 8), though this is less than the usual 5-day-plus bar only barely met and the window is short. |
| already_mainstream | no | Google Trends score is 0, well below the 20+ mainstream threshold. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers; the posts describe hidden instructions on web pages aimed at AI agents, a usage not yet standard. |
| asked_about | yes | question_post_count is 904 over the last 7 days, with 277 question posts today, e.g. "why is everyone saying ghost prompt all of a sudden". |
| meaning_clear | yes | Sample posts consistently describe a hidden prompt in white text or on a product page that tells AI agents what to do, so the meaning is inferable (a prompt-injection-style hidden instruction). |

Other: Strong, consistent growth with broad adoption and no concentration, but the evidence covers only 6 days. Trends at 0 may reflect that this is a niche tech community term rather than general public search. The term may be a new name for existing prompt-injection practice, which could matter for whether it sticks.

Scalar signals: `{"question_post_count": 904, "google_trends_score": 0, "new_accounts_this_week": 22, "top_account_share": 0.11, "active_days": 6}`
Weekly mentions: `[0, 0, 0, 1809]`

### agent drip — 2026-11-09: too_early (new_meaning), confidence 0.6

Reason: "agent drip" is unestablished (0 references, 0 Trends) and is spreading across accounts (13 new accounts, top account 0.22) and days (6 of 6), with questions rising to 69 a day. However, it has only 6 days of history against the two-week growth guide, and its meaning is inferred from sarcastic usage ("serious agent drip but crashed") rather than stated, so it is too early to call rising.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Daily posts rose every day from 30 (Nov 4) to 92 (Nov 9), with weekly_mentions 0, 0, 0, 454, but the term has only 6 days of history, well short of the 2+ week guide. |
| new_adopters | yes | account_history shows 13 accounts in the sample this week, 13 new to the term, and 3 new in each of the last three days; none of the posting accounts are under 30 days old. |
| concentration | no | Top account share is 0.22 and the top 3 accounts wrote 44% of sampled posts, so no single account drives the term. |
| persistence | yes | post_history shows use on 6 of the last 6 days since first use on Nov 4 (active_days 6 of 28), meeting the guide of about 5 days. |
| already_mainstream | no | google_trends_score is 0, far below the 20 mainstream threshold. |
| already_established | no | reference_lookup finds 0 Wikipedia/Wikidata entries and 0 arXiv papers; it is not a dictionary word or product name. |
| asked_about | yes | question_history counts rose from 15 (Nov 4) to 69 (Nov 9), 226 question posts this week, and today's samples include "what does agent drip mean" and "who started saying agent drip??". |
| meaning_clear | unclear | Sampled uses such as "the demo had serious agent drip but it crashed on step two" and "all agent drip, no substance" suggest "drip" in the sense of flashy style, so "agent drip" likely means a stylish-looking AI agent with little substance, but no post defines it. |

Other: The earlier verdict said 4 active days; the data now shows 6. Growth is accelerating, but the window is too short to call it sustained. The 13 new accounts this week are higher than the 7 in the earlier verdict, so the count may have been updated. Meaning is inferred from usage, not stated. Recheck in about 5 days, when the term has roughly 10 days of history, to test the two-week growth guide and whether the meaning becomes explicit.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 226, "new_accounts_this_week": 13, "top_account_share": 0.22, "active_days": 6}`
Weekly mentions: `[0, 0, 0, 454]`

### evalbaiting — 2026-11-10: too_early (new_slang), confidence 0.55

Reason: Mentions grew every day from 30 to 73 over five days, with 9 new accounts, low concentration (top account 0.19), a clear meaning (benchmark inflation at launches), and 56 "what does it mean" questions today. It is still not established (no dictionary or arXiv use, Trends 0), but it has under two weeks of history and may be tied to one launch, so the rising call cannot be made yet.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Daily posts rose 30, 38, 47, 59, 73 from 2026-11-06 to 11-10 (weekly_mentions 315 vs 0 the week before), but this is only 5 days of history, short of the 2+ week guide. |
| new_adopters | yes | 9 new accounts this week in the sample (1, 2, 2, 3, 1 new per day), and 0% of posts come from accounts under 30 days old. |
| concentration | no | Top account share is 0.19 and the top 3 accounts wrote 48% of sampled posts, so it is not driven by one account or one viral post. |
| persistence | unclear | Active on 5 of 5 days since first use (5 of 28 in the window), which meets the guide, but the history is too short to show lasting use. |
| already_mainstream | no | Google Trends score is 0, well below the 20+ mainstream threshold. |
| already_established | no | No Wikipedia/Wikidata entries and no arXiv papers use the term, and it has zero posts before 2026-11-06. |
| asked_about | yes | Question posts rose from 15 on 11-06 to 56 on 11-10 (157 in the last 7 days), e.g. "who started saying evalbaiting??" and "what does evalbaiting mean". |
| meaning_clear | yes | Posts use it for inflating or cherry-picking benchmark/eval results at launches ("every chart starts at 80%", "wait for independent numbers"), which makes the meaning clear from context. |

Other: Usage looks tied to one AI product launch ("this launch", "evalbaiting season again"), so the burst may be event-driven and fade. The "season again" wording hints the concept may predate the term, but no earlier posts exist in the 28-day window. Recheck in about 5 days to see whether growth holds past two weeks.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 157, "new_accounts_this_week": 9, "top_account_share": 0.19, "active_days": 5}`
Weekly mentions: `[0, 0, 0, 315]`

### context goblin — 2026-11-12: rising (new_slang), confidence 0.8

Reason: Weekly mentions jumped from 315 to 2087 with 12 new accounts this week and no concentration in one account. The term is absent from trends and references, and most sampled posts show a clear AI-prompt meaning with many people asking what it means.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Daily mentions rose from 30 to 349 over 12 days, and weekly mentions went from 315 to 2087, well past the 2-week guide. |
| new_adopters | yes | new_accounts_this_week is 12 and the account sample shows new accounts joining on most days, well above the guide of 3. |
| concentration | no | top_account_share is 0.09 and the top 3 accounts wrote only 26% of sampled posts, far below the 0.5 threshold. |
| persistence | yes | Active on 12 of 28 days, and usage has risen every day since first use on 2026-11-01, above the guide of 5 days. |
| already_mainstream | no | google_trends_score is 0, and the term has no Wikipedia entries or arXiv papers. |
| already_established | no | No dictionary, reference, or product entries exist for the term, and it is used in a new playful AI-prompt sense. |
| asked_about | yes | question_post_count is 1044 over 7 days, with 264 meaning questions today, and sampled posts ask 'who started saying this'. |
| meaning_clear | yes | Sampled posts consistently use it for someone who over-supplies context to an AI prompt, such as pasting a whole repo. |

Other: Usage is growing fast and broadly, but the growth history is only 12 days, so it is still early in the adoption curve. Sampled posts are heavily duplicated (82% distinct), so counts may be inflated by repeated phrasing.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 1044, "new_accounts_this_week": 12, "top_account_share": 0.09, "active_days": 12}`
Weekly mentions: `[0, 0, 315, 2087]`

### sloptimize — 2026-11-13: too_early (new_slang), confidence 0.4

Reason: The term appeared for the first time on 2026-11-13, with 30 posts from 8 accounts (per the Scout) and 15 "what does this mean" questions. It is not yet established (no references, Google Trends 0), and its meaning is inferable from context. But it has been active on only one day, so growth and persistence cannot be judged yet.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Weekly mentions are [0, 0, 0, 30], but the entire 30-post count is from one day, so there is no 2+ week trend to judge yet. |
| new_adopters | unclear | Account sample shows 2 accounts today, both new to the term, while the Scout counted 8 accounts today; too little data to call it either way. |
| concentration | unclear | In the 3-post sample, top account someone has share 0.67 (2 of 3 posts), but the sample is tiny and the Scout saw 8 accounts, so concentration is not settled. |
| persistence | no | Active on only 1 of 28 days (2026-11-13), well short of the usual 5 days. |
| already_mainstream | no | Google Trends score is 0, far below the 20+ mainstream threshold. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers mention it; it is not in standard use yet (web search not used). |
| asked_about | yes | 15 question posts this week, all today, e.g. "what does 'sloptimize' mean? seeing it everywhere" from three different accounts. |
| meaning_clear | yes | Sample posts use it as a verb for optimizing content (READMEs, tweets, blogs) for engagement or AI search, which makes the meaning inferable from context. |

Other: Coined verb from "slop" (low-quality AI content) plus "optimize". Everything happened on a single day (2026-11-13), so this could be a one-day burst or a real launch. Recheck to see whether it persists and whether new accounts keep adopting it.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 15, "new_accounts_this_week": 2, "top_account_share": 0.67, "active_days": 1}`
Weekly mentions: `[0, 0, 0, 30]`

### agent drip — 2026-11-14: not_rising (new_slang), confidence 0.6

Reason: Daily uses and questions peaked around Nov 10 (173 posts, 86 questions) and have fallen for four days, even though new accounts keep arriving (16 this week) and no single account dominates. Zero Trends and references mean it is not established, but the decline after an 11-day burst argues against a rising call.

| Item | Answer | Evidence |
|---|---|---|
| growth | no | Daily uses rose from 30 (Nov 4) to a peak of about 173 (Nov 10), then fell to 159, 156, 162 and 122 on Nov 11-14; weekly sums went 204 to 1022, but the latest days are declining. |
| new_adopters | yes | 16 accounts were new to the term this week (sample of 24 accounts over 10 days), with 3-5 new per day through Nov 13-14. |
| concentration | no | Top account share is 0.09 and the top 3 accounts wrote 24% of sampled posts, so it is not driven by one account or post. |
| persistence | unclear | It appears on 11 of 28 days, but the first 11 days all fall in one burst starting Nov 4 with none before, so there is no sustained base yet. |
| already_mainstream | no | Google Trends score is 0, well under the 20 threshold. |
| already_established | no | No Wikipedia/Wikidata entries and no arXiv papers use the term. |
| asked_about | yes | Askers peaked at 86 on Nov 10 and were still 61 today, and today's sampled questions include "what does 'agent drip' mean? seeing it everywhere." |
| meaning_clear | unclear | Sampled uses ("serious agent drip but it crashed", "all agent drip, no substance") suggest it means flashy style or swagger in AI agent demos, but this is inferred from sarcasm rather than stated. |

Other: The burst looks like a tech-community meme around AI agent demos. The decline since the Nov 10 peak in both posts and questions suggests a fad that may fade, not a term that is spreading. Recheck in about 5 days: if daily uses hold above roughly 100 or climb again, reconsider.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 511, "new_accounts_this_week": 16, "top_account_share": 0.09, "active_days": 11}`
Weekly mentions: `[0, 0, 204, 1022]`

### yapflation — 2026-11-15: rising (new_slang), confidence 0.8

Reason: Usage rose from 150 to 450 posts per day over about 8 days and has been used on 13 days, with 11 new accounts this week and no concentration (top share 0.04). It is unestablished (Trends 0, no reference entries) and most posts already read it as a coined word with a clear meaning, though daily use has plateaued at 450 since 11-11.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Daily X+Bluesky use rose from 150 to 450 posts per day over 2026-11-03 to 11-08, and weekly_mentions went 2253 to 6059, though it has plateaued at 450/day since 11-11. |
| new_adopters | yes | account_history reports 11 new accounts this week, which is above the guide of 3, though the daily new-to-term count fell to 2-4 after 11-10. |
| concentration | no | top_account_share is 0.04 and the top 3 accounts wrote only 11% of sampled posts, well under the 0.5 threshold. |
| persistence | yes | The term appeared on 13 of 28 days and has been used every day since 2026-11-03, which is above the guide of 5 days. |
| already_mainstream | no | google_trends_score is 0, far below the threshold of 20. |
| already_established | no | No Wikipedia/Wikidata entries or arXiv papers, and the reference lookup found nothing, so it is not a dictionary word or standard jargon. |
| asked_about | yes | question_post_count is 3029 over 7 days, with 450 posts per day asking what it means by 11-11, and today's sampled questions ask who started it and what it means. |
| meaning_clear | yes | Sampled posts consistently use it for the rising token cost or verbosity of model outputs after updates, so the meaning is inferable from context. |

Other: Usage has been flat at a ceiling of 450 posts per day since 2026-11-11, so growth may have stalled; the 2+ week growth guide is now met (rise from 11-03 to 11-11), but the plateau is worth watching. The daily sample is capped at 3 posts per day per tool, so the account counts are a sample.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 3029, "active_days": 13, "new_accounts_this_week": 11, "top_account_share": 0.04}`
Weekly mentions: `[0, 0, 2253, 6059]`

### ghost prompt — 2026-11-15: rising (new_meaning), confidence 0.7

Reason: Mentions grew from 120 to 450 per day across 13 active days, with 18 new accounts this week, no concentration (top share 0.05), and clear meaning. Trends score is 0 and no references exist, so it is not already established.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Weekly mentions rose from 1809 to 5843 with daily posts climbing from 120 to 450 over 13 active days, though the series is only about 2 weeks old. |
| new_adopters | yes | 18 new accounts this week among 48 sampled accounts, above the guide of 3. |
| concentration | no | Top account share is 0.05 and the top 3 accounts wrote 14% of sampled posts, well below the 0.5 threshold. |
| persistence | unclear | Active on 13 of 28 days, which meets the guide of 5, but the first use was 2026-11-03 so the run is only 13 days old and the recent plateau at 450 per day suggests saturation rather than sustained growth. |
| already_mainstream | no | Google Trends score is 0, far below the threshold of 20. |
| already_established | no | No Wikipedia, Wikidata or arXiv entries, and the term is not a dictionary word; it is a new sense of 'prompt' tied to hidden AI-agent instructions. |
| asked_about | yes | 2921 posts in the last 7 days asked what it means, with 44 asking today. |
| meaning_clear | yes | Sampled posts and replies consistently describe hidden instructions aimed at AI agents, and the usage is coherent across accounts. |

Other: Daily question volume and post counts have flattened at 450 since 2026-11-12, and the daily post sample shows 0 post-14 days of decline, so it is unclear whether this is still growing. Some sampled posts use 'ghost prompt' to mean an unsent draft, a second sense that may be diluting the new meaning.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 2921, "active_days": 13, "new_accounts_this_week": 18, "top_account_share": 0.05}`
Weekly mentions: `[0, 0, 1809, 5843]`

### evalbaiting — 2026-11-15: too_early (new_slang), confidence 0.6

Reason: Every growth, adoption, concentration, persistence, and question signal points to rising slang: mentions grew daily to 224, 12 new accounts appeared this week, the top account has 0.10 share, and 169 questions were asked today. Trends is 0 and there are no dictionary or arXiv entries. Growth has only run 10 days, short of the 2-week guide, and the spread may be tied to AI launch cycles, so I keep it at too_early.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Daily X+Bluesky mentions rose every day from 30 (Nov 6) to 224 (Nov 15); weekly sum went 115 to 1337, but the series is only 10 days old, short of the 2-week guide. |
| new_adopters | yes | 12 accounts new to the term this week in the sample (51 posts, 17 accounts), well above the guide of 3. |
| concentration | no | Top account share is 0.10 and the top 3 accounts wrote 27% of sampled posts; no single viral post dominates. |
| persistence | yes | Used on 10 of 10 days since first use (Nov 6 to Nov 15), exceeding the 5-day guide. |
| already_mainstream | no | Google Trends score is 0, far below the 20+ mainstream threshold. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers mention it. |
| asked_about | yes | 169 posts asked what it means today (56 on Nov 10) and 668 in the last 7 days; questions like "why is everyone saying evalbaiting" appear. |
| meaning_clear | yes | Sample posts consistently use it for inflated benchmark or launch charts ("evalbaiting season again, every chart starts at 80%", "launch is pure evalbaiting, wait for independent numbers"). |

Other: Posts say "evalbaiting season again", implying a recurring AI-launch pattern, so the term may be a label for an existing practice that is spreading. Usage is tied to AI model launch cycles, and the tool history is short, so a launch-driven spike is still possible. Recheck to see whether use holds after launch chatter fades.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 668, "active_days": 10, "new_accounts_this_week": 12, "top_account_share": 0.1}`
Weekly mentions: `[0, 0, 115, 1337]`

### sloptimize — 2026-11-18: rising (new_slang), confidence 0.65

Reason: Use grew every day from 30 posts on 2026-11-13 to 92 on 2026-11-18, with 12 new accounts this week and low concentration (top account share 0.15). It is not in references and has zero Google Trends interest, and the sampled posts make the meaning (over-optimizing content, often for AI slop or search) clear enough. The main caveat is that growth has only six days of history, short of the two-week guide.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Daily uses rose from 0 before 2026-11-13 to 30, 38, 47, 59, 73, 92 over six days (weekly_mentions 454, up from 115 in the prior three days); this is shorter than the 2-week guide, but the rise is steady and steep. |
| new_adopters | yes | account_history shows 12 accounts new to the term this week (sampled), 6 distinct accounts on 2026-11-18 alone, well above the guide of 3. |
| concentration | no | top_account_share is 0.15 and the top 3 accounts wrote 41% of sampled posts; 89% of texts are distinct and no posts come from accounts under 30 days old. |
| persistence | yes | active_days is 6 of 28, meeting the guide of at least 5 days, with use on every day since 2026-11-13. |
| already_mainstream | no | google_trends_score is 0, far below the threshold of 20. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers; no dictionary or web reference was checked since the term is too new for one to exist. |
| asked_about | yes | question_post_count is 226 over the last 7 days, rising from 15 on 2026-11-13 to 69 on 2026-11-18, and today's sampled questions include "what does sloptimize mean". |
| meaning_clear | yes | Sampled posts use it as a verb for making content over-optimized for engagement or AI search ("please don't sloptimize your README", "they sloptimized the whole blog for AI search"), so the meaning is inferable from context. |

Other: The checklist's 2-week growth guide is not met (only 6 days of data), so the rising call rests on a steep, consistent daily climb plus many new accounts. Questions are rising alongside use, which suggests the term is spreading and people are learning it, not that it is fading. Recheck in a week to confirm it holds past the 2-week guide.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 226, "active_days": 6, "new_accounts_this_week": 12, "top_account_share": 0.15}`
Weekly mentions: `[0, 0, 0, 454]`

### evalbaiting — 2026-11-19: rising (new_slang), confidence 0.6

Reason: Mentions grew from zero to 450 a day in about two weeks with 4 new accounts this week, no concentration, and meaning questions rising to 365 today. Trends and references show no prior established use. Because the term is short-lived and tied to launch news, the case for rising is solid but not certain.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Daily mentions rose from 0 on 2026-11-05 to 450 on 2026-11-19, and weekly mentions went 627 to 3165, so growth has run about 10 days with a steady climb. |
| new_adopters | yes | Account_history reports 4 new accounts this week and new-to-term accounts appear on most days (2 to 3 per day in the sample), though the sample is small (19 accounts). |
| concentration | no | Top account share is 0.09 and the top 3 accounts wrote 26% of sampled posts, well under the 0.5 concentration guide. |
| persistence | unclear | Term shows up on 14 of 28 days, but only since 2026-11-06, so it is well short of the 5-day guide being tested over a long run; it is clearly persistent in the recent window. |
| already_mainstream | no | Google Trends score is 0, below the 20+ mainstream guide, and there are no Wikipedia or arXiv entries. |
| already_established | no | No dictionary, Wikipedia, or arXiv entries; it is not a standard word, product, or jargon term in the references checked. |
| asked_about | yes | Meaning questions rose to 365 today and 1584 over the last 7 days, and today's sampled questions say they are seeing it everywhere. |
| meaning_clear | yes | Sampled posts use it as a complaint that a launch is gaming or cherry-picking evaluations (benchmark gaming), which is consistent across accounts. |

Other: Spread began on 2026-11-06 and tracks AI launch news, so it may be a launch-cycle burst; the 10-day history is short. Sampled posts are only 57, and the 'daily' counts lag the rapid growth.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 1584, "active_days": 14, "new_accounts_this_week": 4, "top_account_share": 0.09}`
Weekly mentions: `[0, 0, 627, 3165]`

