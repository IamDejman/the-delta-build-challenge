"""Run the six example requests into results.md and score them against the golden set.

Usage: python -m eval.run [--no-llm] [--today 2026-12-07]
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from delta import db, search
from delta.normalize import norm_name

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--today", type=date.fromisoformat, default=date(2026, 12, 7))
    parser.add_argument("--out", default=ROOT / "results.md")
    args = parser.parse_args()

    golden = json.loads((ROOT / "eval" / "golden.json").read_text(encoding="utf-8"))
    net = db.load_network()
    mode = "retrieval only" if args.no_llm else f"Claude rerank ({search.llm.MODEL})"
    body, rows = [], []
    for i, case in enumerate(golden, 1):
        results = search.search(net, case["request"], args.today, use_llm=not args.no_llm)
        body.append(search.to_markdown(f"{i}. {case['request']}", results))
        top5 = {norm_name(r.person.name) for r in results[:5]}
        hits = [n for n in case["expected"] if norm_name(n) in top5]
        decoys = [n for n in case["decoys"] if norm_name(n) in top5]
        rows.append(f"| {i} | {len(hits)} of {len(case['expected'])} | {len(decoys)} | "
                    f"{', '.join(sorted(set(case['expected']) - set(hits))) or '-'} | {', '.join(decoys) or '-'} |")
    summary = [
        "# Results for the six example requests", "",
        f"Run on {args.today} with {mode}, as the whole group (no `--as`).", "",
        "| Request | Expected in top 5 | Decoys in top 5 | Missed | Decoys shown |",
        "|---|---|---|---|---|", *rows, "",
    ]
    Path(args.out).write_text("\n".join(summary + body), encoding="utf-8")
    print("\n".join(summary))


if __name__ == "__main__":
    main()
