# Pooled network search

Draft. Completed in the last build step.

## Simpler choices

Each time a choice came up, we took the simpler option. They are listed here with the reason.

### Ingest and merge

- **Postgres holds the network; search runs in memory.** `ingest` drops and rebuilds three tables
  (`member`, `person`, `edge`) from the files on every run, so there are no migrations. Search reads
  all 543 people into memory and scores them in Python: at this size that is faster and simpler than
  SQL full-text search.
- **Members are found from the export folders.** Each `*_linkedin_export` folder is one member; their
  key is their first name in lowercase (`--as tom`). Their own profile URL is the one URL that takes
  part in every message they have.
- **Experience never sets the role.** The role is the enrichment headline, else the most common
  Company and Position across Connections rows. Experience contradicts the headline in 181 profiles,
  so it is passed on only as unverified history.
- **Google contacts match by email, then by a unique name.** Company agreement is not used to score
  confidence: on this data no name match is ambiguous.
- **Emails are never displayed.** They are match keys only, so they need no validation.
- **Messages with people outside the pool are ignored.** There are none in this data once recipient
  URLs that contain a comma are split correctly.
- **Locations are stored as given and compared at city level** (`Berlin Metropolitan Area` and
  `Berlin, Germany` are both `berlin`).

### Relationship strength

- **Four tiers, no numeric score.** Close, Know well, Acquainted, Connected. The highest tier any
  signal reaches wins; ties break on years since connecting, then message count.
- **Keyword stems, not a classifier.** Notes and message texts map to families through one table of
  short stems in `delta/strength.py`. Unmatched note text counts as Acquainted.
- **"Congrats on the new role" is polite, not warm.** It is the kind of message people send to
  acquaintances, so on its own it does not lift a route.
- **Close needs 8 or more two-way messages.** On this data two-way threads have 2 to 7 messages or
  8 to 14, so 8 sits in the natural gap.
- **The route says "Google contact note", not the note itself.** Tom's private notes stay private;
  the tier carries their meaning.

### Search

- **BM25 in plain Python, no embeddings.** Retrieval indexes the current role, about, skills and
  Connections roles (not the noisy experience) and keeps the top 40 for Claude. A test checks that
  every golden-set person is in that top 40.
- **Claude reranks; code checks its evidence.** Each judgement must quote the profile exactly, or it
  is dropped. Below fit 2 is dropped. Order is fit, then the best route's tier.
- **Without Claude, relevance alone orders results.** Route tier only breaks ties between equal fit
  scores; with no fit score it would push weak matches with close friends above strong matches.
- **Names are not sent to Claude.** The reranker sees role, location, about, skills and history, which
  is all it needs; names stay local.
- **The LLM cache is local and gitignored** (`.cache/llm`). It holds text derived from the data pack,
  which stays out of the repository.
- **Server-side refusal fallback is on** (`fallbacks: "default"`), so a declined request is retried on
  the model Anthropic recommends instead of failing.

### API and web interface

- **The API reads the network once per process.** Restart it after running `ingest` again.
- **Next.js proxies `/api` to FastAPI** through a rewrite, so the browser talks to one origin and the
  API needs no CORS setup.
