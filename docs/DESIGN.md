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
    bluesky_accounts: [...]   # curated list; Bluesky is read by account only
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
~1000 posts ─► Scout ─► Safety filter ─► Investigator ─► Decoder ─► Publish ─► Website
              (1 LLM    (word list +     (agent: is it    (agent:     (plain code:
               step)     1 LLM check)     rising?)         meaning)    daily list)

TERM STATUS
candidate ─► Investigator ─┬─ rising ─────► Decoder ─► published (on the website)
                           ├─ too_early ──► investigated again on the day it chose
                           └─ not_rising ─► hidden (reason shown behind a toggle)
```

No hard-coded decision rules (like "seen on 3 days by 5 accounts"): code measures, the
agents decide. Budgets are cost caps, not decision rules.

1. **Collector (plain code).** Once a day, pull about 1000 recent posts across the configured communities (see "Communities and sources"), from X (paid) and Bluesky (free). Each community has its own daily post budget, and there is a hard overall spending cap. Store raw posts with their source and community.
2. **Scout (one LLM step).** Reads the daily batch and lists every term that could be a candidate: unusual words, unknown words, words repeated across posts, words people ask about. Acronyms and product names are kept too; the Investigator decides. Each candidate gets a reason that starts with counts made by code ("seen in 14 posts by 11 accounts today, 3 asking what it means").
3. **Safety filter.** Word list plus one LLM check per day: drop sexual content, slurs and hate terms. Public text is checked again before publishing.
4. **Investigator (agent): is it rising slang?** Checks the word's history with tools and decides. Is it used often, and is use increasing? Is it used by many different accounts over the past days, with new ones joining, or by one person, one group or spam accounts? Are people asking what it means? Is it already mainstream (web) or established (dictionary, product or model name, paper jargon)? How do people react (replies)? It uses the free tools first and calls independent tools together. Verdict: **rising**, **too_early** (with when to look again, its own choice) or **not_rising** (with what the term is instead), with a reason and a confidence.
5. **Decoder (agent): what does it mean?** For rising terms only. Reads posts on X and Bluesky, replies, the bios of people who use it (who uses it, in what context) and the web, and gives a meaning, how it is used, who uses it, other competing meanings, examples and a confidence.
6. **Publish (plain code).** Puts decoded terms on the day's published list with everything collected about them (meaning, examples, why the Scout picked it, the Investigator's verdict and the numbers behind it, web pages). The website shows these lists.

## Later agents (planned, not built yet)
- **Lifecycle Manager (built).** Owns the watchlist. Every word the Investigator marks rising joins it. A daemon re-checks the due words once a day (counts are daily) with the Investigator's tools plus the word's history with us; the agent decides, and picks when to look again. A word leaves the list when it took off (went mainstream: a success, with lead time), died (spread, then faded) or was a false alarm (never really rose). Everything that happens to the list is feedback for the Improver; when a word leaves, the feedback holds its whole lifecycle. (Adding lifecycle context to the published lists is left to the Website Manager.)
- **Website Manager.** Reads the context from the Investigator and the Lifecycle Manager and decides how the website is updated.
- **Improver.** Takes the Lifecycle Manager's findings (which published words really took off) and gives each agent in the pipeline tips: which signals to weigh more.

## Curator agent (later stage)
In v1 the owner maintains the AI Twitter account list by hand. Later, a **Curator** agent manages it.

- **Discover.** When a term is confirmed, look at who used it earliest. Accounts that repeatedly use terms early ("early adopters") are candidates to add. Also look at who those accounts reply to and quote.
- **Evaluate.** Check each candidate account: active, not a bot or spam account, relevant to the community.
- **Score accounts.** Track an "early-hit rate" per account: how often it used a term before the term went mainstream. Low scorers are proposed for removal.
- **Human in the loop.** The Curator proposes additions and removals with reasons; the owner approves them at first. Auto-approve only after its proposals have proven reliable.
- **Guard against echo chambers.** Keep a share of the budget for general confusion searches and random sampling, so the list does not only reinforce itself.

## Agent tools

**Investigator** (is it rising?). Every tool returns numbers computed by code; the agent decides.

| Tool | Question it answers |
|---|---|
| `post_history` | Is it used often? Is use increasing? (posts per day on X and Bluesky, from count endpoints, free) |
| `question_history` | Are people asking what it means? (per day, plus samples) |
| `account_history` | Has it been used by many different accounts over the past days, with new ones joining? Or by one account, one group, or brand-new accounts posting the same text? |
| `get_replies` | How do people react? |
| `web_search` | Is it already mainstream (explainer pages, and since when)? |
| `reference_lookup` | Is it established: Wikipedia/Wikidata entry (a word, product, company or model name), AI papers (arXiv)? |

**Decoder** (what does it mean?)

| Tool | Question it answers |
|---|---|
| `search_posts` | How is it used on X, on Bluesky, in our stored posts? Who asks about it? |
| `get_replies` | Do replies explain it? |
| `get_account` | Who uses it, and in what context (bio, recent posts)? |
| `web_search` | Do pages explain it? |

**Cost-aware agents:** per-term budgets (posts, tool rounds, up to 3 paid web searches shared by both agents, refusals logged for review), a daily cap on investigations and decodings, and the final answer comes as a tool call (no extra LLM call).

## Scoring (later, with the Lifecycle Manager)
- **Growth:** usage this week vs last week
- **Spread:** number of distinct accounts using it (most important; 50 people once beats 1 person 50 times)
- **Meaning consistency:** do people use it to mean the same thing
- **Novelty:** new term or new meaning (no mainstream explainer)

## Evals
- Compare LLMs (e.g. Claude, GPT, a small model) on Investigator verdicts, meaning accuracy and cost.
- Investigator verdicts against the mock answer key; later against what really took off (the Lifecycle Manager's findings).
- Average cost per published term.
- Lead time: date SlangKing first published a term vs date it went mainstream (Google Trends spike, first Urban Dictionary entry, first news explainer).

## Stages

| Stage | Build | Done when |
|---|---|---|
| 0 | Repo, `.env`, model-agnostic LLM layer, SQLite | Can call Claude or GPT with one setting |
| 1 | Collector (X + Bluesky) driven by `config/communities.yaml`, with budget cap, scheduled daily | Posts accumulate daily on their own |
| 2 | Scout + safety filter | Clean daily list of candidates |
| 3 | Investigator agent with tools | Each candidate gets a verdict: rising / too early / not rising |
| 4 | FastAPI + simple web page | Can browse published words in a browser |
| 5 | Decoder agent + publish (done on mock data); then Lifecycle Manager, Website Manager, Improver | Published words are re-checked and updated daily |
| 6 | Evals and README numbers | README shows real results |
| 7 | Curator agent that manages the account list (human approval first) | Curator proposals reviewed and applied |
| 8 | MCP server, more communities, memes | Later |

## Out of scope for now
- Memes (images and video formats)
- Languages other than English
