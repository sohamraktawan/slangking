# SlangKing Design

## Goal
Show users slang terms that a certain number of people already use and that are likely to become popular, before the majority of people know them. Track each term's lifecycle, and discard terms that do not take off.

Headline metric: **lead time**, how many days before a term goes mainstream SlangKing flagged it.

## Communities and sources
A "community" is a config entry, not code: a list of accounts and search queries in `config/communities.yaml`. Adding a community means adding config, never changing pipeline code.

Two sources run from day one:
1. **AI Twitter (focused community).** Posts from a curated list of AI researchers, founders, engineers and AI meme accounts, plus AI topic searches. Chosen first because the owner follows it closely and can judge whether results are right.
2. **General confusion signals (all of X).** Searches for posts where people are confused about a word, e.g. "what does * mean", "why is everyone saying", "who started saying". When many different people ask about the same word, it is likely spreading and still unknown to most people. Cheap, high signal, and not limited to one community.

Later communities (config only): gaming and streamer Twitter, stan Twitter, crypto.

Example config shape:

```yaml
communities:
  ai_twitter:
    x_accounts: [...]        # curated list
    x_queries: [...]          # AI topic searches
    bluesky_queries: [...]
    daily_post_budget: 600
  general_confusion:
    x_queries:
      - '"what does" "mean" lang:en -is:retweet'
      - '"why is everyone saying" lang:en -is:retweet'
      - '"who started saying" lang:en -is:retweet'
    daily_post_budget: 400
```
(Query syntax must be checked against what the X API access level supports.)

## Pipeline

```
DAILY
~1000 posts ─► Scout ─► Safety filter ─► Investigator ─► Verifier ─► Score ─► Watchlist / Discard
              (1 LLM    (word list +     (agent)          (agent)       (plain code)
               step)     1 LLM check)

LIFECYCLE
Candidate ─► Verifier: accept ─► (Score) ─► Rising ─► Established
   │                                          (shown     (mainstream,
   │                                           on site)   lead time recorded)
   ├──────► Verifier: disputed ─► Watchlist (low confidence)
   └──────► Verifier: reject ───► Discarded (reason saved)
```

1. **Collector (plain code).** Once a day, pull about 1000 recent posts across the configured communities (see "Communities and sources"), from X (paid) and Bluesky (free). Each community has its own daily post budget, and there is a hard overall spending cap. Store raw posts with their source and community.
2. **Scout (one LLM step).** Reads the daily batch and proposes candidate terms used in unusual or slang-like ways, including old words with new meanings (e.g. "LARPing" used to mean pretending to be something you are not).
3. **Safety filter (plain code).** Drop sexual content, slurs and hate terms. Also filter example posts before they are shown anywhere.
4. **Investigator (agent).** For each candidate, decides which tools to call to work out the meaning from context, until it has enough evidence or runs out of budget. Output: meaning, how it is used, example posts, confidence.
5. **Verifier (agent).** Checks the Investigator's claim with a **clean context**: it only sees the final report (term, claimed meaning, confidence) and the IDs of the posts the Investigator read, never its messages or reasoning.
   - **Mandatory checks first (plain code):** a moderation check (word list on the term, the claimed meaning and the example posts) and account concentration (share of searched usage posts from the top 3 accounts; fatal above 60%; our curated accounts' timelines are left out because we oversample them). If either fails, the term is rejected immediately with no further tool calls.
   - **Evidence gate before all this:** a term is only investigated and verified once it is used by at least 5 accounts outside our curated list, on at least 3 days.
   - **Then tools**, chosen by the Verifier itself, in any order, independent ones in parallel: web search (explainer pages for *this* meaning, and the earliest one), entity lookup (product, company, person or model name?), arXiv search (technical jargon?), a fresh sample of posts the Investigator never saw, and a meaning-fit judge (what share of the fresh posts the claimed meaning explains).
   - **Grounded:** every check is computed by code from a tool result and has a measured value, a threshold, evidence and an effect (fatal or weakening). A check without evidence is discarded. Any fatal check means reject.
   - **Output:** accept → scoring; reject → discarded with the reason; disputed → watchlist with low confidence. It may ask for one targeted re-check (a `reinvestigate_request`), which sends the term back to the Investigator, who continues its own earlier conversation.
   - **Budget:** per term, a limit on tool calls (6), fresh posts (20) and cost. When it runs out, the Verifier decides with what it has or returns disputed.
6. **Score (plain code).** Rank terms that pass.
7. **Hunter (daily job reusing the Investigator and Verifier).** Re-checks watchlist terms and updates confidence.
8. **Discard.** Drop terms with no growth for about 14 days, or used by only a handful of accounts.

## Curator agent (later stage)
In v1 the owner maintains the AI Twitter account list by hand. Later, a **Curator** agent manages it.

- **Discover.** When a term is confirmed, look at who used it earliest. Accounts that repeatedly use terms early ("early adopters") are candidates to add. Also look at who those accounts reply to and quote.
- **Evaluate.** Check each candidate account: active, not a bot or spam account, relevant to the community.
- **Score accounts.** Track an "early-hit rate" per account: how often it used a term before the term went mainstream. Low scorers are proposed for removal.
- **Human in the loop.** The Curator proposes additions and removals with reasons; the owner approves them at first. Auto-approve only after its proposals have proven reliable.
- **Guard against echo chambers.** Keep a share of the budget for general confusion searches and random sampling, so the list does not only reinforce itself.

## Scoring (v1, transparent hand-set weights)
- **Growth:** usage this week vs last week
- **Spread:** number of distinct accounts using it (most important; 50 people once beats 1 person 50 times)
- **Meaning consistency:** do people use it to mean the same thing
- **Novelty:** new term or new meaning (LLM does not already know it, no mainstream explainer)

Score = weighted sum. Tune weights later with real data.

## Agent tools

**Investigator**

| Tool | Question it answers |
|---|---|
| `get_history` | What do we already know about this term? (our database) |
| `search_stored_posts` | How is the term used? Or (`kind="questions"`) are people asking what it means? |
| `search_bluesky` | How is it used on Bluesky? |
| `get_replies` | How do others react? Replies often explain the term |

**Verifier** (different tools on purpose, so it brings independent evidence; adding a tool is a registry entry, not an agent change)

| Tool | Question it answers | Fatal / weakening (defaults) |
|---|---|---|
| `moderation_check` (mandatory) | Is the term, meaning or an example post unsafe? | any hit: fatal |
| `account_concentration` (mandatory) | Do the top 3 accounts write most of the uses? | > 60%: fatal |
| `web_search` | Is it already explained on the web with this meaning, and since when? | ≥ 3 pages: fatal; 1–2: weakening |
| `entity_lookup` | Is it a product, company, person or model name? (Wikipedia, Wikidata) | exact match: fatal; close: weakening |
| `arxiv_search` | Is it technical jargon from AI papers? | ≥ 20 papers: fatal; ≥ 3: weakening |
| `fresh_sample` | Are there new posts the Investigator never saw? | < 5: weakening |
| `meaning_fit_judge` | Does the claimed meaning explain those new posts? | < 50%: weakening |
| `meaning_consistency` (from the same call) | Do people use it in one sense? Share of new posts using the most common sense | < 70%: weakening |

**Cost-aware agents:** the Investigator has a per-term post budget; the Verifier has per-term limits on tool calls, fresh posts and cost. Every tool reports what is left, and code stops the loop when a budget is used up.

## Evals
- Compare LLMs (e.g. Claude, GPT, a small model) on candidate quality, meaning accuracy and cost.
- Pipeline with vs without the Verifier, and agent vs fixed tool order (`VERIFIER_MODE=agent|fixed|none`): how many false positives get through, at what cost and latency.
- Average cost per confirmed term.
- Lead time: date SlangKing first flagged a term vs date it went mainstream (Google Trends spike, first Urban Dictionary entry, first news explainer).

## Stages

| Stage | Build | Done when |
|---|---|---|
| 0 | Repo, `.env`, model-agnostic LLM layer, SQLite | Can call Claude or GPT with one setting |
| 1 | Collector (X + Bluesky) driven by `config/communities.yaml`, with budget cap, scheduled daily | Posts accumulate daily on their own |
| 2 | Scout + safety filter | Clean daily list of candidates |
| 3 | Investigator agent with tools | Each candidate gets meaning, examples, confidence |
| 4 | FastAPI + simple web page | Can browse candidates in a browser |
| 5 | Verifier, scoring, watchlist, Hunter, lifecycle | Ranking updates itself daily |
| 6 | Evals and README numbers | README shows real results |
| 7 | Curator agent that manages the account list (human approval first) | Curator proposals reviewed and applied |
| 8 | MCP server, more communities, memes | Later |

## Out of scope for now
- Memes (images and video formats)
- Languages other than English
