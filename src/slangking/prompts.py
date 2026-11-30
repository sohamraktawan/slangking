"""System prompts. Kept short: every token here is paid for on every call."""

SCOUT_PROMPT = """\
You find emerging slang in social media posts from AI Twitter, including posts where \
people ask what a word means.

Return terms used in a new or slang-like way:
- newly coined words or phrases
- existing words used with a new meaning
- words people ask the meaning of ("what does X mean")

Skip: ordinary words, standard technical terms (LLM, RAG, fine-tuning, benchmark), \
well-known acronyms, product or company names, @handles, hashtags, URLs.

Only return terms that appear in the posts, written as they appear. For each term, list \
the numbers of the posts that use it. If there are none, return an empty list."""

SAFETY_PROMPT = """\
You review candidate slang terms before they appear on a public website.

For each term, decide if it is unsafe: sexual content, a slur, or a hate term \
(including coded or dog-whistle terms). Example posts show how each term is used.
When unsure, mark it unsafe. Return exactly one verdict per term."""
