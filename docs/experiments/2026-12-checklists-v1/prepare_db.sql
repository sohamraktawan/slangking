-- Prepare the experiment DB: a copy of the 20-day mock run (data/slangking.mock.db) with the
-- old run's results removed. Run on the COPY only:
--   sqlite3 data/slangking.mock.db ".backup data/checklist.mock.db"
--   sqlite3 data/checklist.mock.db < docs/experiments/2026-12-checklists-v1/prepare_db.sql
-- Kept: the collected posts (Nov 1-20) and the collector's api_usage rows (so `collect` reads
-- nothing new), and lookup_cache (mock lookups).
DELETE FROM term_posts;
DELETE FROM investigations;
DELETE FROM decodings;
DELETE FROM publications;
DELETE FROM terms;
DELETE FROM safety_checks;
DELETE FROM agent_tool_calls;
DELETE FROM llm_calls;
-- What the agents read in the old run: removed, so they get the same budget room again.
DELETE FROM api_usage WHERE community IN ('investigator', 'decoder');
DELETE FROM posts WHERE community IN ('investigator', 'decoder');
VACUUM;
