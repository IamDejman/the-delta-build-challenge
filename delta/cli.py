"""Command line: `python -m delta.cli ingest` loads the files into Postgres."""

from __future__ import annotations

import argparse
from datetime import date

from . import db, ingest


def cmd_ingest(args: argparse.Namespace) -> None:
    net = ingest.load(args.data, today=args.today)
    db.save(net)
    google_only = sum(1 for p in net.people.values() if p.id.startswith("google:"))
    print(f"Loaded {len(net.members)} members, {len(net.people)} people "
          f"({google_only} from Google contacts only), {len(net.edges)} relationships.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="delta")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("ingest", help="Load the exports into Postgres")
    p.add_argument("--data", default=ingest.DEFAULT_DATA_DIR)
    p.add_argument("--today", type=date.fromisoformat, default=date.today())
    p.set_defaults(func=cmd_ingest)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
