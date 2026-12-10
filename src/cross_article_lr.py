"""Cross-Article L2 Contradiction Miner: L. (Statute) vs R./D. (Implementing Decree).

Detects two high-signal classes of hierarchy-of-norms conflicts across all 160,019 active French Code articles:
1. Boundary Flip: `L.` and its implementing `R./D.` share the EXACT same threshold value & unit,
   same syntactic head (verified by CamemBERT `fr_dep_news_trf`), but disagree on strict vs inclusive
   (e.g., `L.` says `>= 50 salariés` while `R.` says `> 50 salariés`).
2. Stale Decree Threshold Drift: `L.` was amended MORE RECENTLY than `R./D.` (`L.date_debut > R.date_debut`),
   both constrain the same unit + comparator direction + matching CamemBERT syntactic head,
   but with DIFFERENT threshold values (e.g., Parliament raised a threshold in `L.`, ministry forgot to update `R.`).
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import dataclass
import spacy
import z3

DB_PATH = "data/legi_codes.sqlite"

FR_WORDS = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5,
    "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
    "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15,
    "seize": 16, "dix-sept": 17, "dix-huit": 18, "dix-neuf": 19,
    "vingt": 20, "vingt-cinq": 25, "trente": 30, "quarante": 40,
    "quarante-neuf": 49, "cinquante": 50, "soixante": 60, "soixante-cinq": 65,
    "soixante-dix": 70, "quatre-vingts": 80, "quatre-vingt": 80, "cent": 100,
    "deux cents": 200, "deux cent cinquante": 250, "trois cents": 300,
    "cinq cents": 500, "mille": 1000, "deux mille": 2000, "trois mille": 3000,
    "cinq mille": 5000, "dix mille": 10000,
}
WORD_NUM_PAT = "|".join(sorted((re.escape(k) for k in FR_WORDS), key=len, reverse=True))
DIGIT_NUM_PAT = r"\d{1,3}(?:[\s\u00a0\u202f]\d{3})+|\d+"
ANY_NUM_PAT = rf"(?:{DIGIT_NUM_PAT}|(?:{WORD_NUM_PAT}))"

COMP_PATTERNS = [
    ("<=", r"(?:inférieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+inférieur(?:e|s|es)?\s+à|au\s+plus\s+égal(?:e|s|es)?\s+à|n'excédant\s+pas|au\s+plus|au\s+maximum|dans\s+la\s+limite\s+de)"),
    (">=", r"(?:supérieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+supérieur(?:e|s|es)?\s+à|au\s+moins\s+égal(?:e|s|es)?\s+à|au\s+moins|au\s+minimum|à\s+partir\s+de)"),
    ("<",  r"(?:strictement\s+inférieur(?:e|s|es)?\s+à|inférieur(?:e|s|es)?\s+à|moins\s+de|en\s+deçà\s+de)"),
    (">",  r"(?:strictement\s+supérieur(?:e|s|es)?\s+à|supérieur(?:e|s|es)?\s+à|plus\s+de|au-delà\s+de|excédant)"),
]

UNIT_PAT = r"(salariés?|euros?|€|habitants?|ans?|mois|jours?|%|pour\s+cent|tonnes?|mètres?\s+carrés?|m²|heures?)"

BOUND_RE = re.compile(
    r"(?P<comp>" + "|".join(p for _, p in COMP_PATTERNS) + r")\s+"
    r"(?P<num>" + ANY_NUM_PAT + r")\s+"
    r"(?P<unit>" + UNIT_PAT + r")\b",
    re.IGNORECASE,
)

# Explicit citation from R./D. to L. in the same code: "article L. 1234-5" or "articles L. 123-4"
L_CITE_RE = re.compile(r"\barticles?\s+L\.?\s*(\d[\d\-A-Za-z]*)\b")


def parse_num(s: str) -> int:
    low = " ".join(s.lower().split())
    if low in FR_WORDS:
        return FR_WORDS[low]
    return int(re.sub(r"[\s\u00a0\u202f]", "", low))


def norm_comp(c: str) -> str:
    for op, pat in COMP_PATTERNS:
        if re.fullmatch(pat, c, re.IGNORECASE):
            return op
    raise ValueError(c)


def norm_unit(u: str) -> str:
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


@dataclass
class Bound:
    op: str
    val: int
    unit: str
    start: int
    end: int
    span: str


def extract_bounds(text: str) -> list[Bound]:
    out = []
    for m in BOUND_RE.finditer(text):
        out.append(
            Bound(
                op=norm_comp(m.group("comp")),
                val=parse_num(m.group("num")),
                unit=norm_unit(m.group("unit")),
                start=m.start(),
                end=m.end(),
                span=m.group(0),
            )
        )
    return out


def strip_prefix(num: str) -> tuple[str, str]:
    """Return ('L'|'R'|'D'|'A'|'', base_number) e.g. 'L1234-5' -> ('L', '1234-5')."""
    m = re.match(r"^(L|R|D|A|LO)\.?\s*(.+)$", num.strip())
    if not m:
        return ("", num.strip())
    return (m.group(1), m.group(2).strip())


def get_head(doc: spacy.tokens.Doc, start: int, end: int) -> tuple[str, str, str]:
    span = doc.char_span(start, end, alignment_mode="expand")
    if span is None:
        return ("", "", "")
    curr = span.root
    noun, verb = "", ""
    skip_nouns = {"euro", "salarié", "habitant", "an", "mois", "jour", "heure", "mètre", "tonne", "pourcent", "%"}
    for _ in range(6):
        if curr.pos_ in ("NOUN", "PROPN") and not noun and curr.lemma_.lower() not in skip_nouns:
            noun = curr.lemma_.lower()
        if curr.pos_ in ("VERB", "AUX") and not verb:
            verb = curr.lemma_.lower()
        if curr.head == curr:
            break
        curr = curr.head
    sent_text = ""
    for sent in doc.sents:
        if sent.start_char <= start < sent.end_char:
            sent_text = " ".join(sent.text.split())
            break
    return (noun, verb, sent_text)


def main() -> None:
    t0 = time.time()
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, code_name, num, date_debut, text_clean FROM articles").fetchall()

    # Index L articles by (code_name, base_num)
    l_index: dict[tuple[str, str], tuple] = {}
    rd_articles: list[tuple] = []

    for row in rows:
        art_id, code_name, num, date_debut, text = row
        pref, base = strip_prefix(num)
        if pref in ("L", "LO"):
            l_index[(code_name, base)] = row
        elif pref in ("R", "D"):
            rd_articles.append((row, pref, base))

    print(f"Indexed {len(l_index):,} active L. articles and {len(rd_articles):,} active R./D. articles in {time.time()-t0:.1f}s")

    # Build (L, R/D) pairs: either exact same base number in same code OR explicit citation to L. in same code
    pairs: list[tuple[tuple, tuple, str]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for rd_row, pref, base in rd_articles:
        rd_id, code_name, rd_num, rd_date, rd_text = rd_row
        # 1) Same-number sibling (R. X -> L. X)
        if (code_name, base) in l_index:
            l_row = l_index[(code_name, base)]
            key = (l_row[0], rd_id)
            if key not in seen_pairs:
                seen_pairs.add(key)
                pairs.append((l_row, rd_row, "same_number"))

        # 2) Explicit citation in R./D. to L. in same code
        for m in L_CITE_RE.finditer(rd_text):
            cited_base = m.group(1)
            if (code_name, cited_base) in l_index:
                l_row = l_index[(code_name, cited_base)]
                key = (l_row[0], rd_id)
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    pairs.append((l_row, rd_row, "explicit_cite"))

    print(f"Built {len(pairs):,} (L., R./D.) implementation pairs in {time.time()-t0:.1f}s")

    # Stage 1: Fast deterministic bound comparison on high-stakes units
    # Cache extracted bounds per article
    bounds_cache: dict[str, list[Bound]] = {}
    def get_bounds(art_id: str, text: str) -> list[Bound]:
        if art_id not in bounds_cache:
            bounds_cache[art_id] = extract_bounds(text)
        return bounds_cache[art_id]

    flips = []   # Same val, same unit, strict vs inclusive flip (`<` vs `<=` or `>` vs `>=`)
    drifts = []  # Same unit, same direction, DIFFERENT val, AND L. was amended AFTER R./D.!

    HIGH_VALUE_UNITS = {"salaries", "habitants", "euros", "m2", "tonnes", "jours", "mois", "ans", "pourcent"}

    for l_row, rd_row, link_type in pairs:
        l_id, code, l_num, l_date, l_text = l_row
        rd_id, _, rd_num, rd_date, rd_text = rd_row

        lb = get_bounds(l_id, l_text)
        rb = get_bounds(rd_id, rd_text)
        if not lb or not rb:
            continue

        # Group by unit
        l_by_u: dict[str, list[Bound]] = {}
        r_by_u: dict[str, list[Bound]] = {}
        for b in lb:
            if b.unit in HIGH_VALUE_UNITS:
                l_by_u.setdefault(b.unit, []).append(b)
        for b in rb:
            if b.unit in HIGH_VALUE_UNITS:
                r_by_u.setdefault(b.unit, []).append(b)

        common_units = set(l_by_u) & set(r_by_u)
        for u in common_units:
            # 1) Boundary flip: exact same value, opposite strictness on same side (`<` vs `<=`, `>` vs `>=`)
            for b1 in l_by_u[u]:
                for b2 in r_by_u[u]:
                    min_v = 2 if u in ("ans", "mois", "jours") else 5
                    if b1.val == b2.val and b1.val >= min_v:
                        if {b1.op, b2.op} in ({"<", "<="}, {">", ">="}):
                            if any(x.val == b1.val and x.op == b2.op for x in l_by_u[u]):
                                continue
                            if any(x.val == b1.val and x.op == b1.op for x in r_by_u[u]):
                                continue
                            flips.append((l_row, rd_row, link_type, u, b1, b2))

            # 2) Stale Decree Threshold Drift:
            #    L. was updated AFTER R./D. (l_date > rd_date), AND on crisp threshold units
            #    (salaries, habitants, euros, m2, tonnes) L. and R./D. have different threshold values
            #    in the SAME direction (up to 3 bounds per article to keep signal high)
            if l_date > rd_date and u in {"salaries", "habitants", "euros", "m2", "tonnes"}:
                if len(l_by_u[u]) <= 3 and len(r_by_u[u]) <= 3:
                    l_vals = {b.val for b in l_by_u[u]}
                    r_vals = {b.val for b in r_by_u[u]}
                    # Only flag if the value in R. does NOT appear in L. at all!
                    for b1 in l_by_u[u]:
                        for b2 in r_by_u[u]:
                            if b2.val in l_vals or b1.val in r_vals:
                                continue
                            same_dir = (b1.op in ("<", "<=") and b2.op in ("<", "<=")) or (b1.op in (">", ">=") and b2.op in (">", ">="))
                            if same_dir and b1.val >= 5 and b2.val >= 5:
                                ratio = max(b1.val, b2.val) / min(b1.val, b2.val)
                                if ratio <= 5.0:
                                    drifts.append((l_row, rd_row, link_type, u, b1, b2))

    print(f"Stage 1 candidates: {len(flips)} boundary flips, {len(drifts)} stale-decree drifts ({time.time()-t0:.1f}s)")

    # Stage 2: CamemBERT syntactic head alignment on all unique articles in flips + drifts
    unique_articles: dict[str, str] = {}
    for l_row, rd_row, *_ in flips + drifts:
        unique_articles[l_row[0]] = l_row[4][:8000]
        unique_articles[rd_row[0]] = rd_row[4][:8000]

    print(f"Parsing {len(unique_articles)} unique articles with CamemBERT (fr_dep_news_trf)...")
    t1 = time.time()
    nlp = spacy.load("fr_dep_news_trf")
    ids = list(unique_articles.keys())
    docs = {aid: doc for aid, doc in zip(ids, nlp.pipe([unique_articles[i] for i in ids], batch_size=16))}
    print(f"CamemBERT parsed {len(docs)} articles in {time.time()-t1:.1f}s")

    def z3_eval(x, op, v):
        if op == "<": return x < v
        if op == "<=": return x <= v
        if op == ">": return x > v
        if op == ">=": return x >= v
        raise ValueError(op)

    verified_flips = []
    for l_row, rd_row, link_type, u, b1, b2 in flips:
        d1, d2 = docs[l_row[0]], docs[rd_row[0]]
        if b1.end > len(d1.text) or b2.end > len(d2.text):
            continue
        n1, v1, s1 = get_head(d1, b1.start, b1.end)
        n2, v2, s2 = get_head(d2, b2.start, b2.end)
        if not ((n1 and n1 == n2) or (v1 and v1 == v2)):
            continue
        # Z3 proof that exact boundary value satisfies one and NOT the other
        x = z3.Int("x")
        s = z3.Solver()
        s.add(x == b1.val, z3_eval(x, b1.op, b1.val) != z3_eval(x, b2.op, b2.val))
        if s.check() == z3.sat:
            verified_flips.append({
                "kind": "lr_boundary_flip",
                "code_name": l_row[1],
                "link_type": link_type,
                "l_id": l_row[0], "l_num": l_row[2], "l_date": l_row[3], "l_op": b1.op, "l_val": b1.val, "l_span": b1.span, "l_sent": s1[:240],
                "rd_id": rd_row[0], "rd_num": rd_row[2], "rd_date": rd_row[3], "rd_op": b2.op, "rd_val": b2.val, "rd_span": b2.span, "rd_sent": s2[:240],
                "unit": u, "head_noun": n1 if n1 == n2 else f"{n1}/{n2}", "head_verb": v1 if v1 == v2 else f"{v1}/{v2}",
            })

    verified_drifts = []
    for l_row, rd_row, link_type, u, b1, b2 in drifts:
        d1, d2 = docs[l_row[0]], docs[rd_row[0]]
        if b1.end > len(d1.text) or b2.end > len(d2.text):
            continue
        n1, v1, s1 = get_head(d1, b1.start, b1.end)
        n2, v2, s2 = get_head(d2, b2.start, b2.end)
        if not ((n1 and n1 == n2) or (v1 and v1 == v2)):
            continue
        # Z3 proof that there exists an x in the symmetric difference between L and R/D
        x = z3.Int("x")
        s = z3.Solver()
        s.add(x >= 0, z3_eval(x, b1.op, b1.val) != z3_eval(x, b2.op, b2.val))
        if s.check() == z3.sat:
            witness = s.model()[x].as_long()
            verified_drifts.append({
                "kind": "lr_threshold_drift",
                "code_name": l_row[1],
                "link_type": link_type,
                "witness": witness,
                "l_id": l_row[0], "l_num": l_row[2], "l_date": l_row[3], "l_op": b1.op, "l_val": b1.val, "l_span": b1.span, "l_sent": s1[:240],
                "rd_id": rd_row[0], "rd_num": rd_row[2], "rd_date": rd_row[3], "rd_op": b2.op, "rd_val": b2.val, "rd_span": b2.span, "rd_sent": s2[:240],
                "unit": u, "head_noun": n1 if n1 == n2 else f"{n1}/{n2}", "head_verb": v1 if v1 == v2 else f"{v1}/{v2}",
            })

    print(f"\n=== CROSS-ARTICLE L. vs R./D. RESULTS ===")
    print(f"Boundary Flips (CamemBERT + Z3): {len(verified_flips)} (from {len(flips)} Stage 1)")
    print(f"Stale Decree Drifts (CamemBERT + Z3): {len(verified_drifts)} (from {len(drifts)} Stage 1)")

    out = {"flips": verified_flips, "drifts": verified_drifts}
    with open("results/cross_article_lr.json", "w", encoding="utf-8") as fp:
        json.dump(out, fp, ensure_ascii=False, indent=2)

    print("\n--- TOP BOUNDARY FLIPS ---")
    for i, f in enumerate(verified_flips[:15], 1):
        print(f"[{i}] {f['code_name']} | L.{f['l_num']} ({f['l_date']}) vs {f['rd_num']} ({f['rd_date']}) [{f['link_type']}]")
        print(f"    L : {f['l_op']} {f['l_val']} {f['unit']} ({f['l_span']!r}) | {f['l_sent'][:150]}")
        print(f"    RD: {f['rd_op']} {f['rd_val']} {f['unit']} ({f['rd_span']!r}) | {f['rd_sent'][:150]}")
        print()

    print("\n--- TOP STALE-DECREE THRESHOLD DRIFTS ---")
    for i, d in enumerate(verified_drifts[:20], 1):
        print(f"[{i}] {d['code_name']} | L.{d['l_num']} ({d['l_date']}) vs {d['rd_num']} ({d['rd_date']}) [{d['link_type']}] witness={d['witness']}")
        print(f"    L : {d['l_op']} {d['l_val']} {d['unit']} ({d['l_span']!r}) | {d['l_sent'][:150]}")
        print(f"    RD: {d['rd_op']} {d['rd_val']} {d['unit']} ({d['rd_span']!r}) | {d['rd_sent'][:150]}")
        print()


if __name__ == "__main__":
    main()
