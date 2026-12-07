# SPEC: Pooled network search

## Goal

One request in plain language returns ranked people from the pooled networks of Lerato, Jonas,
Priya and Tom. Each result shows why the person fits and the best route to them: which group
member knows them, and how well.

## What the data looks like (measured, not assumed)

| Finding | Number | Consequence |
|---|---|---|
| Connection rows across 4 exports | 968 | Notes lines precede the header; skip to `First Name,` |
| Unique people after URL normalisation | 528 | Overlap is large: 218 people in 2 networks, 92 in 3, 10 in all 4 |
| Same normalised name with different URLs | 0 | URL is a sufficient merge key for LinkedIn rows |
| URLs with trailing slash | 43 | Normalise: lowercase, drop scheme, `www.`, query, trailing `/` |
| Duplicate rows inside one export | 4 people | Collapse; keep the earliest `Connected On` |
| Deleted accounts (`LinkedIn Member`, no URL) | 4 | Drop |
| Names with emoji or `, MBA` | 30 | Clean for matching and display |
| Rows with an email | 40 of 968; 23 of 115 emails in the pack are non-ASCII | Emails are match keys only |
| Enrichment coverage | 456 of 528 | 72 people only have the Connections snapshot |
| Enrichment `fetched_at` later than today | 25 | The date is unknown; the content is still used |
| Enrichment current `experience` contradicts the headline | 181 | `experience` is noise (Svenja Albrecht: headline Zalando, experience Tessera Health) |
| Headlines that name no company | 168 of 456 | Need a company fallback |
| Same person, different company or title across exports | 58 | Snapshots are stale; resolve one current role |
| Message edges that are one-way | 187 of 314 | Reciprocity is a strength signal |
| Messages | 1,088, 12 distinct texts | Text maps to warmth families |
| Tom's Google contacts | 75: 60 match LinkedIn by name (0 ambiguous), 5 by email, 15 not on LinkedIn | Notes are the strongest closeness signal, but only Tom has them |
| Group members inside the pool | 0 | Sanity check only |

## What we build

### 1. Ingest

Load the 4 exports, Tom's Google contacts and the enrichment JSONL into one SQLite file with
`person` and `edge` (group member to person, with message counts and strength inputs aggregated).

### 2. Merge people

- LinkedIn rows: merge on normalised URL only.
- Google contacts to LinkedIn: match on normalised email, else normalised full name, accepted
  only when the name is unique in the pool. Agreeing company raises confidence; it is not required.
- No fuzzy name merge across LinkedIn rows: not needed, and it would merge namesakes.
- Emails are match keys only, compared after lowercasing and transliteration (`ä` to `a`). We never
  generate or repair an address; one that fails validation is not displayed.

### 3. Resolve the current role

1. Enrichment headline.
2. The most common Company and Position across Connections rows (fills the company when the
   headline names none).
3. Enrichment `experience` only when it agrees with one of the above.

Every result shows which source its role came from. The rerank prompt labels `experience` as
unverified history.

### 4. Relationship strength (the route)

Four tiers per (group member, person) edge: Close, Know well, Acquainted, Connected.

| Signal | Effect |
|---|---|
| Contact note in the "family / close friend / trusted" family | Close |
| Contact note in the "neighbour / sport / coffee" family | Know well |
| Contact note in the "met at event / intro via" family, or any other note | Acquainted |
| Two-way messages, 8 or more, warm texts, last within 12 months | Close |
| Two-way messages with warm or practical texts | Know well |
| One-way messages, or only "thanks for connecting" texts | Acquainted |
| Connection only | Connected |
| Years since `Connected On`, then message count | Tie-break within a tier |

The highest tier any signal reaches wins. Phrase families live in one config table of short
keyword stems, not full sentences from the data; unmatched text falls to the default tier above.

Each route says why: "Tom: close (Google contact note; 14 messages, two-way, last Nov 2026)".
Results list every group member who knows the person, strongest first: 320 of 528 people are known
by two or more members, so the best route leads and the others are fallbacks. When the searcher
(`--as`) knows the person, the route reads "You know them directly".

### 5. Search

LLM: Claude Opus 5.5, model ID from an environment variable (default `claude-opus-5-5`), through
the Anthropic Python SDK with structured outputs. Responses are cached on disk so `results.md` is
reproducible. Without an API key, search falls back to retrieval scores only, so tests and ingest
never need the network.

1. **Parse.** The LLM turns the request into soft preferences (role, seniority, location,
   company, time window) plus search terms, including its own synonym expansions.
2. **Retrieve.** BM25 over headline, about, skills and the Connections role keeps the top 40.
   Parsed preferences boost scores; they never remove anyone. Only explicit CLI flags filter
   hard, and a person with an unknown value passes.
3. **Rerank.** The LLM gets today's date (`--today`, default the run date) and each candidate's
   profile, scores fit 0 to 3, and quotes its evidence. A time window is met when any part of the
   stated period falls inside it. Below 2 is dropped. Each quote must be a substring of the
   profile, or the score is dropped.
4. **Order.** Fit score, then route tier, for every request.

Locations are normalised (`Berlin Metropolitan Area` is Berlin).

### 6. Interface and deliverables

- CLI: `search "<request>" [--as tom] [--location berlin] [--today 2026-12-07]`, printing Markdown.
- A script runs the six example requests into `results.md`.
- `README.md`: how to run, approach, trade-offs, what is next, consent and GDPR.

## Rules for the ranking code

- No person names and no rules written for one example request. The six requests run through the
  same path as any other.
- Names appear only in the golden-set eval file, never in code that produces results.

## Out of scope, in the order we cut if time runs short

1. JSON output and explicit filter flags.
2. The 0 to 1 strength score (tiers only).
3. Intro message drafting, web UI, live connectors, embeddings, paths beyond the group.

If time remains: shared employers from the members' own `Positions.csv`.

## How we know results are good

- **Golden set.** Hand-labelled from reading the data. For each request: people who must be in
  the top 5, people who may appear, and decoys that must not be in the top 5.

  | Request | Expected | Acceptable | Decoys |
  |---|---|---|---|
  | 1 Angels, B2B SaaS, pre-seed | Katrin Vogelsang, Adaeze Okonkwo, Florian Achterberg | | Founders "backed by great angels" |
  | 2 Scaled DACH sales 0 to 20+ | Henrik Sandmann, Bettina Kowalczyk | | Marcus Whitfield (US), engineers "passionate about scalable architecture" |
  | 3 Senior Python/Postgres, open to move | Tobias Reinholt, Ifeoma Adeyemi | Chiara Benedetti | Mia Sommerfeld (student) |
  | 4 Intro to Zalando logistics | Svenja Albrecht, Rafael Teixeira | Dominik Krause | Zalando marketing and engineering |
  | 5 Climate founders, seed in last 2 years | Amara Nwosu, Ole Thomsen | | Greta Lindholm (seed 2021), Paul Ehlers (investor) |
  | 6 Fractional CFO, German GmbH fundraising | Anja Riedel, Daniel Marquardt | | Bettina Kowalczyk (CRO), Ursula Bach (corporate CFO) |

  Report expected hits in the top 5 and decoys in the top 5.
- **Unit tests.** URL and name normalisation, notes-line skipping, duplicate collapse, Google
  contact matching, role resolution (headline over contradicting experience, future `fetched_at`),
  strength tiers (two-way beats one-way, notes beat connection-only), evidence quote check.
- **Sanity checks after ingest.** 528 LinkedIn people plus 15 Google-only contacts, no group member
  in `person`, every edge points to a person.
