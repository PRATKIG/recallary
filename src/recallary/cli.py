from __future__ import annotations

import argparse
import calendar
import json
import sqlite3
import sys
import time
from pathlib import Path

from . import Memory, __version__


def moment(text: str) -> float:
    return float(calendar.timegm(time.strptime(text, "%Y-%m-%d")))


def day(at: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(at))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="recallary", description="Long-term memory for AI agents.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--db", default="recallary.db")
    parser.add_argument("--scope", default="default", help="whose memory this is, such as a user id")
    parser.add_argument("--today", type=moment, metavar="DATE", help="pretend it is this day (YYYY-MM-DD)")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    add = commands.add_parser("add", help="save a note")
    add.add_argument("text")
    add.add_argument("--key", help="what it is about. Replaces the note with the same key")
    add.add_argument("--importance", type=float, default=0.5)
    add.add_argument("--days", type=float, help="how long it stays useful")
    commands.add_parser("load", help="save many notes from a JSONL file").add_argument("file")
    search = commands.add_parser("search", help="find notes")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=5)
    search.add_argument("--at", type=moment, metavar="DATE", help="what was known and true on this day")
    context = commands.add_parser("context", help="print the best notes for a prompt")
    context.add_argument("query")
    context.add_argument("--tokens", type=int, default=300)
    commands.add_parser("history", help="show every version of a note").add_argument("key")
    forget = commands.add_parser("forget", help="delete notes for good")
    what = forget.add_mutually_exclusive_group(required=True)
    what.add_argument("--id", type=int)
    what.add_argument("--key")
    what.add_argument("--everything", action="store_true")
    args = parser.parse_args(argv)
    try:
        now = [args.today]
        memory = Memory(args.db, clock=lambda: time.time() if now[0] is None else now[0])
        if args.command == "add":
            note, outcome = memory.add(args.scope, args.text, args.key, importance=args.importance, days=args.days)
            print(f"{outcome}: #{note.id}")
        elif args.command == "load":
            count = {"new": 0, "repeated": 0, "replaced": 0}
            for line in filter(str.strip, Path(args.file).read_text().splitlines()):
                item = json.loads(line)
                now[0] = moment(item.pop("date")) if "date" in item else args.today
                count[memory.add(args.scope, **item)[1]] += 1
            print(", ".join(f"{n} {name}" for name, n in count.items()))
        elif args.command == "search":
            for hit in memory.search(args.scope, args.query, args.limit, args.at):
                print(f"{hit.score:.2f}  #{hit.note.id} {hit.note.text}")
                print(f"      match {hit.match:.2f}, recency {hit.recency:.2f}, importance {hit.note.importance:.2f}, "
                      f"last said {day(hit.note.seen)}")
        elif args.command == "context":
            print(memory.context(args.scope, args.query, args.tokens))
        elif args.command == "history":
            for note in memory.history(args.scope, args.key):
                print(f"{day(note.created)} to {day(note.ended) if note.ended else 'now':<10}  {note.text}")
        else:
            print(f"forgot {memory.forget(args.scope, id=args.id, key=args.key, everything=args.everything)} notes")
        memory.close()
        return 0
    except (OSError, ValueError, TypeError, sqlite3.Error) as error:
        print(f"recallary: {error}", file=sys.stderr)
        return 2
