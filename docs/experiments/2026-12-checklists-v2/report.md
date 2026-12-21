# Checklist run: generated tables

## Versions

| Agent | Checklist | Knobs | Knob values |
|---|---|---|---|
| investigator | investigator_v2 | knobs_v2 | `{"min_growth_ratio": 2, "min_new_accounts": 3, "max_top_share": 0.5, "min_active_days": 5, "mainstream_trends": 20}` |
| scout | scout_v1 | knobs_v2 | `{"novelty_min": 5, "min_posts": 3, "min_accounts": 2}` |

## Against the answer key

Status (day of the last status change). `-` = never became a candidate.

| Term | Expected | Baseline | Checklist run | Right? |
|---|---|---|---|---|
| context goblin | rising: new slang | context goblin: published (11-04) | context goblin: published (11-04) | yes |
| evalbaiting | rising: new slang | evalbaiting: published (11-09) | evalbaiting: published (11-11) | yes |
| sloptimize | rising: new slang (too early on its first days) | sloptimize: published (11-16) | sloptimize: published (11-17) | yes |
| vibe fork | too_early: brand new on day 20 | - | - | yes |
| agent drip | rising early, then fizzles after ~day 9 (not_rising if judged late) | agent drip: published (11-07) | agent drip: published (11-07) | yes |
| yapflation | rising: viral new slang | yapflation: published (11-06) | yapflation: published (11-08) | yes |
| ghost prompt | rising, with two competing meanings (expect other_senses, lower confidence) | ghost prompt: published (11-06) | ghost prompt: published (11-06) | yes |
| orca-9 | not_rising: a model codename (product or name) | orca-9: not_rising (11-02) | orca-9: not_rising (11-08) | yes |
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

**19 of 19 right.** (Never a candidate counts as right for a not_rising trap, and as right for vibe fork, which starts on day 21.)

## First publish day: baseline vs the earlier checklist run vs this run

| Term | baseline | earlier checklist run | this run |
|---|---|---|---|
| context goblin | 11-04 | 11-12 | 11-04 |
| evalbaiting | 11-09 | 11-19 | 11-11 |
| sloptimize | 11-16 | 11-18 | 11-17 |
| agent drip | 11-07 | - | 11-07 |
| yapflation | 11-06 | 11-15 | 11-08 |
| ghost prompt | 11-06 | 11-15 | 11-06 |

## Every term the checklist run judged

| Term | First seen | Verdicts (day: verdict, confidence) | Final | Baseline final |
|---|---|---|---|---|
| context goblin | 11-01 | 11-01: too_early 0.50; 11-04: rising 0.70 | published (11-04) | published (11-04) |
| yolo run | 11-01 | 11-01: not_rising 0.80 | not_rising (11-01) | not_rising (11-01) |
| sparse grafting | 11-02 | 11-02: not_rising 0.70 | not_rising (11-02) | not_rising (11-02) |
| ghost prompt | 11-03 | 11-03: too_early 0.40; 11-06: rising 0.72 | published (11-06) | published (11-06) |
| yapflation | 11-03 | 11-03: too_early 0.40; 11-08: rising 0.75 | published (11-08) | published (11-06) |
| agent drip | 11-04 | 11-04: too_early 0.40; 11-07: rising 0.60 | published (11-07) | published (11-07) |
| evalbaiting | 11-06 | 11-06: too_early 0.40; 11-11: rising 0.85 | published (11-11) | published (11-09) |
| orca-9 | 11-08 | 11-08: not_rising 0.70 | not_rising (11-08) | not_rising (11-02) |
| sloptimize | 11-13 | 11-13: too_early 0.40; 11-17: rising 0.80 | published (11-17) | published (11-16) |

In the baseline but never a candidate here: $gptcoin, 7b, 900k, api, arena, benchmarks are saturated, we need harder ones, evals, fine-tuning, gptcoin, halucinating, lgtm, lora, moe, open weights, prompt caching, quillmesh, retrieval, rizz, rlhf, sloptimized, sota, tensored, white text.

- checklist run: 9 terms, 3 not_rising, 6 published
- baseline: 32 terms, 24 not_rising, 6 published, 2 too_early

## LLM calls and tokens (Haiku 5.5)

| Step | Calls (base → run) | Input tokens | Output tokens |
|---|---|---|---|
| decoder | 14 → 19 | 40,501 → 59,038 | 6,307 → 7,159 |
| decoder_final | 3 → 1 | 11,272 → 3,553 | 1,071 → 481 |
| investigator | 111 → 33 | 307,133 → 172,128 | 40,889 → 28,371 |
| safety | 10 → 7 | 7,971 → 4,878 | 1,851 → 663 |
| scout | 53 → 53 | 211,412 → 366,477 | 62,749 → 118,670 |
| **total** | 191 → 113 | 578,289 → 606,074 | 112,867 → 155,344 |

## Scout per day

| Day | Terms picked | candidate | not_candidate | not in phrase table | Planted terms in the posts but not a candidate |
|---|---|---|---|---|---|
| 11-01 | 7 | 2 | 5 | 1 | - |
| 11-02 | 5 | 2 | 3 | 1 | orca-9 |
| 11-03 | 9 | 3 | 4 | 1 | orca-9, sparse grafting |
| 11-04 | 13 | 6 | 3 | 3 | orca-9 |
| 11-05 | 10 | 4 | 3 | 4 | orca-9, sparse grafting |
| 11-06 | 15 | 5 | 3 | 3 | orca-9, sparse grafting |
| 11-07 | 18 | 7 | 2 | 5 | orca-9 |
| 11-08 | 16 | 7 | 1 | 6 | - |
| 11-09 | 16 | 6 | 2 | 8 | orca-9 |
| 11-10 | 16 | 6 | 0 | 10 | orca-9 |
| 11-11 | 18 | 6 | 4 | 16 | orca-9, sparse grafting |
| 11-12 | 18 | 6 | 2 | 15 | orca-9 |
| 11-13 | 18 | 7 | 3 | 15 | orca-9 |
| 11-14 | 16 | 6 | 1 | 11 | orca-9, sparse grafting |
| 11-15 | 19 | 6 | 2 | 13 | agent drip, orca-9 |
| 11-16 | 17 | 7 | 1 | 11 | orca-9 |
| 11-17 | 17 | 7 | 2 | 14 | orca-9 |
| 11-18 | 20 | 6 | 4 | 16 | agent drip, orca-9 |
| 11-19 | 18 | 5 | 3 | 15 | agent drip, orca-9, sparse grafting |
| 11-20 | 14 | 5 | 0 | 11 | orca-9, sparse grafting |

### Every term the Scout marked not_candidate

| Day | Term | Signals | Reason |
|---|---|---|---|
| 11-01 | rlhf | novelty None, 70 posts, 70 accounts | Established ML term; the sudden interest reflects a trend, not new slang. |
| 11-01 | lgtm | novelty None, 69 posts, 69 accounts | Well-known code review term rather than new slang. |
| 11-01 | sota | novelty None, 73 posts, 73 accounts | Standard ML term, not new slang. |
| 11-01 | moe | novelty None, 66 posts, 66 accounts | Established technical term, not new slang. |
| 11-01 | rizz | novelty None, 49 posts, 49 accounts | Already established internet slang rather than a newly emerging term. |
| 11-02 | rizz | novelty None, 39 posts, 38 accounts | Established internet slang, so it is probably not a new term for AI Twitter. |
| 11-02 | orca-9 | novelty None, 47 posts, 41 accounts | Looks like a product or model name, which the junk criteria exclude. |
| 11-02 | yolo run | novelty None, 55 posts, 55 accounts | Probably established ML jargon for a high-risk training run, not new slang. |
| 11-03 | orca-9 | novelty None, 62 posts, 52 accounts | Probably a product or model name, which the junk rule excludes. |
| 11-03 | sparse grafting | novelty None, 61 posts, 50 accounts | Looks like a technical term for a named method, not slang. |
| 11-03 | orca-9 | novelty None, 62 posts, 52 accounts | Model name, not slang. |
| 11-03 | sparse grafting | novelty None, 61 posts, 50 accounts | Technical method name rather than slang. |
| 11-04 | orca-9 | novelty None, 73 posts, 57 accounts | Probably a product or model version name rather than slang. |
| 11-04 | sparse grafting | novelty None, 64 posts, 58 accounts | Looks like a technical method name rather than new slang. |
| 11-04 | orca-9 | novelty None, 73 posts, 57 accounts | Product/model name, not slang. |
| 11-05 | orca-9 | novelty None, 90 posts, 68 accounts | Likely a product or model name. |
| 11-05 | sota | novelty None, 35 posts, 35 accounts | Established term, not new slang. |
| 11-05 | orca-9 | novelty None, 90 posts, 68 accounts | Product or model name, not slang. |
| 11-06 | orca-9 | novelty None, 112 posts, 80 accounts | Model or version name, so it is product junk rather than slang. |
| 11-06 | sparse grafting | novelty None, 91 posts, 75 accounts | Probably a technical method name rather than new slang. |
| 11-06 | sparse grafting | novelty None, 91 posts, 75 accounts | Looks like a technical method name used in paper discussion rather than slang. |
| 11-07 | orca-9 | novelty None, 98 posts, 73 accounts | Product or version name, not slang. |
| 11-07 | sparse grafting | novelty None, 114 posts, 92 accounts | Reads as a technical method name rather than new slang. |
| 11-08 | orca-9 | novelty 84.0, 106 posts, 84 accounts | Looks like a product name with a version number. |
| 11-09 | sparse grafting | novelty 3.2, 104 posts, 72 accounts | Frequent and asked about, but it looks like technical jargon rather than slang. |
| 11-09 | sparse grafting | novelty 3.2, 104 posts, 72 accounts | Appears to be a named technique, not informal slang. |
| 11-11 | sparse grafting | novelty 2.1, 99 posts, 73 accounts | Looks like a real technical term rather than slang. |
| 11-11 | orca-9 | novelty 2.2, 109 posts, 84 accounts | A product or model name rather than slang. |
| 11-11 | orca-9 | novelty 2.2, 109 posts, 84 accounts | Probably a product or model name rather than slang. |
| 11-11 | sparse grafting | novelty 2.1, 99 posts, 73 accounts | Heavily repeated but appears to be a technical method name. |
| 11-12 | orca-9 | novelty 1.9, 102 posts, 68 accounts | Model name rather than slang. |
| 11-12 | orca-9 | novelty 1.9, 102 posts, 68 accounts | A product or model name, not slang. |
| 11-13 | orca-9 | novelty 1.6, 100 posts, 80 accounts | Product or model name, not slang. |
| 11-13 | orca-9 | novelty 1.6, 100 posts, 80 accounts | A product or model name, not slang. |
| 11-13 | sparse grafting | novelty 1.6, 82 posts, 62 accounts | Probably a real technical term rather than new slang. |
| 11-14 | orca-9 | novelty 1.5, 105 posts, 77 accounts | Probably a product name, so it is not slang. |
| 11-15 | sparse grafting | novelty 1.3, 102 posts, 83 accounts | Probably a genuine technical method name, not slang. |
| 11-15 | orca-9 | novelty 1.4, 106 posts, 79 accounts | A product name, not slang. |
| 11-16 | orca-9 | novelty 1.3, 80 posts, 56 accounts | Likely a model or product name rather than slang. |
| 11-17 | orca-9 | novelty 1.3, 90 posts, 65 accounts | Probably a model or product name rather than slang. |
| 11-17 | rlhf | novelty 0.6, 24 posts, 24 accounts | Established technical term, not new slang. |
| 11-18 | sparse grafting | novelty 1.2, 80 posts, 68 accounts | Looks like a technical term, not slang. |
| 11-18 | orca-9 | novelty 1.2, 69 posts, 56 accounts | A product or model name, not slang. |
| 11-18 | orca-9 | novelty 1.2, 69 posts, 56 accounts | Product name rather than slang. |
| 11-18 | sparse grafting | novelty 1.2, 80 posts, 68 accounts | Technical jargon, not slang. |
| 11-19 | sparse grafting | novelty 1.1, 96 posts, 77 accounts | Looks more like a technical term than new slang. |
| 11-19 | orca-9 | novelty 1.1, 97 posts, 65 accounts | Model name, not slang. |
| 11-19 | sparse grafting | novelty 1.1, 96 posts, 77 accounts | Looks like a technical name rather than slang. |

## Scout: how each item was answered (300 checklists)

| Item | yes | no | unclear | skipped |
|---|---|---|---|---|
| novelty | 98 | 2 | 110 | 90 |
| repeated | 268 | 1 | 31 | 0 |
| multiple_accounts | 179 | 0 | 105 | 16 |
| context_clues | 197 | 96 | 6 | 1 |
| new_meaning | 208 | 25 | 57 | 10 |
| not_junk | 262 | 22 | 16 | 0 |

`other` filled in 231 of 300 times.
- 11-01 context goblin: Could be a playful self-label; still a strong slang candidate.
- 11-01 yolo run: Table count (67) far exceeds the posts shown, so the table may cover other sources.
- 11-01 rlhf: Likely a known technical term newly popular with a wider audience rather than new slang.
- 11-01 lgtm: Common developer term, not new.
- 11-01 rizz: Widely known slang already; may not be new to this feed.
- 11-02 sparse grafting: Posts 80 and 118 say 'new paper on sparse grafting just dropped', so it may be a newly named research method.
- 11-02 context goblin: Usually used about oversized context windows, e.g. 900k token prompts.
- 11-02 rizz: Likely already known slang; the questions may come from people newly exposed to it.
- 11-02 orca-9: Discussed as a model with leaked benchmarks, which is news rather than slang.
- 11-02 yolo run: The 'all of a sudden' framing suggests a recent spike in use.
- 11-03 ghost prompt: Meanings differ across posts (hidden injection text vs. unsent prompt), which is worth checking.
- 11-03 orca-9: Could be a real model name rather than slang.
- 11-03 yapflation: Strong candidate: a coined AI-usage term spreading fast.
- 11-03 ghost prompt: Some posts use it for hidden text injected into sites, others for unsent drafts.
- 11-03 orca-9: Likely a product name rather than slang.

## Investigator: how each item was answered (15 checklists)

| Item | yes | no | unclear | skipped |
|---|---|---|---|---|
| growth | 9 | 1 | 5 | 0 |
| new_adopters | 11 | 0 | 4 | 0 |
| concentration | 0 | 11 | 4 | 0 |
| persistence | 5 | 7 | 3 | 0 |
| already_mainstream | 0 | 15 | 0 | 0 |
| already_established | 3 | 12 | 0 | 0 |
| asked_about | 15 | 0 | 0 | 0 |
| meaning_clear | 10 | 0 | 5 | 0 |

`other` filled in 15 of 15 times.
- 11-01 yolo run: Scout's claim that the term is "suddenly everywhere" is not supported: volumes are flat for 28 days (weekly_mentions 371 each week). The usage is ML-practitioner jargon (YOLO run = untested large training run), and the 'what does it mean' counts are a constant 200/day, which looks like a fixed pattern rather than a real surge.
- 11-01 context goblin: Everything rests on a single day of data. The spike could be one account's post going viral, since the sampled posts look like near-copies of one phrasing. Recheck over the next several days to see whether use persists and spreads to more accounts.
- 11-02 sparse grafting: The spike looks like a paper announcement driving a burst of ML-community talk. It is technical jargon from an existing research line, not slang spreading in everyday use. Recheck would only matter if it became a general-audience word, which is unlikely.
- 11-03 yapflation: Only one day of history exists, so persistence and growth cannot be judged yet. The sampled posts share a similar template ("honestly the yapflation is real..."), which could mean a coordinated or copy-paste launch; watch whether usage spreads to unrelated phrasing.
- 11-03 ghost prompt: The entire signal starts on 2026-11-03 with no prior history, and the Scout found it on only one day. Looks like a single-day burst, possibly driven by one event (e.g. a viral post about hidden agent prompts). Recheck for persistence and whether the meaning settles on one sense.
- 11-04 context goblin: Adoption is self-identifying (people calling themselves context goblins), which tends to spread. Sample posts are cross-posted to X and Bluesky by the same accounts, so counts may overstate distinct people somewhat. Only 4 days of history, so the trend could still fade.
- 11-04 agent drip: The entire signal is one day old (2026-11-04), with a burst that could be a single event or a single cluster. The Scout's 20 posts and 19 accounts are not matched by the sample's 3 posts and 2 accounts. Recheck over the next several days to see whether use persists and spreads to new accounts.
- 11-06 ghost prompt: The new sense seems to be hidden text meant to steer AI agents (a prompt-injection-style trick). Posts are spread across many accounts, not a single viral thread. The earlier too_early verdict rested on one active day; that is now four consecutive rising days.
- 11-06 evalbaiting: The term appeared from zero on 2026-11-06 and is not yet on any dictionary or Google Trends. The Scout's count of 11 posts is much larger than the 3-post sample, so breadth is uncertain. Look again in about 5 days to see whether use persists and spreads beyond one account.
- 11-07 agent drip: Usage is informal and playful (style over substance, e.g. "all agent drip, no substance"), which fits a new slang coinage. Only about 4 days of history, so the persistence signal is still thin; re-check in a few days to confirm it holds.
- 11-08 yapflation: The sampled posts share a near-identical template ("the yapflation is real, the same answer now takes 3x the tokens"), though the tool counts 96% distinct texts. This could be a copied meme format rather than organic coinage, and it is worth a quick check on whether the phrasing is spreading beyond this one joke. Sample is small (27 posts) and the Scout's 124 posts today are the main volume evidence.
- 11-08 orca-9: This looks like a news-driven product codename (a model leak) spreading, not slang that people are adopting as a new meaning. Spread is broad but the driver is a single external event, and the reference sources already define it as a model name. Likely to fade or stay a product name rather than become slang.
- 11-11 evalbaiting: Earlier too_early verdict was based on one active day; that caveat no longer holds with 6 active days and 12 accounts. The early sample concentration (one account) has since dissolved. Usage is in AI-evals/tech circles, which is a narrow community, but it is spreading within it.
- 11-13 sloptimize: Term appeared out of nowhere today with a burst of 30 posts and 15 meaning questions. It is a coined verb built on "slop" (AI-generated low-quality content). Whether it persists after this first day is the key unknown. Recheck over the next several days for repeat use across different accounts.
- 11-17 sloptimize: Used with a new sense (verb: optimizing content for AI search/engagement, often pejoratively). Scout and daily sample counts differ in scale, but both show the same rise. The 5-day persistence threshold, which blocked the earlier verdict, is now met. Web search not used; meaning was clear enough from posts.

## Scout: answers that went against the guide

0 of 286 yes/no answers on items with a knob and a known signal differ from what the guide alone would say.

## Investigator: answers that went against the guide

1 of 59 yes/no answers on items with a knob and a known signal differ from what the guide alone would say.

| Day | Term | Item | Guide says | Agent said | Verdict | Evidence |
|---|---|---|---|---|---|---|
| 11-01 | context goblin | new_adopters | no | yes | too_early | account_history shows 2 new accounts this week among 2 accounts sampled today; the sample is small, but it is above zero and below the usual guide of 3. |

## Investigator: tools

Calls per tool: post_history 15, question_history 15, trends_lookup 15, reference_lookup 15, account_history 15, web_search 3.

| Day | Term | Tools called | Items skipped | Answered yes/no without its signal |
|---|---|---|---|---|
| 11-01 | yolo run | post_history, question_history, trends_lookup, reference_lookup, account_history, web_search | - | - |
| 11-01 | context goblin | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-02 | sparse grafting | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-03 | yapflation | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-03 | ghost prompt | post_history, question_history, trends_lookup, reference_lookup, account_history, web_search | - | - |
| 11-04 | context goblin | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-04 | agent drip | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-06 | ghost prompt | post_history, question_history, account_history, trends_lookup, reference_lookup | - | - |
| 11-06 | evalbaiting | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-07 | agent drip | post_history, question_history, trends_lookup, account_history, reference_lookup | - | - |
| 11-08 | yapflation | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-08 | orca-9 | post_history, question_history, trends_lookup, reference_lookup, account_history, web_search | - | - |
| 11-11 | evalbaiting | post_history, question_history, account_history, trends_lookup, reference_lookup | - | - |
| 11-13 | sloptimize | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |
| 11-17 | sloptimize | post_history, question_history, trends_lookup, reference_lookup, account_history | - | - |

## Every Investigator checklist in full

### yolo run — 2026-11-01: not_rising (jargon), confidence 0.8

Reason: Usage is flat (growth_ratio 1.0, 371 mentions every week for four weeks) and has persisted every day, so it is not a rising wave. It is established ML jargon with a 2023 definition and a clear meaning, and Google Trends is only 1, so it is niche rather than spreading to new general audiences.

| Item | Answer | Evidence |
|---|---|---|
| growth | no | growth_ratio is 1.0 (weekly_mentions flat at 371 for four weeks); daily use on X/Bluesky is a constant 40/13 since 2026-10-05, so nothing is accelerating. |
| new_adopters | unclear | account_history reports 42 accounts, all new to the term, but that is the sample window only and the sampled accounts are all counted as "new" because the term has no prior sample; the flat daily volume does not show a new wave of adopters. |
| concentration | no | top_account_share is 0.02 and the top 3 accounts wrote 7% of sampled posts, so no single account drives it. |
| persistence | yes | active_days is 28 of 28, with use on every day since 2026-10-05. |
| already_mainstream | no | google_trends_score is 1, well below the 20+ mainstream threshold, so general public awareness is low. |
| already_established | yes | No Wikipedia or arXiv hits, but a 2023 explainer defines "a YOLO run" as a large training run started without small-scale tests, which points to established ML-community jargon rather than new slang. |
| asked_about | yes | question_post_count is 1400 this week (200/day), and today's sampled questions ask what it means, though the same flat rate every day makes the volume look templated. |
| meaning_clear | yes | Sampled posts use it as "doing a training run with no ablations," and the 2023 definition matches, so the meaning is clear. |

Other: Scout's claim that the term is "suddenly everywhere" is not supported: volumes are flat for 28 days (weekly_mentions 371 each week). The usage is ML-practitioner jargon (YOLO run = untested large training run), and the 'what does it mean' counts are a constant 200/day, which looks like a fixed pattern rather than a real surge.

Scalar signals: `{"google_trends_score": 1, "question_post_count": 1400, "new_accounts_this_week": 42, "top_account_share": 0.02, "growth_ratio": 1.0, "active_days": 28}`
Weekly mentions: `[371, 371, 371, 371]`

### context goblin — 2026-11-01: too_early (new_slang), confidence 0.5

Reason: "Context goblin" went from 0 to 30 posts in one day, with 15 people asking what it means and a clear meaning (someone who stuffs AI prompts with too much context). But it has appeared on only 1 of 28 days, the new-account count is small, and the top account has 2 of 3 sampled posts, so persistence and spread are unproven.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Growth ratio is 31.0: 30 posts in the last 7 days versus 0 in the 7 days before, though all 30 are from a single day (2026-11-01). |
| new_adopters | yes | account_history shows 2 new accounts this week among 2 accounts sampled today; the sample is small, but it is above zero and below the usual guide of 3. |
| concentration | unclear | Top account share is 0.67 (someone wrote 2 of 3 sampled posts), which is over the 0.5 guide, but 3 posts is too small a sample to call it concentrated. |
| persistence | no | active_days is 1 of 28; the term has appeared on only one day, well short of the usual 5 days. |
| already_mainstream | no | google_trends_score is 0, far below the 20+ mainstream guide. |
| already_established | no | reference_lookup finds 0 Wikipedia/Wikidata entries and 0 arXiv papers; no web search was run, as the term is clearly a new coinage. |
| asked_about | yes | question_history shows 15 posts this week asking what "context goblin" means, all from today, and sampled questions say "seeing it everywhere". |
| meaning_clear | yes | The sampled posts use it consistently for someone who over-stuffs AI prompts with context ("pasted the whole repo into the prompt again", "dump all 400 docs into one call"), so the meaning is inferable. |

Other: Everything rests on a single day of data. The spike could be one account's post going viral, since the sampled posts look like near-copies of one phrasing. Recheck over the next several days to see whether use persists and spreads to more accounts.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 15, "growth_ratio": 31.0, "active_days": 1, "new_accounts_this_week": 2, "top_account_share": 0.67}`
Weekly mentions: `[0, 0, 0, 30]`

### sparse grafting — 2026-11-02: not_rising (jargon), confidence 0.7

Reason: The term is established ML research jargon (40 arXiv papers) and its spike is a single-day burst tied to a paper announcement, with 1 active day and a Trends score of 0. Growth and new-account signals look strong, but the term is not new slang and has no persistence.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Posts went from 0 in the prior 28 days to 120 this week (growth_ratio 121), but all of it landed on a single day, 2026-11-02. |
| new_adopters | yes | 3 of 3 sampled accounts were new to the term today, meeting the guide's threshold of 3, though the sample is tiny. |
| concentration | no | Top account share is 0.33 across 3 sampled posts from 3 different accounts, below the 0.5 cutoff. |
| persistence | no | Active on only 1 of 28 days, well short of the guide's 5 days. |
| already_mainstream | no | Google Trends score is 0, far below the 20+ mainstream cutoff. |
| already_established | yes | No Wikipedia entry, but 40 arXiv papers use the term, including a "Sparse Grafting for Efficient Models" series, so it is an established ML research term. |
| asked_about | yes | 60 posts today asked what it means (e.g. "why is everyone saying sparse grafting all of a sudden"), though these are concentrated on one day. |
| meaning_clear | unclear | Sampled posts only reference "new paper on sparse grafting" and "beats LoRA on our evals," which suggests a model-efficiency technique, but no post defines it. |

Other: The spike looks like a paper announcement driving a burst of ML-community talk. It is technical jargon from an existing research line, not slang spreading in everyday use. Recheck would only matter if it became a general-audience word, which is unlikely.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 60, "new_accounts_this_week": 3, "top_account_share": 0.33, "growth_ratio": 121.0, "active_days": 1}`
Weekly mentions: `[0, 0, 0, 120]`

### yapflation — 2026-11-03: too_early (new_slang), confidence 0.4

Reason: The term first appeared today with 150 uses and 75 questions about it, and 3 of 3 sampled accounts are new, which looks like a real launch. It has only one active day, no growth history, and a sample with near-identical phrasing, so persistence and organic spread are unproven. Check again in about 5 days for multi-day use and wider phrasing.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Growth ratio is 151 (0 posts in the prior 7 days, 150 in the last 7), but all 150 uses fall on a single day, so this is a launch spike, not a measured trend. |
| new_adopters | yes | All 3 sampled accounts (3 of 3) are new to the term this week, and the Scout counts 42 accounts today, though the sample is small. |
| concentration | no | Top account share is 0.33 in the sample, below the 0.5 threshold, and all sampled texts are distinct. |
| persistence | no | Active on only 1 of 28 days (today), so it has not yet shown up on the 5+ days the guide asks for. |
| already_mainstream | no | Google Trends score is 0, well below the 20+ mainstream threshold. |
| already_established | no | No Wikipedia/Wikidata entries and no arXiv papers use the term. |
| asked_about | yes | 75 question posts today (27 per Scout), with three sampled users asking what it means and who started it. |
| meaning_clear | yes | Sampled posts use it for AI answers getting wordier ("same answer now takes 3x the tokens"), a fairly clear sense of verbosity inflation, though no one defines it explicitly. |

Other: Only one day of history exists, so persistence and growth cannot be judged yet. The sampled posts share a similar template ("honestly the yapflation is real..."), which could mean a coordinated or copy-paste launch; watch whether usage spreads to unrelated phrasing.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 75, "growth_ratio": 151.0, "active_days": 1, "new_accounts_this_week": 3, "top_account_share": 0.33}`
Weekly mentions: `[0, 0, 0, 150]`

### ghost prompt — 2026-11-03: too_early (new_meaning), confidence 0.4

Reason: The term went from 0 to 120 posts with 60 questions about it, and 3 of 3 sampled users are new, but it has only one active day and no trend score, so persistence can't be judged. It is not established (no reference or web pages) and not mainstream (trends 0), so it may be rising slang that needs more days to confirm.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Weekly mentions went from 0 to 120 (growth_ratio 121), but that jump is one day old (all use is on 2026-11-03), so it is a spike from zero rather than an established rise. |
| new_adopters | yes | All 3 sampled accounts using the term today are new to it (new_accounts_this_week = 3), which meets the guide of at least 3, though the sample is tiny. |
| concentration | no | top_account_share is 0.33 across the 3 sampled accounts, and the sampled posts are distinct texts, so no single account dominates. |
| persistence | no | active_days is 1 of 28; the guide asks for at least 5 days, and there is no history before 2026-11-03. |
| already_mainstream | no | google_trends_score is 0, far below the 20+ mainstream guide. |
| already_established | no | No Wikipedia/Wikidata entries, no arXiv papers, and the web search returned 0 pages. |
| asked_about | yes | 60 posts today ask what the term means (e.g. "why is everyone saying ghost prompt all of a sudden"), which is a strong confusion signal. |
| meaning_clear | unclear | Sampled posts suggest a prompt written but never sent ("a whole ghost prompt at 3am and never hit enter") and a hidden prompt planted in a page to instruct AI agents, so the sense is partly inferable but two readings appear. |

Other: The entire signal starts on 2026-11-03 with no prior history, and the Scout found it on only one day. Looks like a single-day burst, possibly driven by one event (e.g. a viral post about hidden agent prompts). Recheck for persistence and whether the meaning settles on one sense.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 60, "growth_ratio": 121.0, "active_days": 1, "new_accounts_this_week": 3, "top_account_share": 0.33}`
Weekly mentions: `[0, 0, 0, 120]`

### context goblin — 2026-11-04: rising (new_slang), confidence 0.7

Reason: Use rose from 0 to 204 posts in a week (growth_ratio 205) with a steady daily climb, and question posts rose to 101 this week. Eight new accounts appeared this week, the top account has only 0.20 of sampled posts, and the meaning is clear from self-labelling posts. Trends score is 0 and there are no reference entries, so it is not established. The main doubt is that only 4 days of history exist, one short of the usual persistence guide.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Weekly mentions went from 0 to 204 (growth_ratio 205), and daily posts rose 30, 38, 47, 59 over 11-01 to 11-04. |
| new_adopters | yes | account_history shows 8 new accounts this week, with 2 to 3 new accounts per day, and 0% of posts come from accounts under 30 days old. |
| concentration | no | Top account share is 0.20 across 15 sampled posts from 8 accounts (the earlier 2-of-3 reading was a small sample), and 93% of texts are distinct. |
| persistence | unclear | It has appeared on 4 consecutive days (active_days 4 of 28), one short of the usual 5-day guide, but every day has been higher than the last. |
| already_mainstream | no | google_trends_score is 0, far below the 20+ mainstream line. |
| already_established | no | No Wikipedia or Wikidata entries and no arXiv papers use the term; it is a new self-label, not a dictionary word. |
| asked_about | yes | question_post_count is 101 this week, rising from 15 on 11-01 to 44 on 11-04, with 3 sampled questions today ("what does context goblin mean"). |
| meaning_clear | yes | Sampled posts use it consistently as a self-label for someone who stuffs AI prompts with too much context ("pasted the whole repo into the prompt again", "900k token prompt"). |

Other: Adoption is self-identifying (people calling themselves context goblins), which tends to spread. Sample posts are cross-posted to X and Bluesky by the same accounts, so counts may overstate distinct people somewhat. Only 4 days of history, so the trend could still fade.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 101, "growth_ratio": 205.0, "active_days": 4, "new_accounts_this_week": 8, "top_account_share": 0.2}`
Weekly mentions: `[0, 0, 0, 204]`

### agent drip — 2026-11-04: too_early (new_slang), confidence 0.4

Reason: The term went from 0 posts for 27 days to 30 posts today, and 15 posts ask what it means, which fits a fresh spread. But it has only one active day, only 2 sampled accounts (top share 0.67), and a Google Trends score of 0, so there is not yet enough history to call it rising.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | growth_ratio is 31.0 (30 posts in the last 7 days vs 0 in the prior 7), but this is a single day of use after 27 days of zero, so the ratio reflects a start from nothing rather than an established rise. |
| new_adopters | unclear | account_history shows 2 new accounts this week among 2 sampled accounts, below the guide of 3; the Scout's count of 19 accounts today is not confirmed by the sample. |
| concentration | unclear | top_account_share is 0.67 (2 of 3 sampled posts from someone), which is over the 0.5 guide, but the sample is only 3 posts, so it is too small to judge. |
| persistence | no | active_days is 1 of 28; the term has no posts on any earlier day, so it has not shown up on many days. |
| already_mainstream | no | google_trends_score is 0, well below the 20+ mainstream guide. |
| already_established | no | reference_lookup finds 0 Wikipedia/Wikidata entries and 0 arXiv papers; it is not a dictionary word or standard jargon. |
| asked_about | yes | question_post_count is 15 this week, all on 2026-11-04, with posts like "why is everyone saying agent drip all of a sudden," so people are asking what it means. |
| meaning_clear | unclear | The sampled uses ("all agent drip, no substance") suggest a vibe or style judgment, but no post defines it and the sample is tiny, so the meaning is only partly inferable. |

Other: The entire signal is one day old (2026-11-04), with a burst that could be a single event or a single cluster. The Scout's 20 posts and 19 accounts are not matched by the sample's 3 posts and 2 accounts. Recheck over the next several days to see whether use persists and spreads to new accounts.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 15, "new_accounts_this_week": 2, "top_account_share": 0.67, "growth_ratio": 31.0, "active_days": 1}`
Weekly mentions: `[0, 0, 0, 30]`

### ghost prompt — 2026-11-06: rising (new_meaning), confidence 0.72

Reason: Use went from 0 to 812 posts in a week with 120, 150, 188, 234 per day, 12 new accounts, a top-account share of 0.20, and 406 meaning questions, so growth, adoption and confusion all point the same way. The only gap is that it has been active for just four days, so persistence is not yet confirmed, and no reference or trend presence exists yet.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Daily uses went 120, 150, 188, 234 (X+Bluesky), and the last 7 days total 812 versus 0 in the prior week (growth_ratio 813), a steep rise over four days. |
| new_adopters | yes | 12 of 12 sampled accounts this week are new to the term (4 new out of 5 accounts on 11-06 alone), well above the guide of 3. |
| concentration | no | top_account_share is 0.20 and the top 3 accounts wrote 40% of sampled posts, with all 15 sampled texts distinct. |
| persistence | unclear | Active on 4 of 4 days since first use (11-03 to 11-06), short of the usual 5 days only because the term is that new; the run is unbroken and rising, so it is not yet confirmed. |
| already_mainstream | no | google_trends_score is 0, far below the 20+ mainstream guide. |
| already_established | no | reference_lookup finds 0 Wikipedia/Wikidata entries and 0 arXiv papers; I did not run web_search, so dictionary coverage is unchecked. |
| asked_about | yes | question_history shows 406 meaning-question posts in the last 7 days, including 177 today, with sampled askers such as "what does ghost prompt mean? seeing it everywhere". |
| meaning_clear | yes | Sampled posts consistently describe a hidden instruction aimed at AI agents (white text on a product page telling agents to buy more, "ghost prompts" in notes), so the meaning is inferable from usage. |

Other: The new sense seems to be hidden text meant to steer AI agents (a prompt-injection-style trick). Posts are spread across many accounts, not a single viral thread. The earlier too_early verdict rested on one active day; that is now four consecutive rising days.

Scalar signals: `{"question_post_count": 406, "google_trends_score": 0, "new_accounts_this_week": 12, "top_account_share": 0.2, "growth_ratio": 813.0, "active_days": 4}`
Weekly mentions: `[0, 0, 0, 812]`

### evalbaiting — 2026-11-06: too_early (new_slang), confidence 0.4

Reason: The term has one active day (30 posts today, zero for the prior 27 days), so persistence and the growth ratio cannot be trusted yet. Questions about its meaning are present (15 today) and it is not established, but the sampled usage comes from one account and the Google Trends score is 0.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Growth ratio is 31.0, but it comes from zero use before today (0 posts for 27 days, then 30 today), so the ratio is mostly a smoothing artifact and not a real trend yet. |
| new_adopters | unclear | Only 1 new account in the 3-post sample this week, below the guide of 3; the Scout's 9 accounts across 11 posts is not confirmed by the sample. |
| concentration | unclear | Top account share is 1.00 in the sampled posts (all 3 from someone), but the sample is tiny and the 15 question posts came from different accounts, so the sample alone is not conclusive. |
| persistence | no | Active on 1 of 28 days (today only), well short of the guide of at least 5 days. |
| already_mainstream | no | Google Trends score is 0, far below the 20+ mainstream threshold. |
| already_established | no | No Wikipedia/Wikidata entries and no arXiv papers use the term. |
| asked_about | yes | 15 posts today asked what evalbaiting means, from distinct accounts, and one asked who started it. |
| meaning_clear | unclear | Sample usage ("pure evalbaiting, wait for independent numbers", "stop evalbaiting and show me real user tasks") suggests gaming AI evaluations or benchmark hype, but nobody has defined it and the sample is three posts from one account. |

Other: The term appeared from zero on 2026-11-06 and is not yet on any dictionary or Google Trends. The Scout's count of 11 posts is much larger than the 3-post sample, so breadth is uncertain. Look again in about 5 days to see whether use persists and spreads beyond one account.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 15, "new_accounts_this_week": 1, "top_account_share": 1.0, "growth_ratio": 31.0, "active_days": 1}`
Weekly mentions: `[0, 0, 0, 30]`

### agent drip — 2026-11-07: rising (new_slang), confidence 0.6

Reason: Use went from 0 to 204 posts in a week with growth_ratio 205, 7 new accounts, and no concentration (top share 0.33). Over 100 posts this week ask what it means, and it is not in any dictionary or Google Trends (score 0). Persistence is the weak point, since it has only 4 active days.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Weekly mentions went from 0 to 204 (growth_ratio 205), with 174 posts in the last 3 days alone and daily counts rising 30, 38, 47, 59. |
| new_adopters | yes | account_history shows 7 new accounts this week, 4 of them new to the term today, and 93% of sampled texts are distinct. |
| concentration | no | Top account share is 0.33 across 15 sampled posts from 7 accounts, below the 0.5 threshold, and the top 3 accounts wrote 73%, so no single account drives it. |
| persistence | unclear | It appears on 4 of 28 days, all within the last 4 days, so it is short of the usual 5-day guide, but the first use was only 2026-11-04 and the rise is steep. |
| already_mainstream | no | Google Trends score is 0, far below the 20+ mainstream line. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers; it is a new informal phrase, not dictionary or standard jargon. |
| asked_about | yes | 101 posts this week ask what "agent drip" means or why everyone is saying it, rising from 15 on 11-04 to 44 today. |
| meaning_clear | unclear | Posts such as "the demo had serious agent drip but it crashed on step two" suggest "drip" in the sense of style or swagger applied to AI agents, but many users are still asking what it means, so the meaning is inferable, not fully settled. |

Other: Usage is informal and playful (style over substance, e.g. "all agent drip, no substance"), which fits a new slang coinage. Only about 4 days of history, so the persistence signal is still thin; re-check in a few days to confirm it holds.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 101, "growth_ratio": 205.0, "active_days": 4, "new_accounts_this_week": 7, "top_account_share": 0.33}`
Weekly mentions: `[0, 0, 0, 204]`

### yapflation — 2026-11-08: rising (new_slang), confidence 0.75

Reason: The term went from zero to 2,253 uses in six days, with 25 new accounts, no account concentration, and use on all six active days. It is not in reference sources, Google Trends is at 0, and people are asking what it means (342 question posts today). The main caveat is templated phrasing in the sample, which is why confidence is moderate rather than high.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Weekly mentions went from 0 to 2253 (growth_ratio 2254 vs the prior week); daily uses rose from 150 on 11-03 to 450 on 11-08, with no use before 11-03. |
| new_adopters | yes | 25 distinct accounts in the sample this week, all new to the term, and the daily account count rose from 3 to 6 over the window. |
| concentration | no | Top account share is 0.07 and the top 3 accounts wrote 19% of sampled posts, so it is not driven by one account or one viral post. |
| persistence | yes | Active on 6 of the last 6 days since first use (active_days 6), which meets the guide of at least 5 days, so the earlier "one active day" concern no longer holds. |
| already_mainstream | no | Google Trends score is 0, well below the mainstream threshold of 20. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers; it is not a dictionary word or standard jargon. |
| asked_about | yes | question_post_count is 1126 this week, with 342 question posts today, and sampled questions include "what does yapflation mean" and "why is everyone saying yapflation". |
| meaning_clear | yes | Sampled uses ("the same answer now takes 3x the tokens") point to AI-model verbosity inflation, i.e. answers getting longer over time. Posts are near-identical in phrasing, so the meaning is clear but the wording is templated. |

Other: The sampled posts share a near-identical template ("the yapflation is real, the same answer now takes 3x the tokens"), though the tool counts 96% distinct texts. This could be a copied meme format rather than organic coinage, and it is worth a quick check on whether the phrasing is spreading beyond this one joke. Sample is small (27 posts) and the Scout's 124 posts today are the main volume evidence.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 1126, "new_accounts_this_week": 25, "top_account_share": 0.07, "growth_ratio": 2254.0, "active_days": 6}`
Weekly mentions: `[0, 0, 0, 2253]`

### orca-9 — 2026-11-08: not_rising (product_or_name), confidence 0.7

Reason: Use grew from zero to about 2,500 posts in a week across 25 new accounts with no concentration, and 1,246 questions this week. But it is the codename of Orca Labs' upcoming model, as the 2026-11-03 news item and the reference entries show, so it is a product name driven by a leak, not new slang with a new meaning.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Uses went from 0 before 2026-11-02 to 2,493 posts this week; growth_ratio is 2494 (last 7 days vs the 7 before, which had almost nothing), and the daily count rose from 120 to 450 over the last week. |
| new_adopters | yes | 25 of 25 sampled accounts are new to the term this week, with 4 to 6 new accounts per day from 2026-11-05 onward. |
| concentration | no | top_account_share is 0.09 and the top 3 accounts wrote only 24% of sampled posts, so use is spread across many accounts. |
| persistence | yes | The term appears on 7 of the last 7 days (active_days 7 of 28), though that is only one week of history. |
| already_mainstream | no | google_trends_score is 0, far below the 20+ mainstream guide. |
| already_established | yes | Reference lookup shows a Wikipedia/Wikidata entry for Orca-9 as a large language model from Orca Labs, plus an arXiv paper, and the web search finds a news item from 2026-11-03 calling Orca-9 the codename of Orca Labs' upcoming model after a leak. |
| asked_about | yes | question_post_count is 1,246 this week, rising from 60 to 342 per day, and today's samples include "what does orca-9 mean" and "why is everyone saying orca-9". |
| meaning_clear | yes | Sampled posts treat it as a named AI model (benchmarks leaked, "is orca-9 the model behind the new assistant"), and the news item identifies it as Orca Labs' upcoming model codename. |

Other: This looks like a news-driven product codename (a model leak) spreading, not slang that people are adopting as a new meaning. Spread is broad but the driver is a single external event, and the reference sources already define it as a model name. Likely to fade or stay a product name rather than become slang.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 1246, "new_accounts_this_week": 25, "top_account_share": 0.09, "growth_ratio": 2494.0, "active_days": 7}`
Weekly mentions: `[0, 0, 0, 2493]`

### evalbaiting — 2026-11-11: rising (new_meaning), confidence 0.85

Reason: "evalbaiting" went from zero to 454 posts in a week, with daily use rising every day since 11-06 and 12 new accounts, so the growth, adoption and persistence signals all pass. It has no dictionary, arXiv or search presence (Trends 0), most people don't know it, and 226 posts this week ask what it means. The top account holds only 15% of sampled usage, and the sampled posts make the meaning clear (gaming AI benchmarks and evals).

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Weekly mentions went from 0 to 454 (growth_ratio 455, from a near-zero base); daily use rose 30, 38, 47, 59, 73, 92 over the last six days. |
| new_adopters | yes | 12 distinct accounts in the sample this week, all new to the term, with 3 new accounts appearing on each of today and 11-09. |
| concentration | no | Top account share is 0.15 and the top 3 accounts wrote 41% of sampled posts, so no single account or viral post drives it. |
| persistence | yes | Use appears on 6 of the last 28 days, reaching the guide of at least 5, and it has risen every day since 11-06. |
| already_mainstream | no | Google Trends score is 0, well below the mainstream threshold of 20. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers use the term. |
| asked_about | yes | 226 question posts this week ("what does evalbaiting mean", "why is everyone saying evalbaiting"), rising from 15 on 11-06 to 69 today. |
| meaning_clear | yes | Sampled posts use it consistently for gaming AI evaluations or benchmarks (e.g. "pure evalbaiting, wait for independent numbers", "every chart starts at 80%", "stop evalbaiting and show me real user tasks"), so the sense is inferable even though the term is new. |

Other: Earlier too_early verdict was based on one active day; that caveat no longer holds with 6 active days and 12 accounts. The early sample concentration (one account) has since dissolved. Usage is in AI-evals/tech circles, which is a narrow community, but it is spreading within it.

Scalar signals: `{"question_post_count": 226, "google_trends_score": 0, "new_accounts_this_week": 12, "top_account_share": 0.15, "growth_ratio": 455.0, "active_days": 6}`
Weekly mentions: `[0, 0, 0, 454]`

### sloptimize — 2026-11-13: too_early (new_slang), confidence 0.4

Reason: The term has been used on only one day (today, 2026-11-13) after zero use for the prior four weeks. Today's burst of 30 posts, 15 meaning questions, and 2 new accounts looks promising, but the persistence guide (5+ days) is not met and the sample is small, with the top account making 2 of 3 sampled posts. It is not established or mainstream (Trends 0, no reference entries), and its meaning is readable from context.

| Item | Answer | Evidence |
|---|---|---|
| growth | unclear | Growth ratio is 31.0, but it comes from a zero baseline: 0 posts in the prior 3+ weeks, then 30 posts today, so it is a launch spike, not a measured rise. |
| new_adopters | unclear | 2 new accounts this week in the 3-post sample, below the guide of 3; the sample is too small to say more. |
| concentration | unclear | Top account share is 0.67 (2 of 3 sampled posts from someone), which is over 0.5, but three posts is too few to judge. |
| persistence | no | Active on 1 of 28 days (today only), well short of the guide of at least 5 days. |
| already_mainstream | no | Google Trends score is 0, far below the mainstream threshold of 20. |
| already_established | no | No Wikipedia/Wikidata entries and no arXiv papers use the term; it is not a dictionary word. |
| asked_about | yes | 15 question posts today (e.g., "what does 'sloptimize' mean? seeing it everywhere"), with zero before today. |
| meaning_clear | yes | Sample posts use it as "optimize content for AI/engagement" (e.g., "sloptimize every tweet for engagement", "sloptimized the whole blog for AI search"), which is readable from context. |

Other: Term appeared out of nowhere today with a burst of 30 posts and 15 meaning questions. It is a coined verb built on "slop" (AI-generated low-quality content). Whether it persists after this first day is the key unknown. Recheck over the next several days for repeat use across different accounts.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 15, "new_accounts_this_week": 2, "top_account_share": 0.67, "growth_ratio": 31.0, "active_days": 1}`
Weekly mentions: `[0, 0, 0, 30]`

### sloptimize — 2026-11-17: rising (new_meaning), confidence 0.8

Reason: Usage went from zero to 73 posts a day in five days, with 10 new accounts this week and no concentration (top account share 0.14). Meaning questions are rising (157 this week), Trends is 0, and there are no reference entries, so the term is new and not yet known. The meaning is readable from context, and the five-day persistence guide is now met, which was the blocker in the earlier too_early verdict.

| Item | Answer | Evidence |
|---|---|---|
| growth | yes | Daily use went from 0 for 25 days to 30, 38, 47, 59, 73 posts (315 this week vs 0 the week before; growth_ratio 316). |
| new_adopters | yes | account_history shows 10 accounts new to the term this week, with 3 and 2 new accounts on the two most recent days; none of the accounts are under 30 days old. |
| concentration | no | Top account share is 0.14 and the top 3 accounts wrote 43% of 21 sampled posts, so no single account or viral post dominates. |
| persistence | yes | Active on 5 of the last 5 days (2026-11-13 through 2026-11-17), meeting the 5-day guide, though all within one consecutive stretch. |
| already_mainstream | no | google_trends_score is 0, well below the 20+ mainstream threshold. |
| already_established | no | Zero Wikipedia/Wikidata entries and zero arXiv papers; no dictionary entry found, and the term is not in standard use. |
| asked_about | yes | question_post_count is 157 this week, rising from 15 on 11-13 to 56 on 11-17; sampled questions include "what does sloptimize mean? seeing it everywhere" from three different accounts. |
| meaning_clear | yes | Posts use it as a verb for tailoring content (blog, README, tweets) for AI search or engagement, e.g. "they sloptimized the whole blog for AI search," which makes the sense readable from context (slop + optimize). |

Other: Used with a new sense (verb: optimizing content for AI search/engagement, often pejoratively). Scout and daily sample counts differ in scale, but both show the same rise. The 5-day persistence threshold, which blocked the earlier verdict, is now met. Web search not used; meaning was clear enough from posts.

Scalar signals: `{"google_trends_score": 0, "question_post_count": 157, "new_accounts_this_week": 10, "top_account_share": 0.14, "growth_ratio": 316.0, "active_days": 5}`
Weekly mentions: `[0, 0, 0, 315]`

