"""L2 HTML Table Bracket Parser + Z3 Solver for French Codes (LEGI XML)."""

from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from lxml import html as lxml_html
import z3

DB_PATH = "data/legi_codes.sqlite"

# Number parser (handles spaces, non-breaking spaces, thin spaces, optional decimals)
NUM_STR = r"\d{1,3}(?:[\s\u00a0\u202f]\d{3})+|\d+"

# Patterns for a single table cell describing a numeric interval
# Returns (lo_op, lo_val, hi_op, hi_val, unit_hint) where op in ('<', '<=', '>', '>=', '==')
CELL_PATTERNS = [
    # "de X à Y" / "entre X et Y" / "X à Y" / "de X € à Y €" (require "à" or "et", never bare hyphen "84-1" IDs!)
    (
        "range",
        re.compile(
            rf"^(?:de\s+|entre\s+)?(?P<lo>{NUM_STR})\s*(?:€|euros?|%|salariés?|habitants?|ans?|mois|jours?|m2|m²|kW|kVA|tonnes?)?\s*"
            rf"(?:à|et)\s*(?P<hi>{NUM_STR})\s*(?P<unit>€|euros?|%|salariés?|habitants?|ans?|mois|jours?|m2|m²|kW|kVA|tonnes?)?\.?$",
            re.IGNORECASE,
        ),
    ),
    # "supérieur à X et inférieur ou égal à Y" / "plus de X et jusqu'à Y" / "> X et <= Y"
    (
        "double_bound",
        re.compile(
            rf"^(?P<op1>supérieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+supérieur(?:e|s|es)?\s+à|supérieur(?:e|s|es)?\s+à|plus\s+de|au\s+moins|au-delà\s+de|>=|≥|>)\s*"
            rf"(?P<lo>{NUM_STR})\s*(?:€|euros?|%|salariés?|habitants?|ans?|mois|jours?|m2|m²|kW|kVA|tonnes?)?\s*"
            rf"(?:et|,)\s*"
            rf"(?P<op2>inférieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+inférieur(?:e|s|es)?\s+à|inférieur(?:e|s|es)?\s+à|moins\s+de|au\s+plus|jusqu'à|n'excédant\s+pas|<=|≤|<)\s*"
            rf"(?P<hi>{NUM_STR})\s*(?P<unit>€|euros?|%|salariés?|habitants?|ans?|mois|jours?|m2|m²|kW|kVA|tonnes?)?\.?$",
            re.IGNORECASE,
        ),
    ),
    # Single upper bound: "inférieur à X", "inférieur ou égal à X", "moins de X", "jusqu'à X", "<= X", "< X"
    (
        "upper",
        re.compile(
            rf"^(?P<op>inférieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+inférieur(?:e|s|es)?\s+à|au\s+plus\s+égal(?:e|s|es)?\s+à|strictement\s+inférieur(?:e|s|es)?\s+à|inférieur(?:e|s|es)?\s+à|moins\s+de|jusqu'à|au\s+plus|n'excédant\s+pas|<=|≤|<)\s*"
            rf"(?P<val>{NUM_STR})\s*(?P<unit>€|euros?|%|salariés?|habitants?|ans?|mois|jours?|m2|m²|kW|kVA|tonnes?)?\.?$",
            re.IGNORECASE,
        ),
    ),
    # Single lower bound: "supérieur à X", "supérieur ou égal à X", "plus de X", "au moins X", "à partir de X", ">= X", "> X"
    (
        "lower",
        re.compile(
            rf"^(?P<op>supérieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+supérieur(?:e|s|es)?\s+à|au\s+moins\s+égal(?:e|s|es)?\s+à|strictement\s+supérieur(?:e|s|es)?\s+à|supérieur(?:e|s|es)?\s+à|plus\s+de|au\s+moins|à\s+partir\s+de|au-delà\s+de|excédant|>=|≥|>)\s*"
            rf"(?P<val>{NUM_STR})\s*(?P<unit>€|euros?|%|salariés?|habitants?|ans?|mois|jours?|m2|m²|kW|kVA|tonnes?)?\.?$",
            re.IGNORECASE,
        ),
    ),
]


def parse_int(s: str) -> int:
    return int(re.sub(r"[\s\u00a0\u202f]", "", s))


def norm_op(op_str: str) -> str:
    s = " ".join(op_str.lower().split())
    if s in ("<=", "≤") or "ou égal" in s or "égal ou inf" in s or "au plus" in s or "jusqu'à" in s or "excédant pas" in s:
        if "supérieur" in s or "au moins" in s or "partir" in s:
            return ">="
        return "<="
    if s in (">=", "≥") or "égal ou sup" in s or "au moins" in s or "partir" in s:
        return ">="
    if s == "<" or "inférieur" in s or "moins de" in s:
        return "<"
    if s == ">" or "supérieur" in s or "plus de" in s or "au-delà" in s or "excédant" in s:
        return ">"
    raise ValueError(f"Unrecognized op: {op_str}")


@dataclass
class CellInterval:
    row_idx: int
    raw_text: str
    other_cells: list[str]
    bounds: list[tuple[str, int]]  # list of (op, val)
    is_range_ambiguous: bool = False  # True for "de X à Y" where inclusivity can be debated


def parse_cell_interval(cell_text: str, row_idx: int, other_cells: list[str]) -> CellInterval | None:
    clean = " ".join(cell_text.split()).strip()
    if not clean or len(clean) > 100:
        return None
    # Strip trailing parenthetical footnotes like "(1)"
    clean = re.sub(r"\s*\(\d+\)\s*$", "", clean).strip()

    for kind, pat in CELL_PATTERNS:
        m = pat.match(clean)
        if not m:
            continue
        if kind == "range":
            lo = parse_int(m.group("lo"))
            hi = parse_int(m.group("hi"))
            # Skip years like "2018-2020" or "2021 à 2025" when they look like calendar year spans
            if 1900 <= lo <= 2100 and 1900 <= hi <= 2100 and not m.group("unit"):
                return None
            return CellInterval(row_idx, clean, other_cells, [(">=", lo), ("<=", hi)], is_range_ambiguous=True)
        elif kind == "double_bound":
            op1 = norm_op(m.group("op1"))
            op2 = norm_op(m.group("op2"))
            lo = parse_int(m.group("lo"))
            hi = parse_int(m.group("hi"))
            return CellInterval(row_idx, clean, other_cells, [(op1, lo), (op2, hi)], is_range_ambiguous=False)
        elif kind == "upper":
            op = norm_op(m.group("op"))
            val = parse_int(m.group("val"))
            return CellInterval(row_idx, clean, other_cells, [(op, val)], is_range_ambiguous=False)
        elif kind == "lower":
            op = norm_op(m.group("op"))
            val = parse_int(m.group("val"))
            return CellInterval(row_idx, clean, other_cells, [(op, val)], is_range_ambiguous=False)
    return None


@dataclass
class TableFinding:
    kind: str  # "table_unsat_row", "table_gap", "table_overlap"
    article_id: str
    code_name: str
    article_num: str
    table_idx: int
    col_idx: int
    header: str
    span: str
    rows: list[str]
    details: dict = field(default_factory=dict)


def to_z3(x: z3.ArithRef, bounds: list[tuple[str, int]]) -> z3.BoolRef:
    conjs = []
    for op, val in bounds:
        if op == "<":
            conjs.append(x < val)
        elif op == "<=":
            conjs.append(x <= val)
        elif op == ">":
            conjs.append(x > val)
        elif op == ">=":
            conjs.append(x >= val)
    return z3.And(*conjs) if len(conjs) > 1 else conjs[0]


def check_article_tables(art_id: str, code_name: str, num: str, html_raw: str) -> list[TableFinding]:
    findings: list[TableFinding] = []
    try:
        doc = lxml_html.fromstring(html_raw)
    except Exception:
        return findings

    tables = doc.xpath(".//table")
    for t_idx, tbl in enumerate(tables):
        rows = tbl.xpath(".//tr")
        if len(rows) < 3:
            continue
        grid: list[list[str]] = []
        for tr in rows:
            cells = tr.xpath("./th|./td")
            row_texts = [" ".join(c.itertext()).strip() for c in cells]
            if row_texts:
                grid.append(row_texts)
        if len(grid) < 3:
            continue

        # Check each column index that has consistent width
        max_cols = max(len(r) for r in grid)
        for col_idx in range(min(max_cols, 4)):
            header = grid[0][col_idx] if col_idx < len(grid[0]) else ""
            intervals: list[CellInterval] = []
            for r_idx, r in enumerate(grid[1:], start=1):
                if col_idx >= len(r):
                    continue
                other = [r[j] for j in range(len(r)) if j != col_idx]
                iv = parse_cell_interval(r[col_idx], r_idx, other)
                if iv is not None:
                    intervals.append(iv)

            if len(intervals) < 2:
                continue

            x = z3.Int("x")
            # 1) Check single-row unsat (e.g., "de 50 000 à 20 000" or "> 100 et < 50")
            for iv in intervals:
                if len(iv.bounds) >= 2:
                    s = z3.Solver()
                    s.add(to_z3(x, iv.bounds))
                    if s.check() == z3.unsat:
                        findings.append(
                            TableFinding(
                                kind="table_unsat_row",
                                article_id=art_id,
                                code_name=code_name,
                                article_num=num,
                                table_idx=t_idx,
                                col_idx=col_idx,
                                header=header,
                                span=f"Unsatisfiable table row: '{iv.raw_text}'",
                                rows=[f"[{i.row_idx}] {i.raw_text} => {' | '.join(i.other_cells[:2])}" for i in intervals],
                                details={"bounds": iv.bounds, "raw": iv.raw_text},
                            )
                        )

            # 2) Check consecutive-row boundary gaps & overlaps (ONLY when using explicit comparators,
            #    or when adjacent rows clearly leave an integer gap > 1 or exact boundary gap!)
            for i in range(len(intervals) - 1):
                a, b = intervals[i], intervals[i + 1]
                # Only check adjacent rows in the table (row_idx diff <= 2)
                if b.row_idx - a.row_idx > 2:
                    continue
                # Extract upper bound of `a` and lower bound of `b` (assuming ascending order)
                a_hi = [(op, v) for op, v in a.bounds if op in ("<", "<=")]
                b_lo = [(op, v) for op, v in b.bounds if op in (">", ">=")]
                if not a_hi or not b_lo:
                    continue
                op_a, va = a_hi[0]
                op_b, vb = b_lo[0]

                # Check exact boundary gap at va == vb with `<` and `>`
                if va == vb and op_a == "<" and op_b == ">":
                    # Confirm no other row in this column covers va
                    s = z3.Solver()
                    s.add(x == va)
                    for iv in intervals:
                        s.add(z3.Not(to_z3(x, iv.bounds)))
                    if s.check() == z3.sat:
                        findings.append(
                            TableFinding(
                                kind="table_gap",
                                article_id=art_id,
                                code_name=code_name,
                                article_num=num,
                                table_idx=t_idx,
                                col_idx=col_idx,
                                header=header,
                                span=f"x = {va} uncovered between '{a.raw_text}' and '{b.raw_text}'",
                                rows=[f"[{iv.row_idx}] {iv.raw_text} => {' | '.join(iv.other_cells[:2])}" for iv in intervals],
                                details={"gap_value": va, "row_a": a.bounds, "row_b": b.bounds},
                            )
                        )
                # Check integer gap between va and vb (e.g. `<= 10000` and `>= 10002`, leaving 10001 uncovered!)
                elif vb > va + 1 and (not a.is_range_ambiguous or not b.is_range_ambiguous or vb - va <= 100000):
                    # Verify with Z3 that there is a value strictly between va and vb uncovered by ALL rows
                    s = z3.Solver()
                    s.add(x > va, x < vb)
                    for iv in intervals:
                        s.add(z3.Not(to_z3(x, iv.bounds)))
                    if s.check() == z3.sat:
                        gap_v = s.model()[x].as_long()
                        # Ignore tiny unit jumps where table might be non-contiguous categories unless bounds are close
                        if va > 0 and vb / va < 2.5:
                            findings.append(
                                TableFinding(
                                    kind="table_gap",
                                    article_id=art_id,
                                    code_name=code_name,
                                    article_num=num,
                                    table_idx=t_idx,
                                    col_idx=col_idx,
                                    header=header,
                                    span=f"x = {gap_v} uncovered between '{a.raw_text}' and '{b.raw_text}'",
                                    rows=[f"[{iv.row_idx}] {iv.raw_text} => {' | '.join(iv.other_cells[:2])}" for iv in intervals],
                                    details={"gap_value": gap_v, "row_a": a.bounds, "row_b": b.bounds},
                                )
                            )
                # Check exact boundary overlap at va == vb with explicit `<=` and `>=` (skip ambiguous "de X à Y" where both say "à")
                elif va == vb and op_a == "<=" and op_b == ">=" and not (a.is_range_ambiguous and b.is_range_ambiguous):
                    # Only flag if the outcome cells differ!
                    if a.other_cells != b.other_cells:
                        findings.append(
                            TableFinding(
                                kind="table_overlap",
                                article_id=art_id,
                                code_name=code_name,
                                article_num=num,
                                table_idx=t_idx,
                                col_idx=col_idx,
                                header=header,
                                span=f"x = {va} matches both '{a.raw_text}' ({' | '.join(a.other_cells[:1])}) and '{b.raw_text}' ({' | '.join(b.other_cells[:1])})",
                                rows=[f"[{iv.row_idx}] {iv.raw_text} => {' | '.join(iv.other_cells[:2])}" for iv in intervals],
                                details={"overlap_value": va, "row_a": a.bounds, "row_b": b.bounds},
                            )
                        )

    return findings


def main() -> None:
    t0 = time.time()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute("SELECT id, code_name, num, html_raw FROM articles WHERE has_table = 1")
    n_tables_articles = 0
    all_findings: list[TableFinding] = []
    for art_id, code_name, num, html_raw in cur:
        n_tables_articles += 1
        all_findings.extend(check_article_tables(art_id, code_name, num, html_raw))
    elapsed = time.time() - t0
    print(f"Audited {n_tables_articles:,} articles with HTML tables in {elapsed:.1f}s -> {len(all_findings)} findings.")
    with open("results/table_findings.json", "w", encoding="utf-8") as fp:
        json.dump([asdict(f) for f in all_findings], fp, ensure_ascii=False, indent=2)
    for i, f in enumerate(all_findings[:25], 1):
        print(f"[{i}] {f.kind} | {f.code_name} Art. {f.article_num} ({f.article_id}) | hdr='{f.header}'")
        print(f"    SPAN: {f.span}")
        for r in f.rows[:4]:
            print(f"      {r[:110]}")
        print()


if __name__ == "__main__":
    main()
