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
~1000 posts ─► Scout ─► Safety filter ─► Investigator ⇄ Skeptic ─► Score ─► Watchlist / Discard
              (agent)   (plain code)     (agents)                   (plain code)

LIFECYCLE
Candidate ─► Watchlist ─► Rising ─► Established
                │          (shown     (mainstream,
                │           on site)   lead time recorded)
                └──────────► Discarded
```

1. **Collector (plain code).** Once a day, pull about 1000 recent posts across the configured communities (see "Communities and sources"), from X (paid) and Bluesky (free). Each community has its own daily post budget, and there is a hard overall spending cap. Store raw posts with their source and community.
2. **Scout (agent).** Reads the daily batch and proposes candidate terms used in unusual or slang-like ways, including old words with new meanings (e.g. "LARPing" used to mean pretending to be something you are not).
3. **Safety filter (plain code).** Drop sexual content, slurs and hate terms. Also filter example posts before they are shown anywhere.
4. **Investigator (agent).** For each candidate, decides which tools to call to work out the meaning from context, until it has enough evidence or runs out of budget. Output: meaning, how it is used, example posts, confidence.
5. **Skeptic (agent).** Tries to prove the Investigator wrong: typo, brand name, username, one person's catchphrase, bot or spam campaign, no agreed meaning, already mainstream. Investigator and Skeptic go back and forth until the term passes or is rejected.
6. **Score (plain code).** Rank terms that pass.
7. **Hunter (daily job reusing the Investigator).** Re-checks watchlist terms every day and updates confidence.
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

| Tool | Question it answers | Used by |
|---|---|---|
| `search_posts` | How is the term used right now? (original posts, no retweets, English) | Investigator, Hunter |
| `search_questions` | Are people asking what it means? ("what does X mean") | Investigator |
| `get_thread` | How do others react? Replies often explain the term | Investigator |
| `get_history` | What do we already know about this term? (our database) | Investigator |
| `get_author_info` | Who uses it? Account age, followers, posting rate (bot or spam check) | Skeptic |
| `count_usage` | Is it growing? Daily counts over the last week | Skeptic, Hunter |
| `search_bluesky` | Is it spreading to other platforms? | Skeptic |
| `check_mainstream` | Is it already well known? (Urban Dictionary, explainers) | Skeptic |

The Skeptic gets different tools than the Investigator on purpose, so it brings independent evidence.

**Cost-aware agents:** each term has a post budget (e.g. 50 posts). Every tool reports remaining budget; the agent decides whether it has enough evidence or should spend more.

## Evals
- Compare LLMs (e.g. Claude, GPT, a small model) on candidate quality, meaning accuracy and cost.
- Pipeline with vs without the Skeptic: how many false positives get through.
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
| 5 | Skeptic, scoring, watchlist, Hunter, lifecycle | Ranking updates itself daily |
| 6 | Evals and README numbers | README shows real results |
| 7 | Curator agent that manages the account list (human approval first) | Curator proposals reviewed and applied |
| 8 | MCP server, more communities, memes | Later |

## Out of scope for now
- Memes (images and video formats)
- Languages other than English
