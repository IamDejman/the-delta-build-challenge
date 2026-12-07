"""Command line: `ingest` loads the files into Postgres; `search` answers one request."""

from __future__ import annotations

import argparse
from datetime import date

from . import db, ingest, search


def cmd_ingest(args: argparse.Namespace) -> None:
    net = ingest.load(args.data, today=args.today)
    opted_out = ingest.apply_optout(net, ingest.read_optout(args.optout))
    db.save(net)
    google_only = sum(1 for p in net.people.values() if p.id.startswith("google:"))
    print(f"Loaded {len(net.members)} members, {len(net.people)} people "
          f"({google_only} from Google contacts only), {len(net.edges)} relationships. "
          f"Opted out: {opted_out}.")


def cmd_search(args: argparse.Namespace) -> None:
    net = db.load_network()
    if args.searcher and args.searcher not in net.members:
        raise SystemExit(f"--as must be one of: {', '.join(sorted(net.members))}")
    results = search.search(net, args.request, args.today, args.searcher, args.location, args.limit,
                            use_llm=not args.no_llm)
    print(search.to_markdown(args.request, results))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="delta")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("ingest", help="Load the exports into Postgres")
    p.add_argument("--data", default=ingest.DEFAULT_DATA_DIR)
    p.add_argument("--optout", default=ingest.DEFAULT_OPTOUT, help="File of LinkedIn URLs or emails to leave out")
    p.add_argument("--today", type=date.fromisoformat, default=date.today())
    p.set_defaults(func=cmd_ingest)
    p = sub.add_parser("search", help="Find people for a request")
    p.add_argument("request")
    p.add_argument("--as", dest="searcher", help="Group member searching, e.g. tom")
    p.add_argument("--location", help="Only people in this city (unknown locations pass)")
    p.add_argument("--today", type=date.fromisoformat, default=date.today())
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--no-llm", action="store_true", help="Retrieval scores only")
    p.set_defaults(func=cmd_search)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
