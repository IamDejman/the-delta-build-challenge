"use client";

import { type FormEvent, useEffect, useState } from "react";

type Member = { key: string; name: string };

type Route = {
  member: string;
  name: string;
  you: boolean;
  tier: number;
  tier_name: string;
  reason: string;
};

type Result = {
  name: string;
  role: string;
  role_source: string;
  location: string;
  url: string;
  fit: number | null;
  why: string;
  evidence: string;
  routes: Route[];
};

type SearchResponse = { request: string; used_claude: boolean; results: Result[] };

type Status =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "done"; data: SearchResponse };

// The six example requests from the brief; eval/golden.json scores the same six.
const EXAMPLES = [
  "Angel investors in Berlin who have backed B2B SaaS at pre-seed",
  "Someone who has scaled a sales team in DACH from zero to 20+ people and could advise us",
  "Senior backend engineers with Python and Postgres who might be open to a new role",
  "Who could introduce me to someone at Zalando working on logistics or supply chain?",
  "Climate tech founders who raised a seed round in the last two years",
  "A fractional CFO with experience of fundraising for German GmbHs",
];

const FIT_LABEL: Record<number, string> = { 3: "Strong match", 2: "Good match" };
const TIER_LABEL = ["Connected", "Acquainted", "Know well", "Close"];

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase();
}

export default function Page() {
  const [members, setMembers] = useState<Member[]>([]);
  const [searcher, setSearcher] = useState("");
  const [request, setRequest] = useState("");
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  async function runSearch(q: string, as: string) {
    setStatus({ kind: "loading" });
    const params = new URLSearchParams({ q });
    if (as) params.set("as", as);
    window.history.replaceState(null, "", `?${params}`);
    try {
      const res = await fetch(`/api/search?${params}`);
      if (!res.ok) throw new Error(`Search failed (${res.status})`);
      setStatus({ kind: "done", data: (await res.json()) as SearchResponse });
    } catch (error) {
      const offline = error instanceof TypeError; // fetch rejects with TypeError when the API is unreachable
      const message = offline ? "Can’t reach the search service" : error instanceof Error ? error.message : "Search failed";
      setStatus({ kind: "error", message });
    }
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const q = params.get("q") ?? "";
    const as = params.get("as") ?? "";
    if (q.trim().length >= 3) {
      setRequest(q);
      setSearcher(as);
      void runSearch(q.trim(), as);
    }
    fetch("/api/members")
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(res.statusText))))
      .then((data: Member[]) => setMembers(data))
      .catch(() => setMembers([]));
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const q = request.trim();
    if (q.length < 3 || status.kind === "loading") return; // Enter's requestSubmit skips the disabled button
    await runSearch(q, searcher);
  }

  function runExample(example: string) {
    setRequest(example);
    void runSearch(example, searcher);
  }

  const loading = status.kind === "loading";

  return (
    <main>
      <h1>Who do we know?</h1>

      <form className="composer" onSubmit={onSubmit}>
        <label htmlFor="request" className="sr-only">
          Request
        </label>
        <textarea
          id="request"
          name="request"
          rows={3}
          value={request}
          onChange={(e) => setRequest(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              e.currentTarget.form?.requestSubmit();
            }
          }}
          placeholder="Product designers in Lisbon with fintech experience…"
          autoComplete="off"
          required
          minLength={3}
        />
        <div className="composer-foot">
          <fieldset className="as">
            <legend className="sr-only">Searching as</legend>
            <label className="chip">
              <input type="radio" name="as" value="" checked={searcher === ""} onChange={() => setSearcher("")} />
              Whole group
            </label>
            {members.map((m) => (
              <label key={m.key} className="chip">
                <input
                  type="radio"
                  name="as"
                  value={m.key}
                  checked={searcher === m.key}
                  onChange={() => setSearcher(m.key)}
                />
                {m.name.split(" ")[0]}
              </label>
            ))}
          </fieldset>
          <button type="submit" disabled={loading}>
            {loading ? "Searching…" : "Search"}
          </button>
        </div>
      </form>

      <ul className="examples" aria-label="Example requests">
        {EXAMPLES.map((example) => (
          <li key={example}>
            <button
              type="button"
              className={status.kind === "done" && status.data.request === example ? "example current" : "example"}
              disabled={loading}
              onClick={() => runExample(example)}
            >
              {example}
            </button>
          </li>
        ))}
      </ul>

      <section className="output" aria-live="polite" aria-busy={loading}>
        {status.kind === "loading" ? <p className="note">Reading profiles and ranking matches…</p> : null}
        {status.kind === "error" ? <p className="note error">{status.message}. Try again in a moment.</p> : null}
        {status.kind === "done" && status.data.results.length === 0 ? (
          <p className="note">No one in the group’s network fits this request. Try fewer details.</p>
        ) : null}
        {status.kind === "done" && status.data.results.length > 0 ? (
          <>
            <div className="cols" aria-hidden="true">
              <span>Person</span>
              <span>Why they fit</span>
              <span>Route</span>
            </div>
            <ol className="results">
              {status.data.results.map((r) => (
                <li key={r.url || r.name} className="person">
                  <div className="ident">
                    <span className="avatar" aria-hidden="true">
                      {initials(r.name)}
                    </span>
                    <div>
                      <h2 translate="no">
                        {r.url ? (
                          <a href={r.url} target="_blank" rel="noreferrer">
                            {r.name}
                          </a>
                        ) : (
                          r.name
                        )}
                      </h2>
                      <p className="role">{r.role || "Role unknown"}</p>
                      {r.location ? <p className="place">{r.location}</p> : null}
                      {r.fit !== null && FIT_LABEL[r.fit] ? (
                        <span className={`fit fit-${r.fit}`}>{FIT_LABEL[r.fit]}</span>
                      ) : null}
                    </div>
                  </div>
                  <div className="why">
                    <p>{r.why}</p>
                    {r.evidence ? <blockquote>“{r.evidence}”</blockquote> : null}
                  </div>
                  {r.routes.length > 0 ? (
                    <ul className="routes" aria-label={`Who knows ${r.name}`}>
                      {r.routes.map((rt) => (
                        <li key={rt.member} className="route">
                          <span className="who" translate={rt.you ? undefined : "no"}>
                            {rt.you ? "You know them directly" : rt.name}
                          </span>
                          <span className="strength">
                            <span className="meter" aria-hidden="true">
                              {TIER_LABEL.map((label, i) => (
                                <i key={label} className={i <= rt.tier ? "on" : undefined} />
                              ))}
                            </span>
                            {TIER_LABEL[rt.tier]}
                          </span>
                          <span className="reason">{rt.reason}</span>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </li>
              ))}
            </ol>
          </>
        ) : null}
      </section>
    </main>
  );
}
