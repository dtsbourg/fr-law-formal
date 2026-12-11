"""A small format for rules extracted from prose, and the checks that keep extraction honest.

A rule here is a piecewise function of one integer input (a birth month, an
income, a headcount), written as a list of cases. Every case carries the
article it comes from and a verbatim quote of the words that state it. The
quote is checked against the article text in force, so an extraction can be
wrong about meaning but never about wording, and every number a theorem uses
can be traced back to a sentence a reader can find.

Months are counted as 12 * year + (month - 1), so arithmetic on dates is
integer arithmetic and Z3 and Lean both handle it with linear integer tactics.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field

GRAPH_PATH = "data/legi_graph.sqlite"


def M(year: int, month: int) -> int:
    """Month index of a calendar month."""
    return 12 * year + month - 1


def show(m: int) -> str:
    return f"{m // 12}-{m % 12 + 1:02d}"


def years(y: int, m: int = 0) -> int:
    """An age or duration in months."""
    return 12 * y + m


@dataclass(frozen=True)
class Case:
    lo: int | None  # first input value covered, inclusive; None = unbounded
    hi: int | None  # last input value covered, inclusive; None = unbounded
    value: int
    article: str  # e.g. "CSS L161-17-2"
    quote: str  # verbatim words of the article that state this case


@dataclass
class Rule:
    name: str  # Lean identifier
    doc: str
    cases: list[Case]
    # Inputs for which this wording says nothing (for instance "see the previous wording").
    outside: str = ""
    notes: list[str] = field(default_factory=list)

    def at(self, x: int) -> int | None:
        hits = [c.value for c in self.cases if (c.lo is None or c.lo <= x) and (c.hi is None or x <= c.hi)]
        return hits[0] if len(hits) == 1 else None


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", s).replace("’", "'").replace("“", '"').replace("”", '"')


def article_text(conn: sqlite3.Connection, code_like: str, num: str) -> str:
    rows = conn.execute(
        "SELECT text FROM nodes WHERE in_force = 1 AND text_title LIKE ? AND num = ?", (code_like, num)
    ).fetchall()
    if len(rows) != 1:
        raise LookupError(f"{code_like} {num}: {len(rows)} versions in force")
    return rows[0][0]


def check_quotes(rules: list[Rule], sources: dict[str, tuple[str, str]], conn: sqlite3.Connection) -> list[str]:
    """Every quote must appear, word for word (whitespace aside), in the article in force."""
    problems = []
    texts = {a: _flat(article_text(conn, *loc)) for a, loc in sources.items()}
    for r in rules:
        for c in r.cases:
            if c.article not in texts:
                problems.append(f"{r.name}: unknown article {c.article}")
            elif _flat(c.quote) not in texts[c.article]:
                problems.append(f"{r.name}: quote not found in {c.article}: {c.quote!r}")
    return problems
