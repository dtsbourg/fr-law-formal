"""Stage 1 & 3 (v0.2): High-precision French legal L2 lexer + Z3 solver checks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional
import z3

MONTHS = {
    "janvier": 1,
    "février": 2,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "août": 8,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "décembre": 12,
    "decembre": 12,
}

MONTH_PAT = "|".join(MONTHS.keys())

# Full date with year: "1er janvier 2024", "29 février 2023"
DATE_RE = re.compile(
    rf"\b(?P<day>3[01]|[12]\d|0?[1-9])(?:\s*er|er|°)?\s+(?P<month>{MONTH_PAT})\s+(?P<year>(?:1[89]|20)\d{{2}})\b",
    re.IGNORECASE,
)

# Day + month (with optional year) to catch yearless impossible dates like "31 avril" or "30 février"
DAY_MONTH_RE = re.compile(
    rf"\b(?P<day>3[01]|[12]\d|0?[1-9])(?:\s*er|er|°)?\s+(?P<month>{MONTH_PAT})(?:\s+(?P<year>(?:1[89]|20)\d{{2}}))?\b",
    re.IGNORECASE,
)

# High-precision same-event date ranges: "entre le D1 et le D2", "du D1 au D2"
RANGE_PATTERNS = [
    (
        "between",
        re.compile(
            rf"\bentre\s+le\s+"
            rf"(?P<d1>(?:3[01]|[12]\d|0?[1-9])(?:\s*er)?\s+(?:{MONTH_PAT})\s+(?:1[89]|20)\d{{2}})"
            rf"\s+et\s+le\s+"
            rf"(?P<d2>(?:3[01]|[12]\d|0?[1-9])(?:\s*er)?\s+(?:{MONTH_PAT})\s+(?:1[89]|20)\d{{2}})",
            re.IGNORECASE,
        ),
    ),
    (
        "from_to",
        re.compile(
            rf"\bdu\s+"
            rf"(?P<d1>(?:3[01]|[12]\d|0?[1-9])(?:\s*er)?\s+(?:{MONTH_PAT})\s+(?:1[89]|20)\d{{2}})"
            rf"\s+au\s+"
            rf"(?P<d2>(?:3[01]|[12]\d|0?[1-9])(?:\s*er)?\s+(?:{MONTH_PAT})\s+(?:1[89]|20)\d{{2}})",
            re.IGNORECASE,
        ),
    ),
]


def is_leap_year(y: int) -> bool:
    return (y % 4 == 0 and y % 100 != 0) or (y % 400 == 0)


def days_in_month(y: int, m: int) -> int:
    if m in (1, 3, 5, 7, 8, 10, 12):
        return 31
    if m in (4, 6, 9, 11):
        return 30
    if m == 2:
        return 29 if is_leap_year(y) else 28
    return 0


def parse_date_str(s: str) -> Optional[tuple[int, int, int]]:
    m = DATE_RE.search(s)
    if not m:
        return None
    return (int(m.group("year")), MONTHS[m.group("month").lower()], int(m.group("day")))


def date_int(y: int, m: int, d: int) -> int:
    return y * 10000 + m * 100 + d


@dataclass
class Finding:
    kind: str  # "impossible_date", "empty_date_window", "date_bracket_gap", "bracket_gap", "bracket_overlap"
    article_id: str
    code_name: str
    article_num: str
    span: str
    context: str
    details: dict = field(default_factory=dict)


def extract_context(text: str, start: int, end: int, radius: int = 120) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    return " ".join(text[lo:hi].split())


def check_impossible_dates(article_id: str, code_name: str, article_num: str, text: str) -> list[Finding]:
    findings = []
    for m in DAY_MONTH_RE.finditer(text):
        d = int(m.group("day"))
        mo = MONTHS[m.group("month").lower()]
        y_str = m.group("year")
        if y_str:
            y = int(y_str)
            max_d = days_in_month(y, mo)
            if d > max_d:
                findings.append(
                    Finding(
                        kind="impossible_date",
                        article_id=article_id,
                        code_name=code_name,
                        article_num=article_num,
                        span=m.group(0),
                        context=extract_context(text, m.start(), m.end()),
                        details={"year": y, "month": mo, "day": d, "max_day": max_d},
                    )
                )
        else:
            # Yearless date: impossible in EVERY year (e.g. 31 avril, 30 février, 31 juin, 31 septembre, 31 novembre)
            max_d_leap = days_in_month(2024, mo)  # 29 for Feb, 30 for Apr/Jun/Sep/Nov
            if d > max_d_leap:
                findings.append(
                    Finding(
                        kind="impossible_date",
                        article_id=article_id,
                        code_name=code_name,
                        article_num=article_num,
                        span=m.group(0),
                        context=extract_context(text, m.start(), m.end()),
                        details={"year": 2024, "month": mo, "day": d, "max_day": max_d_leap, "yearless": True},
                    )
                )
    return findings


def check_empty_date_windows(article_id: str, code_name: str, article_num: str, text: str) -> list[Finding]:
    findings = []
    for pat_name, pat in RANGE_PATTERNS:
        for m in pat.finditer(text):
            d1 = parse_date_str(m.group("d1"))
            d2 = parse_date_str(m.group("d2"))
            if not d1 or not d2:
                continue
            if d1[2] > days_in_month(d1[0], d1[1]) or d2[2] > days_in_month(d2[0], d2[1]):
                continue
            i1, i2 = date_int(*d1), date_int(*d2)
            s = z3.Solver()
            x = z3.Int("d")
            s.add(x >= i1, x <= i2)
            if s.check() == z3.unsat:
                findings.append(
                    Finding(
                        kind="empty_date_window",
                        article_id=article_id,
                        code_name=code_name,
                        article_num=article_num,
                        span=" ".join(m.group(0).split()),
                        context=extract_context(text, m.start(), m.end()),
                        details={"pattern": pat_name, "d1": d1, "d2": d2, "i1": i1, "i2": i2, "strict_upper": False},
                    )
                )
    return findings


# --- List splitting for numbered (1°, 2°), lettered (a), b)), or bulleted (- ) items ---

ITEM_SPLIT_RE = re.compile(r"(?:^|\n)\s*(\d+°|[a-z]\)|-)\s+")

# Date bound comparators for date partition gaps (e.g., "avant le 1er janvier 1976" vs "après le 1er janvier 1976")
DATE_COMP_PATTERNS = [
    ("<",  r"(?:avant\s+le|antérieurement\s+au)"),
    ("<=", r"(?:au\s+plus\s+tard\s+le|jusqu'au)"),
    (">",  r"(?:après\s+le|postérieurement\s+au)"),
    (">=", r"(?:à\s+compter\s+du|à\s+partir\s+du)"),
]

DATE_BOUND_RE = re.compile(
    r"(?P<comp>" + "|".join(p for _, p in DATE_COMP_PATTERNS) + r")\s+"
    rf"(?P<date>(?:3[01]|[12]\d|0?[1-9])(?:\s*er)?\s+(?:{MONTH_PAT})\s+(?:1[89]|20)\d{{2}})\b",
    re.IGNORECASE,
)


def norm_date_comp(c: str) -> str:
    for op, pat in DATE_COMP_PATTERNS:
        if re.fullmatch(pat, c, re.IGNORECASE):
            return op
    raise ValueError(c)


def check_date_partition_gaps(article_id: str, code_name: str, article_num: str, text: str) -> list[Finding]:
    """Find list items partitioning a date with strict `< D` and `> D` leaving exact date `D` uncovered."""
    parts = ITEM_SPLIT_RE.split(text)
    if len(parts) < 5:
        return []

    branches = []
    all_dates: set[int] = set()
    date_labels: dict[int, str] = {}

    for i in range(1, len(parts) - 1, 2):
        label = parts[i]
        chunk = parts[i + 1].strip().split("\n")[0][:280]
        bounds = []
        for m in DATE_BOUND_RE.finditer(chunk):
            op = norm_date_comp(m.group("comp"))
            d = parse_date_str(m.group("date"))
            if not d:
                continue
            di = date_int(*d)
            bounds.append((op, di, m.group(0)))
            all_dates.add(di)
            date_labels[di] = m.group("date")
        if bounds:
            branches.append((label, chunk, bounds))

    if len(branches) < 2:
        return []

    # Check if the SAME date D appears with strict `< D` in one item and strict `> D` in another,
    # and NO item covers `== D`!
    findings = []
    for d_val in sorted(all_dates):
        has_lt = any(op == "<" and val == d_val for _, _, bs in branches for op, val, _ in bs)
        has_gt = any(op == ">" and val == d_val for _, _, bs in branches for op, val, _ in bs)
        has_eq_cover = any(
            (op == "<=" and val >= d_val) or (op == ">=" and val <= d_val)
            for _, _, bs in branches
            for op, val, _ in bs
            if val == d_val
        )
        if has_lt and has_gt and not has_eq_cover:
            # Verify with Z3 on the branches mentioning this date
            rel_branches = [
                (l, c, [(o, v, sp) for o, v, sp in bs if v == d_val or o in ("<", ">")])
                for l, c, bs in branches
                if any(v == d_val for _, v, _ in bs)
            ]
            # Confirm none of the relevant branches covers d_val
            x = z3.Int("d")
            exprs = []
            for l, c, bs in rel_branches:
                # Only keep bounds on the same target date variable (skip if a single branch has >= 2 unrelated dates like "à partir du 2017 si avant 1976")
                strict_bs = [(o, v, sp) for o, v, sp in bs if o in ("<", ">")]
                if not strict_bs:
                    continue
                conj = [x < v if o == "<" else x > v for o, v, _ in strict_bs]
                exprs.append((l, c, strict_bs, z3.And(*conj) if len(conj) > 1 else conj[0]))

            if len(exprs) < 2:
                continue

            s = z3.Solver()
            s.add(x == d_val)
            s.add(z3.Not(z3.Or(*[e for _, _, _, e in exprs])))
            if s.check() == z3.sat:
                findings.append(
                    Finding(
                        kind="date_bracket_gap",
                        article_id=article_id,
                        code_name=code_name,
                        article_num=article_num,
                        span=f"date = {date_labels[d_val]} ({d_val}) uncovered between strict `<` and `>`",
                        context=" | ".join(f"{l} {c}" for l, c, _, _ in exprs),
                        details={
                            "gap_date": d_val,
                            "gap_date_str": date_labels[d_val],
                            "branches": [(l, bs) for l, _, bs, _ in exprs],
                        },
                    )
                )
    return findings


# --- Numeric threshold & bracket extraction (v0.2: fixed French comparator order!) ---

# Ordered longest-first so "égal ou supérieur à" & "supérieur ou égal à" match before "supérieur à"
COMP_PATTERNS = [
    ("<=", r"(?:inférieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+inférieur(?:e|s|es)?\s+à|au\s+plus\s+égal(?:e|s|es)?\s+à|n'excédant\s+pas|au\s+plus|au\s+maximum|dans\s+la\s+limite\s+de)"),
    (">=", r"(?:supérieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+supérieur(?:e|s|es)?\s+à|au\s+moins\s+égal(?:e|s|es)?\s+à|au\s+moins|au\s+minimum)"),
    ("<",  r"(?:strictement\s+inférieur(?:e|s|es)?\s+à|inférieur(?:e|s|es)?\s+à|moins\s+de|en\s+deçà\s+de)"),
    (">",  r"(?:strictement\s+supérieur(?:e|s|es)?\s+à|supérieur(?:e|s|es)?\s+à|plus\s+de|au-delà\s+de|excédant)"),
]

NUM_PAT = r"(?:\d{1,3}(?:[\s\u00a0\u202f]\d{3})+|\d+)"
UNIT_PAT = r"(salariés?|euros?|€|habitants?|ans?|mois|jours?|%|pour\s+cent|tonnes?|mètres?\s+carrés?|kilomètres?|logements?|heures?)"

SINGLE_BOUND_RE = re.compile(
    r"(?P<comp>" + "|".join(p for _, p in COMP_PATTERNS) + r")\s+"
    r"(?P<num>" + NUM_PAT + r")\s+"
    r"(?P<unit>" + UNIT_PAT + r")\b",
    re.IGNORECASE,
)


def norm_unit(u: str) -> str:
    u = " ".join(u.lower().split())
    if u.startswith("salari"):
        return "salaries"
    if u in ("€", "euro", "euros"):
        return "euros"
    if u.startswith("habitant"):
        return "habitants"
    if u.startswith("an"):
        return "ans"
    if u == "mois":
        return "mois"
    if u.startswith("jour"):
        return "jours"
    if u in ("%", "pour cent"):
        return "pourcent"
    if u.startswith("tonne"):
        return "tonnes"
    if u.startswith("mètre"):
        return "m2"
    if u.startswith("kilom"):
        return "km"
    if u.startswith("logement"):
        return "logements"
    if u.startswith("heure"):
        return "heures"
    return u


def norm_comp(c: str) -> str:
    for op, pat in COMP_PATTERNS:
        if re.fullmatch(pat, c, re.IGNORECASE):
            return op
    raise ValueError(f"Unknown comparator: {c}")


def parse_int_num(s: str) -> int:
    return int(re.sub(r"[\s\u00a0\u202f]", "", s))


def check_list_brackets(article_id: str, code_name: str, article_num: str, text: str) -> list[Finding]:
    """
    Detect list items (1°, 2° / a), b) / - ) partitioning a numeric threshold on the
    exact same unit, and use Z3 to prove exact boundary gaps (e.g. `< 10000` and `> 10000`
    leaving `x = 10000` uncovered) or boundary overlaps (`<= v` and `>= v`).
    """
    parts = ITEM_SPLIT_RE.split(text)
    if len(parts) < 5:
        return []

    items = []
    for i in range(1, len(parts) - 1, 2):
        label = parts[i]
        body = parts[i + 1].strip()
        first_chunk = body.split("\n")[0][:260]
        bounds = []
        for m in SINGLE_BOUND_RE.finditer(first_chunk):
            op = norm_comp(m.group("comp"))
            val = parse_int_num(m.group("num"))
            unit = norm_unit(m.group("unit"))
            bounds.append((op, val, unit, m.group(0)))
        items.append((label, first_chunk, bounds))

    if len(items) < 2:
        return []

    unit_counts: dict[str, int] = {}
    for _, _, bounds in items:
        for u in {u for _, _, u, _ in bounds}:
            unit_counts[u] = unit_counts.get(u, 0) + 1

    findings = []
    for unit, count in unit_counts.items():
        if count < 2:
            continue
        branches = []
        for label, chunk, bounds in items:
            ub = [(op, val, span) for op, val, u, span in bounds if u == unit]
            if ub:
                if unit == "euros" and re.search(r"\b(amende|puni|peine|astreinte)\b", chunk, re.IGNORECASE):
                    continue
                branches.append((label, chunk, ub))

        if len(branches) < 2:
            continue

        x = z3.Int("x")
        branch_exprs = []
        all_vals = []
        for label, chunk, ub in branches:
            conj = []
            for op, val, _ in ub:
                all_vals.append(val)
                if op == "<":
                    conj.append(x < val)
                elif op == "<=":
                    conj.append(x <= val)
                elif op == ">":
                    conj.append(x > val)
                elif op == ">=":
                    conj.append(x >= val)
            branch_exprs.append((label, chunk, ub, z3.And(*conj) if len(conj) > 1 else conj[0]))

        for v in sorted(set(all_vals)):
            def covered(val_to_test: int) -> list[str]:
                matched = []
                for label, _, _, expr in branch_exprs:
                    s = z3.Solver()
                    s.add(x == val_to_test, expr)
                    if s.check() == z3.sat:
                        matched.append(label)
                return matched

            at_v = covered(v)
            at_prev = covered(v - 1) if v > 0 else []
            at_next = covered(v + 1)

            # High-precision gap: NO branch covers v, at least one covers v-1, at least one covers v+1,
            # AND v actually appears as a strict `< v` in one branch and strict `> v` in another!
            has_strict_lt = any(op == "<" and val == v for _, _, ub, _ in branch_exprs for op, val, _ in ub)
            has_strict_gt = any(op == ">" and val == v for _, _, ub, _ in branch_exprs for op, val, _ in ub)

            if len(at_v) == 0 and len(at_prev) >= 1 and len(at_next) >= 1 and has_strict_lt and has_strict_gt:
                findings.append(
                    Finding(
                        kind="bracket_gap",
                        article_id=article_id,
                        code_name=code_name,
                        article_num=article_num,
                        span=f"x = {v} {unit} uncovered between {at_prev} and {at_next}",
                        context=" | ".join(f"{l} {c}" for l, c, _, _ in branch_exprs),
                        details={
                            "unit": unit,
                            "gap_value": v,
                            "branches": [(l, [(o, val, sp) for o, val, sp in ub]) for l, _, ub, _ in branch_exprs],
                        },
                    )
                )
            # High-precision boundary overlap: v appears as `<= v` in one branch and `>= v` in another
            has_le = any(op == "<=" and val == v for _, _, ub, _ in branch_exprs for op, val, _ in ub)
            has_ge = any(op == ">=" and val == v for _, _, ub, _ in branch_exprs for op, val, _ in ub)
            if len(at_v) >= 2 and has_le and has_ge:
                # Pick the two colliding branches
                le_b = [b for b in branch_exprs if any(o == "<=" and val == v for o, val, _ in b[2])]
                ge_b = [b for b in branch_exprs if any(o == ">=" and val == v for o, val, _ in b[2])]
                if le_b and ge_b and le_b[0][0] != ge_b[0][0]:
                    pair = [le_b[0], ge_b[0]]
                    findings.append(
                        Finding(
                            kind="bracket_overlap",
                            article_id=article_id,
                            code_name=code_name,
                            article_num=article_num,
                            span=f"x = {v} {unit} matches both {[b[0] for b in pair]}",
                            context=" | ".join(f"{l} {c}" for l, c, _, _ in pair),
                            details={
                                "unit": unit,
                                "overlap_value": v,
                                "matched_labels": [b[0] for b in pair],
                                "branches": [(l, [(o, val, sp) for o, val, sp in ub]) for l, _, ub, _ in pair],
                            },
                        )
                    )

    return findings
