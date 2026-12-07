# Pooled network search

Draft. Completed in the last build step.

## Simpler choices

Each time a choice came up, we took the simpler option. They are listed here with the reason.

### Ingest and merge

- **In-memory model, not SQLite.** The data loads in well under a second on every run, so there is
  no database file to build, migrate or keep in sync.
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
