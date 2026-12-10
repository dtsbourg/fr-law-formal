"""Cross-Article L2 Contradiction Miner (v2): L. (Statute) vs R./D. (Implementing Decree).

Uses:
1. Implementation graph: 64,805 (L., R./D.) pairs (same-number siblings + explicit citations).
2. Expanded deterministic French legal lexer:
   - Inequality bounds (`<`, `<=`, `>`, `>=`) on salaries, habitants, euros, m2, tonnes, jours, mois, ans, %.
   - Post-posed French bounds (`50 salariés et plus`, `3 500 habitants et plus`).
   - Statutory caps & deadlines (`ne peut excéder X jours/mois`, `délai maximal de X`, `dans un délai de X`).
3. CamemBERT (`fr_dep_news_trf`) contextual embedding cosine similarity between the L. sentence
   and the R./D. sentence (replaces brittle exact-lemma matching across articles!).
4. Z3 SMT verification of every boundary flip, cap violation, and stale-decree drift.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import dataclass
import numpy as np
import spacy
import z3

DB_PATH = "data/legi_codes.sqlite"

FR_WORDS = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5,
    "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
    "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15,
    "seize": 16, "dix-sept": 17, "dix-huit": 18, "dix-neuf": 19,
    "vingt": 20, "vingt-cinq": 25, "trente": 30, "quarante": 40,
    "quarante-cinq": 45, "quarante-neuf": 49, "cinquante": 50, "soixante": 60,
    "soixante-cinq": 65, "soixante-dix": 70, "quatre-vingts": 80, "quatre-vingt": 80,
    "quatre-vingt-dix": 90, "cent": 100, "deux cents": 200, "deux cent cinquante": 250,
    "trois cents": 300, "cinq cents": 500, "mille": 1000, "deux mille": 2000,
    "trois mille": 3000, "cinq mille": 5000, "dix mille": 10000,
}
WORD_NUM_PAT = "|".join(sorted((re.escape(k) for k in FR_WORDS), key=len, reverse=True))
DIGIT_NUM_PAT = r"\d{1,3}(?:[\s\u00a0\u202f]\d{3})+|\d+"
ANY_NUM_PAT = rf"(?:{DIGIT_NUM_PAT}|(?:{WORD_NUM_PAT}))"

COMP_PATTERNS = [
    ("<=", r"(?:inférieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+inférieur(?:e|s|es)?\s+à|au\s+plus\s+égal(?:e|s|es)?\s+à|n'excédant\s+pas|ne\s+peut\s+excéder|ne\s+peut\s+dépasser|au\s+plus|au\s+maximum|dans\s+la\s+limite\s+de|délai\s+maximal\s+de|délai\s+maximum\s+de)"),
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

# Post-posed: "50 salariés et plus", "3 500 habitants et plus" -> >=
POST_GE_RE = re.compile(
    rf"\b(?P<num>{ANY_NUM_PAT})\s+(?P<unit>salariés?|habitants?)\s+et\s+plus\b",
    re.IGNORECASE,
)

# Explicit deadline in R./D.: "dans un délai de X jours/mois/ans"
DELAI_RE = re.compile(
    rf"\bdans\s+un\s+délai\s+de\s+(?P<num>{ANY_NUM_PAT})\s+(?P<unit>jours?|mois|ans?)\b",
    re.IGNORECASE,
)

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
        out.append(Bound(norm_comp(m.group("comp")), parse_num(m.group("num")), norm_unit(m.group("unit")), m.start(), m.end(), m.group(0)))
    for m in POST_GE_RE.finditer(text):
        out.append(Bound(">=", parse_num(m.group("num")), norm_unit(m.group("unit")), m.start(), m.end(), m.group(0)))
    return out


def extract_delais(text: str) -> list[Bound]:
    out = []
    for m in DELAI_RE.finditer(text):
        out.append(Bound("==", parse_num(m.group("num")), norm_unit(m.group("unit")), m.start(), m.end(), m.group(0)))
    return out


def strip_prefix(num: str) -> tuple[str, str]:
    m = re.match(r"^(L|R|D|A|LO)\.?\s*(.+)$", num.strip())
    return (m.group(1), m.group(2).strip()) if m else ("", num.strip())


def sentence_around(text: str, pos: int) -> str:
    # Extract the sentence containing `pos`
    lo = max(text.rfind(".", 0, pos), text.rfind("\n", 0, pos))
    hi_dot = text.find(".", pos)
    hi_nl = text.find("\n", pos)
    cands = [x for x in (hi_dot, hi_nl) if x != -1]
    hi = min(cands) + 1 if cands else len(text)
    return " ".join(text[lo + 1 : hi].split())[:350]


def main() -> None:
    t0 = time.time()
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, code_name, num, date_debut, text_clean FROM articles").fetchall()

    l_index: dict[tuple[str, str], tuple] = {}
    rd_articles: list[tuple] = []
    for row in rows:
        pref, base = strip_prefix(row[2])
        if pref in ("L", "LO"):
            l_index[(row[1], base)] = row
        elif pref in ("R", "D"):
            rd_articles.append((row, pref, base))

    pairs: list[tuple[tuple, tuple, str]] = []
    seen: set[tuple[str, str]] = set()
    for rd_row, pref, base in rd_articles:
        rd_id, code, rd_num, rd_date, rd_text = rd_row
        if (code, base) in l_index:
            l_row = l_index[(code, base)]
            if (l_row[0], rd_id) not in seen:
                seen.add((l_row[0], rd_id))
                pairs.append((l_row, rd_row, "same_number"))
        for m in L_CITE_RE.finditer(rd_text):
            cb = m.group(1)
            if (code, cb) in l_index:
                l_row = l_index[(code, cb)]
                if (l_row[0], rd_id) not in seen:
                    seen.add((l_row[0], rd_id))
                    pairs.append((l_row, rd_row, "explicit_cite"))

    print(f"Built {len(pairs):,} (L., R./D.) pairs in {time.time()-t0:.1f}s")

    b_cache: dict[str, list[Bound]] = {}
    d_cache: dict[str, list[Bound]] = {}
    def get_b(aid: str, txt: str) -> list[Bound]:
        if aid not in b_cache:
            b_cache[aid] = extract_bounds(txt)
        return b_cache[aid]
    def get_d(aid: str, txt: str) -> list[Bound]:
        if aid not in d_cache:
            d_cache[aid] = extract_delais(txt)
        return d_cache[aid]

    flips = []
    drifts = []
    cap_violations = []

    for l_row, rd_row, link_type in pairs:
        l_id, code, l_num, l_date, l_text = l_row
        rd_id, _, rd_num, rd_date, rd_text = rd_row

        lb = get_b(l_id, l_text)
        rb = get_b(rd_id, rd_text)

        # 1) Boundary flips (same val, same unit, strict vs inclusive)
        if lb and rb:
            l_by_u: dict[str, list[Bound]] = {}
            r_by_u: dict[str, list[Bound]] = {}
            for b in lb:
                l_by_u.setdefault(b.unit, []).append(b)
            for b in rb:
                r_by_u.setdefault(b.unit, []).append(b)

            for u in set(l_by_u) & set(r_by_u):
                min_v = 2 if u in ("ans", "mois", "jours") else 5
                for b1 in l_by_u[u]:
                    for b2 in r_by_u[u]:
                        if b1.val == b2.val and b1.val >= min_v and {b1.op, b2.op} in ({"<", "<="}, {">", ">="}):
                            if any(x.val == b1.val and x.op == b2.op for x in l_by_u[u]):
                                continue
                            if any(x.val == b1.val and x.op == b1.op for x in r_by_u[u]):
                                continue
                            flips.append((l_row, rd_row, link_type, u, b1, b2))

                # 2) Stale-decree threshold drift on salaries / habitants / euros / m2 / tonnes
                if l_date > rd_date and u in {"salaries", "habitants", "euros", "m2", "tonnes"}:
                    if len(l_by_u[u]) <= 3 and len(r_by_u[u]) <= 3:
                        l_vals = {b.val for b in l_by_u[u]}
                        r_vals = {b.val for b in r_by_u[u]}
                        for b1 in l_by_u[u]:
                            for b2 in r_by_u[u]:
                                if b2.val in l_vals or b1.val in r_vals:
                                    continue
                                same_dir = (b1.op in ("<", "<=") and b2.op in ("<", "<=")) or (b1.op in (">", ">=") and b2.op in (">", ">="))
                                if same_dir and b1.val >= 5 and b2.val >= 5:
                                    if max(b1.val, b2.val) / min(b1.val, b2.val) <= 5.0:
                                        drifts.append((l_row, rd_row, link_type, u, b1, b2))

        # 3) Statutory deadline cap violation: L. says `ne peut excéder / délai maximal <= D_L` and R./D. says `dans un délai de D_R` with D_R > D_L!
        l_caps = [b for b in lb if b.op == "<=" and b.unit in ("jours", "mois", "ans") and re.search(r"(excéder|dépasser|maximal|maximum|au plus)", b.span, re.IGNORECASE)]
        if l_caps:
            rd_delais = get_d(rd_id, rd_text)
            for lc in l_caps:
                for rd_d in rd_delais:
                    if lc.unit == rd_d.unit and rd_d.val > lc.val:
                        cap_violations.append((l_row, rd_row, link_type, lc.unit, lc, rd_d))

    print(f"Stage 1 candidates ({time.time()-t0:.1f}s): {len(flips)} flips, {len(drifts)} stale drifts, {len(cap_violations)} deadline cap violations")

    # Stage 2: Score every candidate pair using CamemBERT (fr_dep_news_trf) sentence embeddings!
    # We pool the transformer last hidden state over each sentence to measure semantic alignment.
    all_cands = [("flip", *x) for x in flips] + [("drift", *x) for x in drifts] + [("cap_violation", *x) for x in cap_violations]
    if not all_cands:
        print("No candidates found.")
        return

    # Collect unique sentences
    sent_set: set[str] = set()
    cand_sents = []
    for kind, l_row, rd_row, link_type, u, b1, b2 in all_cands:
        s1 = sentence_around(l_row[4], b1.start)
        s2 = sentence_around(rd_row[4], b2.start)
        sent_set.add(s1)
        sent_set.add(s2)
        cand_sents.append((kind, l_row, rd_row, link_type, u, b1, b2, s1, s2))

    print(f"Computing CamemBERT contextual embeddings for {len(sent_set)} unique sentences...")
    t1 = time.time()
    nlp = spacy.load("fr_dep_news_trf")
    sent_list = list(sent_set)
    vecs: dict[str, np.ndarray] = {}
    for sent, doc in zip(sent_list, nlp.pipe(sent_list, batch_size=32)):
        trf = doc._.trf_data
        # curated-transformers stores last hidden layer in trf.last_hidden_layer_state.data
        arr = trf.last_hidden_layer_state.data
        if hasattr(arr, "get"):
            arr = arr.get()
        arr = np.asarray(arr, dtype=np.float32)
        v = arr.mean(axis=0) if arr.ndim == 2 and len(arr) > 0 else np.zeros(768, dtype=np.float32)
        norm = np.linalg.norm(v)
        vecs[sent] = v / norm if norm > 0 else v
    print(f"Embedded {len(vecs)} sentences with CamemBERT in {time.time()-t1:.1f}s")

    # Score, verify with Z3, and rank by CamemBERT cosine similarity!
    results = []
    for kind, l_row, rd_row, link_type, u, b1, b2, s1, s2 in cand_sents:
        sim = float(np.dot(vecs[s1], vecs[s2]))
        # Z3 witness check
        x = z3.Int("x")
        def z3_e(op, v):
            return {"<": x < v, "<=": x <= v, ">": x > v, ">=": x >= v, "==": x == v}[op]
        s = z3.Solver()
        if kind == "cap_violation":
            s.add(x == b2.val, z3.Not(z3_e(b1.op, b1.val)))
        elif kind == "flip":
            s.add(x == b1.val, z3_e(b1.op, b1.val) != z3_e(b2.op, b2.val))
        else:
            s.add(x >= 0, z3_e(b1.op, b1.val) != z3_e(b2.op, b2.val))
        if s.check() != z3.sat:
            continue
        witness = s.model()[x].as_long()
        results.append({
            "kind": kind,
            "sim": round(sim, 4),
            "code_name": l_row[1],
            "link_type": link_type,
            "unit": u,
            "witness": witness,
            "l_id": l_row[0], "l_num": l_row[2], "l_date": l_row[3], "l_op": b1.op, "l_val": b1.val, "l_span": b1.span, "l_sent": s1,
            "rd_id": rd_row[0], "rd_num": rd_row[2], "rd_date": rd_row[3], "rd_op": b2.op, "rd_val": b2.val, "rd_span": b2.span, "rd_sent": s2,
        })

    # Deduplicate by (l_id, rd_id, unit, kind) keeping highest sim
    dedup: dict[tuple, dict] = {}
    for r in results:
        k = (r["kind"], r["l_id"], r["rd_id"], r["unit"])
        if k not in dedup or r["sim"] > dedup[k]["sim"]:
            dedup[k] = r

    ranked = sorted(dedup.values(), key=lambda r: r["sim"], reverse=True)
    with open("results/cross_article_lr_v2.json", "w", encoding="utf-8") as fp:
        json.dump(ranked, fp, ensure_ascii=False, indent=2)

    for cat in ("flip", "drift", "cap_violation"):
        sub = [r for r in ranked if r["kind"] == cat]
        print(f"\n=== {cat.upper()} ({len(sub)} total, top 15 by CamemBERT similarity) ===")
        for i, r in enumerate(sub[:15], 1):
            print(f"[{i}] sim={r['sim']:.3f} | {r['code_name']} | {r['l_num']} ({r['l_date']}) vs {r['rd_num']} ({r['rd_date']}) [{r['link_type']}]")
            print(f"    L : {r['l_op']} {r['l_val']} {r['unit']} ({r['l_span']!r}) | {r['l_sent'][:160]}")
            print(f"    RD: {r['rd_op']} {r['rd_val']} {r['unit']} ({r['rd_span']!r}) | {r['rd_sent'][:160]}")
            print()


if __name__ == "__main__":
    main()
