"use client";

import { type FormEvent, useEffect, useState } from "react";

type Member = { key: string; name: string };

type Result = {
  name: string;
  role: string;
  role_source: string;
  location: string;
  url: string;
  fit: number | null;
  why: string;
  evidence: string;
  best_route: string;
  other_routes: string[];
};

type SearchResponse = { request: string; used_claude: boolean; results: Result[] };

type Status =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "done"; data: SearchResponse };

const FIT_LABEL: Record<number, string> = { 3: "Strong match", 2: "Good match" };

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
      setStatus({ kind: "error", message: error instanceof Error ? error.message : "Search failed" });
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

  const loading = status.kind === "loading";

  return (
    <main>
      <h1>Who Do We Know?</h1>
      <form onSubmit={onSubmit}>
        <label htmlFor="request">Request</label>
        <textarea
          id="request"
          name="request"
          rows={2}
          value={request}
          onChange={(e) => setRequest(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              e.currentTarget.form?.requestSubmit();
            }
          }}
          placeholder="Angel investors in Berlin who back B2B SaaS…"
          autoComplete="off"
          required
          minLength={3}
        />
        <div className="row">
          <label htmlFor="searcher">Searching as</label>
          <select id="searcher" value={searcher} onChange={(e) => setSearcher(e.target.value)}>
            <option value="">Anyone in the group</option>
            {members.map((m) => (
              <option key={m.key} value={m.key}>
                {m.name}
              </option>
            ))}
          </select>
          <button type="submit" disabled={loading}>
            {loading ? "Searching…" : "Search"}
          </button>
        </div>
      </form>

      <section aria-live="polite" aria-busy={loading}>
        {status.kind === "error" && <p className="error">{status.message}. Try again in a moment.</p>}
        {status.kind === "done" && status.data.results.length === 0 && (
          <p className="empty">No one in the group’s network fits this request.</p>
        )}
        {status.kind === "done" && status.data.results.length > 0 && (
          <ol className="results">
            {status.data.results.map((r) => (
              <li key={r.url || r.name} className="card">
                <div className="head">
                  <h2>{r.url ? <a href={r.url} target="_blank" rel="noreferrer">{r.name}</a> : r.name}</h2>
                  {r.fit !== null && FIT_LABEL[r.fit] && <span className={`fit fit-${r.fit}`}>{FIT_LABEL[r.fit]}</span>}
                </div>
                <p className="role">
                  {r.role || "Role unknown"}
                  {r.location && ` · ${r.location}`}
                </p>
                <p>{r.why}</p>
                {r.evidence && <blockquote>“{r.evidence}”</blockquote>}
                {r.best_route && <p className="route">{r.best_route}</p>}
                {r.other_routes.length > 0 && (
                  <ul className="others">
                    {r.other_routes.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ol>
        )}
      </section>
    </main>
  );
}
