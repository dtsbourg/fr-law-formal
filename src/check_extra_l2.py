"""Additional L2 solver checks: numeric slash impossible dates, same-sentence numeric unsat, and conflicting <= / >= overlaps."""

from __future__ import annotations

import json
import re
import sqlite3
import time
import z3

DB_PATH = "data/legi_codes.sqlite"


def is_leap(y: int) -> bool:
    return (y % 4 == 0 and y % 100 != 0) or (y % 400 == 0)


def max_day(y: int, m: int) -> int:
    if m in (1, 3, 5, 7, 8, 10, 12):
        return 31
    if m in (4, 6, 9, 11):
        return 30
    if m == 2:
        return 29 if is_leap(y) else 28
    return 0


# Numeric dates like "31/04/2020", "29/02/2023", "31-06-2021"
SLASH_DATE_RE = re.compile(r"\b(?P<d>3[01]|[12]\d|0[1-9])/(?P<m>1[0-2]|0[1-9])/(?P<y>(?:19|20)\d{2})\b")

# Same-clause "au moins X ... au plus Y" / "supérieur à X ... inférieur à Y" on the same unit where X > Y
NUM_STR = r"\d{1,3}(?:[\s\u00a0\u202f]\d{3})+|\d+"
UNIT_STR = r"(?:salariés?|euros?|€|habitants?|ans?|mois|jours?|%|pour\s+cent|tonnes?|mètres?\s+carrés?|m²|heures?)"

INTERVAL_RE = re.compile(
    rf"(?P<op1>supérieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+supérieur(?:e|s|es)?\s+à|au\s+moins\s+égal(?:e|s|es)?\s+à|au\s+moins|supérieur(?:e|s|es)?\s+à|plus\s+de)\s+"
    rf"(?P<v1>{NUM_STR})\s+(?P<u1>{UNIT_STR})\s+"
    rf"(?:et|sans\s+pouvoir\s+excéder|,)\s*"
    rf"(?P<op2>inférieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+inférieur(?:e|s|es)?\s+à|au\s+plus\s+égal(?:e|s|es)?\s+à|au\s+plus|inférieur(?:e|s|es)?\s+à|moins\s+de|n'excédant\s+pas)\s+"
    rf"(?P<v2>{NUM_STR})\s+(?P<u2>{UNIT_STR})\b",
    re.IGNORECASE,
)


def parse_int(s: str) -> int:
    return int(re.sub(r"[\s\u00a0\u202f]", "", s))


def norm_u(u: str) -> str:
    u = " ".join(u.lower().split())
    if u.startswith("salari"): return "salaries"
    if u in ("€", "euro", "euros"): return "euros"
    if u.startswith("habitant"): return "habitants"
    if u.startswith("an"): return "ans"
    if u == "mois": return "mois"
    if u.startswith("jour"): return "jours"
    if u in ("%", "pour cent"): return "pourcent"
    if u.startswith("tonne"): return "tonnes"
    if u.startswith("mètre") or u == "m²": return "m2"
    if u.startswith("heure"): return "heures"
    return u


def main() -> None:
    t0 = time.time()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute("SELECT id, code_name, num, text_clean FROM articles")
    findings = []

    for art_id, code_name, num, text in cur:
        # 1) Slash impossible dates
        for m in SLASH_DATE_RE.finditer(text):
            d, mo, y = int(m.group("d")), int(m.group("m")), int(m.group("y"))
            if d > max_day(y, mo):
                lo, hi = max(0, m.start() - 100), min(len(text), m.end() + 100)
                findings.append({
                    "kind": "impossible_slash_date",
                    "article_id": art_id,
                    "code_name": code_name,
                    "article_num": num,
                    "span": m.group(0),
                    "context": " ".join(text[lo:hi].split()),
                    "details": {"y": y, "m": mo, "d": d},
                })

        # 2) Same-clause numeric unsat
        for m in INTERVAL_RE.finditer(text):
            u1, u2 = norm_u(m.group("u1")), norm_u(m.group("u2"))
            if u1 != u2:
                continue
            v1, v2 = parse_int(m.group("v1")), parse_int(m.group("v2"))
            op1_s = m.group("op1").lower()
            op2_s = m.group("op2").lower()
            strict1 = ("égal" not in op1_s and "moins" not in op1_s)
            strict2 = ("égal" not in op2_s and "plus" not in op2_s and "excédant pas" not in op2_s)

            x = z3.Int("x")
            s = z3.Solver()
            s.add(x > v1 if strict1 else x >= v1)
            s.add(x < v2 if strict2 else x <= v2)
            if s.check() == z3.unsat:
                lo, hi = max(0, m.start() - 100), min(len(text), m.end() + 100)
                findings.append({
                    "kind": "same_clause_unsat",
                    "article_id": art_id,
                    "code_name": code_name,
                    "article_num": num,
                    "span": " ".join(m.group(0).split()),
                    "context": " ".join(text[lo:hi].split()),
                    "details": {"v1": v1, "v2": v2, "unit": u1, "strict1": strict1, "strict2": strict2},
                })

    print(f"Extra L2 checks completed in {time.time() - t0:.1f}s -> {len(findings)} findings.")
    for f in findings:
        print(f"  [{f['kind']}] {f['code_name']} Art. {f['article_num']} ({f['article_id']}): {f['span']}")
        print(f"     CTX: {f['context'][:220]}")
    with open("results/extra_l2_findings.json", "w", encoding="utf-8") as fp:
        json.dump(findings, fp, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
