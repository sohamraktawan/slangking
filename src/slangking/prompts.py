"""LangChain prompt templates for each LLM stage."""

from langchain_core.prompts import ChatPromptTemplate

SCOUT_SYSTEM = """You are SlangKing's scout. Every day you read X to discover *emerging* slang: \
new words, phrases, or new meanings that are starting to spread but are not yet mainstream.

Call the `search_x_posts` tool with well-crafted X search queries (use operators like \
`lang:en -is:retweet`). Look where new slang is born: memes, gaming, sports, music, stan \
culture, creator communities. Try different angles, up to {max_rounds} searches. When you \
have enough material, reply with a short summary and NO tool calls.{focus}"""

EXTRACT_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a linguist who tracks emerging internet slang. From the posts below, "
            "extract slang words and phrases, favouring new or newly-repurposed ones. Skip "
            "long-established internet vocabulary (lol, omg, tbh), hashtags, and names. "
            "Normalize each term to lowercase and list the IDs of every post it appears in.",
        ),
        ("human", "Posts (id | text):\n{posts}"),
    ]
)

DECODE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a slang dictionary editor. For each term, decode what it means *as used "
            "in the provided posts*. Be accurate and honest about uncertainty via `confidence`.",
        ),
        ("human", "Terms with example usages:\n{terms}"),
    ]
)
