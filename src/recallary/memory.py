"""Store notes, replace the ones that are out of date and find the few that matter now."""

from __future__ import annotations

import re
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

DAY = 86_400
COMMON = set("a an and are as at be but by do does for from had has have how i in is it its me my of on or our so that "
             "the their them they this to was we were what when where which who will with you your".split())
FIELDS = "id, scope, key, text, importance, created, seen, times, ended, expires"


@dataclass(frozen=True)
class Note:
    id: int
    scope: str
    key: str | None
    text: str
    importance: float
    created: float
    seen: float  # the last time this was said
    times: int  # how often it was said
    ended: float | None  # when a newer note replaced it
    expires: float | None


@dataclass(frozen=True)
class Hit:
    note: Note
    score: float
    match: float
    recency: float


def plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


class Memory:
    """Every note belongs to a scope, such as one user. A search never leaves its scope."""

    def __init__(self, path: str | Path = "recallary.db", *, half_life: float = 30.0, clock: Callable = time.time):
        self.half_life, self.clock = half_life * DAY, clock
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA secure_delete = ON")  # overwrite forgotten notes on disk
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT, key TEXT, text TEXT,
                importance REAL, created REAL, seen REAL, times INTEGER, ended REAL, expires REAL);
            CREATE INDEX IF NOT EXISTS by_scope ON notes (scope, key);
            CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(text, tokenize = 'porter unicode61');
            INSERT INTO words (words, rank) VALUES ('secure-delete', 1);""")

    def close(self) -> None:
        self.db.close()

    def _notes(self, where: str, *values) -> list[Note]:
        return [Note(*row) for row in self.db.execute(f"SELECT {FIELDS} FROM notes WHERE {where}", values)]

    def add(self, scope: str, text: str, key: str | None = None, *, importance: float = 0.5,
            days: float | None = None) -> tuple[Note, str]:
        """Save a note and say what happened: "new", "repeated" or "replaced".

        key   what the note is about, such as "home city". A new note replaces the old one with the same key.
        days  forget to use it after this many days
        """
        if not plain(text):
            raise ValueError("the note is empty")
        if not 0 <= importance <= 1:
            raise ValueError("importance goes from 0 to 1")
        now, outcome = self.clock(), "new"
        expires = now + days * DAY if days is not None else None
        with self.db:
            same = [n for n in self._notes("scope = ? AND ended IS NULL AND (expires IS NULL OR expires > ?)", scope, now)
                    if n.key == key and (key is not None or plain(n.text) == plain(text))]
            for old in same:
                if plain(old.text) == plain(text):
                    self.db.execute("UPDATE notes SET seen = ?, times = times + 1, importance = max(importance, ?), "
                                    "expires = ? WHERE id = ?", (now, importance, expires, old.id))
                    return self._notes("id = ?", old.id)[0], "repeated"
                self.db.execute("UPDATE notes SET ended = ? WHERE id = ?", (now, old.id))
                outcome = "replaced"
            id = self.db.execute("INSERT INTO notes (scope, key, text, importance, created, seen, times, expires) "
                                 "VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
                                 (scope, key, text, importance, now, now, expires)).lastrowid
            self.db.execute("INSERT INTO words (rowid, text) VALUES (?, ?)", (id, f"{key or ''} {text}"))
        return self._notes("id = ?", id)[0], outcome

    def search(self, scope: str, query: str, limit: int = 5, at: float | None = None) -> list[Hit]:
        """Find notes by words, then rank them by match (70%), recency (20%) and importance (10%).

        at  answer as of this moment: what was true then
        """
        words = [w for w in plain(query).split() if w not in COMMON]
        if not words:
            return []
        now = self.clock() if at is None else at
        rows = self.db.execute(
            f"SELECT {', '.join('n.' + f for f in FIELDS.split(', '))}, -bm25(words) FROM words "
            "JOIN notes n ON n.id = words.rowid WHERE words MATCH ? AND n.scope = ? AND n.created <= ? "
            "AND (n.ended IS NULL OR n.ended > ?) AND (n.expires IS NULL OR n.expires > ?)",
            (" OR ".join(f'"{w}"' for w in words), scope, now, now, now)).fetchall()
        best, hits = max((row[-1] for row in rows), default=0), []
        for row in rows:
            note = Note(*row[:-1])
            match = row[-1] / best if best > 0 else 1.0
            recency = 0.5 ** (max(now - note.seen, 0) / self.half_life)
            hits.append(Hit(note, 0.7 * match + 0.2 * recency + 0.1 * note.importance, match, recency))
        return sorted(hits, key=lambda h: (-h.score, h.note.id))[:limit]

    def context(self, scope: str, query: str, tokens: int = 300) -> str:
        """Pack the best notes into a block for a prompt. Four characters count as one token."""
        lines, room = [], tokens * 4
        for hit in self.search(scope, query, limit=50):
            day = time.strftime("%Y-%m-%d", time.gmtime(hit.note.seen))
            line = f"- {' '.join(hit.note.text.split())} ({day})"
            if len(line) + 1 <= room:
                lines.append(line)
                room -= len(line) + 1
        return "\n".join(lines)

    def history(self, scope: str, key: str) -> list[Note]:
        return self._notes("scope = ? AND key = ? ORDER BY created, id", scope, key)

    def forget(self, scope: str, *, id: int | None = None, key: str | None = None, everything: bool = False) -> int:
        """Delete for good, old versions included. Returns how many notes are gone."""
        if sum((id is not None, key is not None, everything)) != 1:
            raise ValueError("say what to forget: one id, one key or everything")
        found = self._notes("scope = ? AND (? OR id = ? OR key = ?)", scope, everything, id, key)
        with self.db:
            for note in found:
                self.db.execute("DELETE FROM words WHERE rowid = ?", (note.id,))
                self.db.execute("DELETE FROM notes WHERE id = ?", (note.id,))
        return len(found)
