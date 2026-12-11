"""Track D: Delegation compliance audit (L. statutory cap/floor vs. implementing R./D. decree value).

Uses the LEGI CITATION graph (`data/legi_graph.sqlite`) to pair active regulatory articles (R., D.)
with the active legislative articles (L.) in the same code that they cite, where:
  - The L. article delegates to a decree ("décret") AND sets a statutory cap ("ne peut excéder X",
    "dans la limite de X", "au plus X") or floor ("au moins X", "ne peut être inférieur à X"), AND
  - The R./D. article sets an explicit value ("est fixé à Y", "est portée à Y", "délai de Y") on
    the same unit that violates the statutory cap (`Y > X`) or floor (`Y < X`).
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
import z3

GRAPH_PATH = "data/legi_graph.sqlite"
OUT = Path("results/delegation_findings.json")

FR_WORDS = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5,
    "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
    "onze": 11, "douze": 12, "quinze": 15, "vingt": 20, "vingt-quatre": 24,
    "trente": 30, "quarante": 40, "quarante-cinq": 45, "cinquante": 50,
    "soixante": 60, "quatre-vingt-dix": 90, "cent": 100, "mille": 1000,
}
WORD_PAT = "|".join(sorted((re.escape(k) for k in FR_WORDS), key=len, reverse=True))
NUM_PAT = rf"(?:\d{{1,3}}(?:[\s\u00a0\u202f]\d{{3}})+|\d+|(?:{WORD_PAT}))"
UNIT_PAT = r"(jours?|mois|ans?|heures?|euros?|€|%|pour\s+cent|salariés?|habitants?)"

L_CAP_RE = re.compile(
    rf"(?P<dir>ne\s+peut\s+(?:excéder|dépasser)|dans\s+la\s+limite\s+de|au\s+plus|au\s+maximum|délai\s+maximal\s+de|délai\s+maximum\s+de)\s+"
    rf"(?P<num>{NUM_PAT})\s+(?P<unit>{UNIT_PAT})\b",
    re.I,
)

L_FLOOR_RE = re.compile(
    rf"(?P<dir>ne\s+peut\s+être\s+inférieur(?:e|s|es)?\s+à|au\s+moins|au\s+minimum|délai\s+minimal\s+de)\s+"
    rf"(?P<num>{NUM_PAT})\s+(?P<unit>{UNIT_PAT})\b",
    re.I,
)

RD_VAL_RE = re.compile(
    rf"(?P<verb>est\s+fixé(?:e)?\s+à|sont\s+fixés?\s+à|est\s+porté(?:e)?\s+à|dans\s+un\s+délai\s+de|est\s+de|d'une\s+durée\s+de)\s+"
    rf"(?P<num>{NUM_PAT})\s+(?P<unit>{UNIT_PAT})\b",
    re.I,
)


def parse_num(s: str) -> int:
    low = " ".join(s.lower().split())
    if low in FR_WORDS:
        return FR_WORDS[low]
    return int(re.sub(r"[\s\u00a0\u202f]", "", low))


def norm_unit(u: str) -> str:
    u = " ".join(u.lower().split())
    if u.startswith("jour"): return "jours"
    if u == "mois": return "mois"
    if u.startswith("an"): return "ans"
    if u.startswith("heure"): return "heures"
    if u in ("€", "euro", "euros"): return "euros"
    if u in ("%", "pour cent"): return "pourcent"
    if u.startswith("salari"): return "salaries"
    if u.startswith("habitant"): return "habitants"
    return u


def sent_at(text: str, pos: int) -> str:
    lo = max(text.rfind(".", 0, pos), text.rfind("\n", 0, pos))
    hi_candidates = [x for x in (text.find(".", pos), text.find("\n", pos)) if x != -1]
    hi = min(hi_candidates) + 1 if hi_candidates else len(text)
    return " ".join(text[lo + 1 : hi].split())[:260]


def main() -> None:
    t0 = time.time()
    conn = sqlite3.connect(GRAPH_PATH)

    # Pull all same-code CITATION pairs where an active R./D. cites ANY version of a LIVE L. article (resolve via d.current_id!)
    rows = conn.execute(
        """SELECT DISTINCT s.id, s.text_title, s.num, s.date_debut, s.text,
                  dc.id, dc.num, dc.date_debut, dc.text
           FROM links l
           JOIN nodes s ON s.id = l.src_id
           JOIN nodes d ON d.id = l.dst_id
           JOIN nodes dc ON dc.id = d.current_id
           WHERE l.typelien = 'CITATION' AND l.sens = 'source'
             AND s.kind = 'code' AND s.in_force = 1
             AND dc.kind = 'code' AND dc.in_force = 1
             AND s.text_cid = dc.text_cid
             AND (s.num LIKE 'R%' OR s.num LIKE 'D%')
             AND dc.num LIKE 'L%'
             AND dc.text LIKE '%décret%'"""
    ).fetchall()

    print(f"Loaded {len(rows):,} active (R./D. -> delegating L.) same-code pairs in {time.time()-t0:.1f}s")

    findings = []
    seen = set()
    funnel = {
        "total_pairs": len(rows),
        "rd_has_value": 0,
        "l_has_bound": 0,
        "both_readable": 0,
        "same_unit": 0,
        "reached_comparison": 0,
    }

    for rd_id, code, rd_num, rd_date, rd_text, l_id, l_num, l_date, l_text in rows:
        if not rd_text or not l_text:
            continue
        rd_vals = [(parse_num(m.group("num")), norm_unit(m.group("unit")), m.start(), m.group(0)) for m in RD_VAL_RE.finditer(rd_text)]
        l_caps = [(parse_num(m.group("num")), norm_unit(m.group("unit")), m.start(), m.group(0)) for m in L_CAP_RE.finditer(l_text)]
        l_floors = [(parse_num(m.group("num")), norm_unit(m.group("unit")), m.start(), m.group(0)) for m in L_FLOOR_RE.finditer(l_text)]
        if rd_vals:
            funnel["rd_has_value"] += 1
        if l_caps or l_floors:
            funnel["l_has_bound"] += 1
        if not rd_vals or not (l_caps or l_floors):
            continue
        funnel["both_readable"] += 1

        rd_units = {u for _, u, _, _ in rd_vals}
        l_units = {u for _, u, _, _ in l_caps} | {u for _, u, _, _ in l_floors}
        if not (rd_units & l_units):
            continue
        funnel["same_unit"] += 1

        # Check upper-cap violations: L. cap X, R./D. value Y > X on same unit, AND R./D. sentence mentions `l_num`!
        l_digits = re.sub(r"[^0-9\-]", "", l_num)
        pair_compared = False
        for lx, lu, lpos, lspan in l_caps:
            lsent = sent_at(l_text, lpos)
            # Require the L. sentence itself (or nearby) to mention décret or durée/délai/taux/montant
            if "décret" not in lsent.lower() and "décret" not in l_text[max(0, lpos-250):lpos+250].lower():
                continue
            for ry, ru, rpos, rspan in rd_vals:
                if ru != lu:
                    continue
                rsent = sent_at(rd_text, rpos)
                if l_digits and l_digits not in rsent:
                    continue
                pair_compared = True
                if ry <= lx:
                    continue
                key = ("cap", l_id, rd_id, lu, lx, ry)
                if key in seen:
                    continue
                seen.add(key)
                # Z3 check
                x = z3.Int("x")
                s = z3.Solver()
                s.add(x == ry, x > lx)
                if s.check() == z3.sat:
                    findings.append({
                        "kind": "delegation_cap_exceeded",
                        "code": code,
                        "l_num": l_num, "l_id": l_id, "l_date": l_date, "l_bound": lx, "l_span": lspan, "l_sent": lsent,
                        "rd_num": rd_num, "rd_id": rd_id, "rd_date": rd_date, "rd_val": ry, "rd_span": rspan, "rd_sent": rsent,
                        "unit": lu,
                    })

        # Check lower-floor violations: L. floor X, R./D. value Y < X on same unit, R./D. sentence mentions `l_num`!
        for lx, lu, lpos, lspan in l_floors:
            lsent = sent_at(l_text, lpos)
            if "décret" not in lsent.lower() and "décret" not in l_text[max(0, lpos-250):lpos+250].lower():
                continue
            for ry, ru, rpos, rspan in rd_vals:
                if ru != lu or ry == 0:
                    continue
                rsent = sent_at(rd_text, rpos)
                if l_digits and l_digits not in rsent:
                    continue
                pair_compared = True
                if ry >= lx:
                    continue
                key = ("floor", l_id, rd_id, lu, lx, ry)
                if key in seen:
                    continue
                seen.add(key)
                findings.append({
                    "kind": "delegation_floor_breached",
                    "code": code,
                    "l_num": l_num, "l_id": l_id, "l_date": l_date, "l_bound": lx, "l_span": lspan, "l_sent": lsent,
                    "rd_num": rd_num, "rd_id": rd_id, "rd_date": rd_date, "rd_val": ry, "rd_span": rspan, "rd_sent": rsent,
                    "unit": lu,
                })
        if pair_compared:
            funnel["reached_comparison"] += 1

    print(
        f"Funnel: {funnel['total_pairs']:,} pairs -> "
        f"{funnel['rd_has_value']:,} R./D. readable -> "
        f"{funnel['l_has_bound']:,} L. readable -> "
        f"{funnel['both_readable']:,} both -> "
        f"{funnel['same_unit']:,} same unit -> "
        f"{funnel['reached_comparison']:,} reached comparison"
    )
    print(
        f"Status: NOT YET TESTED ({funnel['reached_comparison']} pairs compared; "
        f"compound French number words like 'vingt et un' are not parsed) -> {len(findings)} candidates ({time.time()-t0:.1f}s)."
    )
    OUT.write_text(json.dumps({"status": "not_yet_tested", "funnel": funnel, "findings": findings}, ensure_ascii=False, indent=1))
    for i, f in enumerate(findings[:20], 1):
        print(f"\n[{i:02d}] {f['kind']} | {f['code']} | {f['l_num']} ({f['l_date']}) vs {f['rd_num']} ({f['rd_date']})")
        print(f"     L  ({f['l_span']}): {f['l_sent'][:200]}")
        print(f"     RD ({f['rd_span']}): {f['rd_sent'][:200]}")


if __name__ == "__main__":
    main()
