# Pooled network search

Four friends pool their LinkedIn and Google networks. Ask in plain language ("angel investors in
Berlin who back B2B SaaS") and get ranked people, each with why they fit, a quote from their profile
as evidence, and the best route: who in the group knows them, and how well.

## How to run

Needs Python 3 (built on 3.15), Node 20+, and a local Postgres 14+. Put the data pack in
`delta_build_challenge_data/` at the repo root (it is gitignored).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
createdb delta
cp .env.example .env        # add ANTHROPIC_API_KEY, or run `ant auth login` instead
.venv/bin/python -m delta.cli ingest
.venv/bin/python -m delta.cli search "Fractional CFO for a seed startup" --as tom
```

Web page for the rest of the group (two terminals):

```bash
.venv/bin/uvicorn delta.api:app --port 8000
npm --prefix web install && npm --prefix web run dev     # open http://localhost:3000
```

Eval and tests:

```bash
.venv/bin/python -m eval.run           # runs the six example requests into results.md
createdb delta_test && .venv/bin/pytest
```

Without an API key everything still runs: search falls back to retrieval only and says so.
Add `--no-llm` to force that.

## Approach

1. **Ingest and merge** (`delta/ingest.py`). Read the four LinkedIn exports, the Google contacts
   and the enrichment file. LinkedIn rows merge on normalised profile URL; Google contacts attach by
   email, then by a name that is unique in the pool; the rest become Google-only people. The current
   role comes from the enrichment headline, else the most common Connections record. The result is
   543 people and 975 member-to-person relationships, stored in Postgres (`delta/db.py`).
2. **Relationship strength** (`delta/strength.py`). Each relationship gets one of four tiers from
   Tom's Google notes and the message history (two-way, warm, recent, how many). A route reads like
   `Jonas: close (11 messages, two-way, last Oct 2026; connected since 2020)`.
3. **Search** (`delta/search.py`). Claude parses the request into role, location, company and
   search terms. BM25 picks the top 40 profiles. Claude scores each for fit (0 to 3), writes why, and
   quotes the profile; code drops any quote that is not in the profile and anything below fit 2.
   Results order by fit, then by the strength of the best route.
4. **Draft the intro** (`delta/intro.py`). Each result has a "Draft a note" button. One more Claude
   call writes a short note from the searcher to the member on the best route, or to the person when
   the searcher knows them directly, using only the request, the quote and the tie. The member edits
   it, copies it and sends it themselves: the tool contacts no one.
5. **Interfaces.** A CLI (`delta/cli.py`), a FastAPI service (`delta/api.py`) and a one-page
   Next.js app (`web/`). A member types a request or taps one of the six example requests, picks
   who is searching, and gets one row per person: who they are, why they fit, and who knows them.
6. **Eval** (`eval/`). An AI-labelled golden set for the six requests (I spot-checked three by
   hand): who must appear, who is acceptable, and decoys that look right but are not.
   `eval/run.py` scores a run and writes `results.md`. Names live only there; the ranking code has
   no names and no per-request rules.

## Assumptions

- **"Open to a new role"** means the profile says so.
- **DACH** is Germany, Austria and Switzerland.
- **"In the last two years"** means since 7 December 2024, two years before the build day.
- **Fit ranks before route, on purpose.** A strong match through a weak route comes above a weak
  match through a close friend: an introduction is only worth asking for if the person fits.

## Results

`results.md` holds the full output for the six example requests, run with Claude's rerank as the
whole group.

| Request | Expected in top 5 | Decoys shown |
|---|---|---|
| 1 | 3 of 3 | 0 |
| 2 | 2 of 2 | 0 |
| 3 | 2 of 2 | 0 |
| 4 | 2 of 2 | 0 |
| 5 | 2 of 2 | 0 |
| 6 | 2 of 2 | 0 |

Retrieval alone (`--no-llm`) finds 12 of 13 and shows 5 decoys in the top 5. Every expected person
is in the top 40 handed to Claude (a test checks this), so the rerank's job is to read intent and
push decoys out. A full run of the six requests takes about two and a half minutes uncached.

## Trade-offs

- **Stack.** The spec planned SQLite and a CLI. I chose Postgres, FastAPI and Next.js to match
  Delta's stack, and it gives non-technical members a web page. The cost is three processes to run
  locally.
- **An LLM in the loop.** Claude reads intent ("backed at pre-seed", "left in the last year") far
  better than keywords, at the cost of 20 to 25 seconds per uncached query and one API call.
  Answers are cached on disk, and search still works without it.
- **Keyword tiers.** Relationship tiers come from a short table of word stems. They are easy to read
  and test, but miss warmth phrased in other ways or other languages.
- **Rebuild on every ingest.** Simple and always consistent with the files, but slow at a much
  larger scale and it cannot keep anything users add in the app.
- **No sign-in.** Anyone who can reach the page can search as any member. Fine on one laptop; not
  fine on a server.

## Known limits

- **The golden set is six requests.** The scores show the method works on these six, not that it
  generalises.
- **Unseen queries can surface weak matches.** One query outside the golden set gave a weak match
  drawn from the experience field, which is unverified history.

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
  short stems in `delta/strength.py`. Unmatched note text counts as Acquainted. Messages are reduced
  to two flags at ingest, so the tiers never need the text again.
- **"Congrats on the new role" is polite, not warm.** It is the kind of message people send to
  acquaintances, so on its own it does not lift a route.
- **Close needs 8 or more two-way messages.** On this data two-way threads have 2 to 7 messages or
  8 to 14, so 8 sits in the natural gap.
- **Routes list strongest first.** When the searcher's own link ties another member's, theirs
  leads and reads "You know them directly". A weaker link of their own still shows, below the
  stronger route.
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
- **Name fields are not sent to Claude.** The reranker sees role, location, about, skills and
  history, which is all it needs; the name fields stay local.
- **A full name in the request returns that person directly.** "Who knows Katrin Vogelsang?" matches
  the name in code and shows the routes, with no retrieval and no Claude call. A first name alone
  does not match.
- **The LLM cache is local and gitignored** (`.cache/llm`). It holds text derived from the data pack,
  which stays out of the repository.

### API and web interface

- **The API reads the network once per process.** Restart it after running `ingest` again.
- **One row per person on desktop.** Each result is a white card with three columns: person,
  why they fit, route. Below 900px the columns stack inside the card.
- **The six example requests are chips under the search box.** Tapping one runs it. They are
  written out in `web/app/page.tsx`; `eval/golden.json` holds the same six with their answers.
- **One accent colour.** White cards on a light background, near-black text, and blue for
  actions, the selected chip and route strength. Members are told apart by name, not colour.
- **The search lives in the URL** (`?q=...&as=tom`), so a search can be reloaded or shared.
- **Next.js proxies `/api` to FastAPI** through a rewrite, so the browser talks to one origin and the
  API needs no CORS setup.

### Draft the intro

- **One call per click, not per search.** Drafting every result up front would add ten calls to each
  search, and most results never need a note. A draft takes a few seconds and is cached.
- **Names never reach Claude.** The prompt says `[TO]` and `[PERSON]`; code fills in the names and
  adds the sender's first name as the signature.
- **The tie sets the tone but is never named.** A weak tie gets an ask that is easy to refuse.
- **Without Claude a template writes the note**, so the button still works offline.
- **Copy, not send.** The member edits the note and sends it from their own account.

## How I used AI

- **Claude Code wrote the code** from my spec and build order, under rules I set: emails are
  match keys only, and the ranking code holds no names or per-request rules.
- **Claude Opus 5.5 runs inside the product**, parsing each request, reranking the top 40
  and drafting intro notes.
- **Claude labelled the golden set**, and I spot-checked three by hand.
- **I caught a results run made without the rerank.** It showed the 5 decoys that retrieval alone
  lets through, so I reran it with Claude's rerank.
- **I hand-checked the quotes and labels** in the results.

## What's next

- Grow the golden set past six requests, and add requests where the answer is nobody.
- Sign-in per member, so "searching as" comes from the session and each member's private notes stay
  theirs.
- Feedback on results ("intro made", "not relevant") to tune the tiers and the rerank.
- Postgres full-text search or embeddings once the pool is too big to score in memory.

## Consent and GDPR

The people in these networks never agreed to be searched by this group, so the tool treats their
data as borrowed.

- **Lawful basis: legitimate interest.** A small private group looking for warm introductions has
  a real interest, the people found expect to be reachable through LinkedIn, and nothing is sent
  to them. Asking about 540 people for consent first is not practical. The balancing test holds
  only while the safeguards below stay in place.
- **Opt-out.** Anyone can ask to be left out. Add their LinkedIn URL or email, one per line, to
  `optout.txt` at the repo root (gitignored) and run `ingest` again: they and every relationship
  to them are removed. Clear `.cache/llm` at the same time.
- **Message text is never stored.** Ingest reads each message once, keeps two flags (warm,
  practical) plus counts and the last date, and drops the text. Postgres holds no message content.
- **Private notes stay private.** A member's Google contact note can raise a tier ("Tom: close"),
  and everyone in the group sees that tier, but the note itself is never shown or sent anywhere.
- **Minimum data shown.** Results show name, role, location, LinkedIn URL and the routes. Emails
  are used only to match records and are never displayed.
- **Minimum data sent out.** Claude sees role, location, about, skills and work history. It never
  sees name fields, emails, notes or messages. A draft note sends only the request, the profile quote
  and the tie strength. For production, use the Anthropic API under a data
  processing agreement.
- **Private to the group.** It runs locally with no public deployment. The data pack, `optout.txt`
  and anything derived from the data (`.cache/`) are gitignored and never committed.
- **Deletion.** Ingest rebuilds every table from the files, so a re-run after an opt-out or after
  removing an export leaves nothing behind in Postgres.
- **Tell the contacts.** People whose data the group holds should be told it is processed, by
  whom, why, and how to opt out (GDPR Article 14, since the data did not come from them).
- **Still open before wider use.** Sign-in per member, a retention period for the exports, and a
  way for people to see what is held about them.
