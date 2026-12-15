"use client";

import { type FormEvent, useEffect, useId, useRef, useState } from "react";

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

type SearchResponse = { request: string; keyword_only: boolean; results: Result[] };

type Status =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "done"; data: SearchResponse; as: string };

type Draft = { kind: "idle" | "loading" | "error" } | { kind: "ready"; note: string; copied: boolean };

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

// A note from the searcher to the member on the best route (or to the person when the searcher knows
// them directly). The member edits, copies and sends it themselves; nothing is sent from here.
function IntroDraft({ request, searcher, result }: { request: string; searcher: string; result: Result }) {
  const [draft, setDraft] = useState<Draft>({ kind: "idle" });
  const noteRef = useRef<HTMLTextAreaElement>(null);
  const id = useId();
  const best = result.routes[0];
  const to = best.you ? result.name.split(" ")[0] : best.name;

  async function write() {
    setDraft({ kind: "loading" });
    try {
      const res = await fetch("/api/intro", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          request,
          person: result.name,
          evidence: result.evidence,
          member: best.member,
          tier: best.tier,
          searcher: searcher || null,
        }),
      });
      if (!res.ok) throw new Error(`Draft failed (${res.status})`);
      const { note } = (await res.json()) as { note: string };
      setDraft({ kind: "ready", note, copied: false });
    } catch {
      setDraft({ kind: "error" });
    }
  }

  async function copy(note: string) {
    try {
      await navigator.clipboard.writeText(note);
    } catch {
      // Clipboard API blocked (embedded browsers): copy the selection, or leave it selected to copy by hand.
      noteRef.current?.select();
      if (!document.execCommand("copy")) return;
    }
    setDraft({ kind: "ready", note, copied: true });
  }

  if (draft.kind === "ready") {
    return (
      <div className="draft open">
        <label htmlFor={id} className="sr-only">
          Note to {to}
        </label>
        <textarea
          id={id}
          ref={noteRef}
          rows={8}
          value={draft.note}
          onChange={(e) => setDraft({ kind: "ready", note: e.target.value, copied: false })}
          autoFocus
        />
        <button type="button" onClick={() => void copy(draft.note)}>
          {draft.copied ? "Copied" : "Copy"}
        </button>
      </div>
    );
  }

  return (
    <div className="draft">
      <button type="button" disabled={draft.kind === "loading"} onClick={() => void write()}>
        {draft.kind === "loading" ? "Drafting…" : <>Draft a note to <span translate="no">{to}</span></>}
      </button>
      {draft.kind === "error" ? <p className="error">Couldn’t draft the note. Try again.</p> : null}
    </div>
  );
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
      setStatus({ kind: "done", data: (await res.json()) as SearchResponse, as });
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
            {status.data.keyword_only ? (
              <p className="note fallback">Keyword matches only. The AI ranking is unavailable right now.</p>
            ) : null}
            <div className="cols" aria-hidden="true">
              <span>Person</span>
              <span>Why they fit</span>
              <span>Route</span>
            </div>
            <ol key={`${status.data.request}|${status.as}`} className="results">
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
                  {r.routes.length > 0 ? (
                    <IntroDraft request={status.data.request} searcher={status.as} result={r} />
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
