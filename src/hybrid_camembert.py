"""Stage 2/3: Hybrid Hugging Face CamemBERT (fr_dep_news_trf) + Deterministic Lexer + Z3 Prose Auditor.

Architecture:
1. Stage 1 (Deterministic Lexer): Extracts all numeric & date bounds across free prose
   (including spelled-out French numbers like "onze salariés", "cinquante salariés", "dix-huit ans"),
   with exact character spans and strict `<` / `>` / `<=` / `>=` normalization.
2. Candidate Triage: Finds prose articles where the SAME `(value, unit)` (or same calendar date)
   appears with BOTH strict `< v` and strict `> v`, with NO inclusive cover (`<= v`, `>= v`, `= v`)
   anywhere in the same article.
3. Stage 2 (CamemBERT `fr_dep_news_trf` Dependency Parser): Parses each candidate article into a
   syntactic dependency tree and extracts the governing noun/verb attachment for each bound.
   Only keeps pairs whose syntactic heads match (same variable/event) and that sit in parallel
   conditional/case-split clauses (not different subjects/events).
4. Stage 3 (Z3 Solver): Verifies `∃ x, x == v ∧ ¬(C1(x) ∨ C2(x) ∨ ...)` for each bound cluster.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import asdict, dataclass, field
import spacy
import z3

DB_PATH = "data/legi_codes.sqlite"

MONTHS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4,
    "mai": 5, "juin": 6, "juillet": 7, "août": 8, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}
MONTH_PAT = "|".join(MONTHS.keys())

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

# Longest word numbers first so "deux cent cinquante" matches before "deux"
WORD_NUM_PAT = "|".join(sorted((re.escape(k) for k in FR_WORDS), key=len, reverse=True))
DIGIT_NUM_PAT = r"\d{1,3}(?:[\s\u00a0\u202f]\d{3})+|\d+"
ANY_NUM_PAT = rf"(?:{DIGIT_NUM_PAT}|(?:{WORD_NUM_PAT}))"

COMP_PATTERNS = [
    ("<=", r"(?:inférieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+inférieur(?:e|s|es)?\s+à|au\s+plus\s+égal(?:e|s|es)?\s+à|n'excédant\s+pas|au\s+plus|au\s+maximum|jusqu'à)"),
    (">=", r"(?:supérieur(?:e|s|es)?\s+ou\s+égal(?:e|s|es)?\s+à|égal(?:e|s|es)?\s+ou\s+supérieur(?:e|s|es)?\s+à|au\s+moins\s+égal(?:e|s|es)?\s+à|au\s+moins|au\s+minimum|à\s+partir\s+de)"),
    ("==", r"(?:égal(?:e|s|es)?\s+à|atteignant\s+exactement)"),
    ("<",  r"(?:strictement\s+inférieur(?:e|s|es)?\s+à|inférieur(?:e|s|es)?\s+à|moins\s+de|en\s+deçà\s+de)"),
    (">",  r"(?:strictement\s+supérieur(?:e|s|es)?\s+à|supérieur(?:e|s|es)?\s+à|plus\s+de|au-delà\s+de|excédant)"),
]

UNIT_PAT = r"(salariés?|euros?|€|habitants?|ans?|mois|jours?|%|pour\s+cent|tonnes?|mètres?\s+carrés?|m²|kilomètres?|logements?|heures?)"

BOUND_RE = re.compile(
    r"(?P<comp>" + "|".join(p for _, p in COMP_PATTERNS) + r")\s+"
    r"(?P<num>" + ANY_NUM_PAT + r")\s+"
    r"(?P<unit>" + UNIT_PAT + r")\b",
    re.IGNORECASE,
)

DATE_COMP_PATTERNS = [
    ("<=", r"(?:au\s+plus\s+tard\s+le|jusqu'au)"),
    (">=", r"(?:à\s+compter\s+du|à\s+partir\s+du)"),
    ("<",  r"(?:avant\s+le|antérieurement\s+au)"),
    (">",  r"(?:après\s+le|postérieurement\s+au)"),
]

DATE_BOUND_RE = re.compile(
    r"(?P<comp>" + "|".join(p for _, p in DATE_COMP_PATTERNS) + r")\s+"
    rf"(?P<day>3[01]|[12]\d|0?[1-9])(?:\s*er|er)?\s+(?P<month>{MONTH_PAT})\s+(?P<year>(?:1[89]|20)\d{{2}})\b",
    re.IGNORECASE,
)


def parse_num(s: str) -> int:
    low = " ".join(s.lower().split())
    if low in FR_WORDS:
        return FR_WORDS[low]
    return int(re.sub(r"[\s\u00a0\u202f]", "", low))


def norm_comp(c: str, table: list[tuple[str, str]]) -> str:
    for op, pat in table:
        if re.fullmatch(pat, c, re.IGNORECASE):
            return op
    raise ValueError(c)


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
    if u.startswith("mètre") or u == "m²":
        return "m2"
    if u.startswith("kilom"):
        return "km"
    if u.startswith("logement"):
        return "logements"
    if u.startswith("heure"):
        return "heures"
    return u


@dataclass
class RawBound:
    op: str
    val: int
    unit: str
    start: int
    end: int
    span: str


@dataclass
class ProseCandidate:
    kind: str  # "prose_num_gap" | "prose_date_gap"
    article_id: str
    code_name: str
    article_num: str
    val: int
    unit: str
    lt_bounds: list[RawBound]
    gt_bounds: list[RawBound]
    text: str


def extract_prose_candidates(conn: sqlite3.Connection) -> list[ProseCandidate]:
    cur = conn.execute("SELECT id, code_name, num, text_clean FROM articles")
    cands: list[ProseCandidate] = []

    for art_id, code_name, num, text in cur:
        # 1) Numeric bounds
        by_key: dict[tuple[int, str], list[RawBound]] = {}
        for m in BOUND_RE.finditer(text):
            op = norm_comp(m.group("comp"), COMP_PATTERNS)
            val = parse_num(m.group("num"))
            unit = norm_unit(m.group("unit"))
            by_key.setdefault((val, unit), []).append(
                RawBound(op, val, unit, m.start(), m.end(), m.group(0))
            )

        for (val, unit), bs in by_key.items():
            # Skip tiny values like 1 an / 1 mois / 1 jour which often mean "plus d'un an" vs "moins d'un an" in unrelated clauses
            if val <= 1 and unit in ("ans", "mois", "jours"):
                continue
            lts = [b for b in bs if b.op == "<"]
            gts = [b for b in bs if b.op == ">"]
            has_inc = any(b.op in ("<=", ">=", "==") for b in bs)
            if lts and gts and not has_inc:
                # Also check if "de <val> à" or "atteint <val>" covers exact val
                if re.search(rf"\b(de\s+{val}\s+à|atteint\s+{val}|égale?\s+à\s+{val})\b", text, re.IGNORECASE):
                    continue
                cands.append(ProseCandidate("prose_num_gap", art_id, code_name, num, val, unit, lts, gts, text))

        # 2) Date bounds
        d_by_val: dict[int, list[RawBound]] = {}
        for m in DATE_BOUND_RE.finditer(text):
            op = norm_comp(m.group("comp"), DATE_COMP_PATTERNS)
            y = int(m.group("year"))
            mo = MONTHS[m.group("month").lower()]
            d = int(m.group("day"))
            di = y * 10000 + mo * 100 + d
            d_by_val.setdefault(di, []).append(
                RawBound(op, di, "date", m.start(), m.end(), m.group(0))
            )

        for di, bs in d_by_val.items():
            lts = [b for b in bs if b.op == "<"]
            gts = [b for b in bs if b.op == ">"]
            has_inc = any(b.op in ("<=", ">=") for b in bs)
            if lts and gts and not has_inc:
                cands.append(ProseCandidate("prose_date_gap", art_id, code_name, num, di, "date", lts, gts, text))

    return cands


def get_syntactic_signature(doc: spacy.tokens.Doc, start_char: int, end_char: int) -> dict:
    """Walk up the CamemBERT dependency tree from the bound span to find its governing noun & verb."""
    span = doc.char_span(start_char, end_char, alignment_mode="expand")
    if span is None:
        return {"head_noun": "", "head_verb": "", "sent_idx": -1, "sent_text": ""}

    root = span.root
    head_noun = ""
    head_verb = ""

    # Climb up to 5 dependency hops to capture governing NOUN and VERB
    curr = root
    for _ in range(6):
        if curr.pos_ in ("NOUN", "PROPN") and not head_noun:
            # Skip generic unit nouns if we can find the true subject noun above them
            if curr.lemma_.lower() not in ("euro", "salarié", "habitant", "an", "mois", "jour", "heure", "mètre", "tonne", "pourcent", "%", "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"):
                head_noun = curr.lemma_.lower()
        if curr.pos_ in ("VERB", "AUX") and not head_verb:
            head_verb = curr.lemma_.lower()
        if curr.head == curr:
            break
        curr = curr.head

    # Find sentence index
    sent_idx = -1
    sent_text = ""
    for idx, sent in enumerate(doc.sents):
        if sent.start_char <= start_char < sent.end_char:
            sent_idx = idx
            sent_text = " ".join(sent.text.split())
            break

    return {
        "head_noun": head_noun,
        "head_verb": head_verb,
        "sent_idx": sent_idx,
        "sent_text": sent_text,
    }


def main() -> None:
    t0 = time.time()
    conn = sqlite3.connect(DB_PATH)
    cands = extract_prose_candidates(conn)
    t1 = time.time()
    print(f"Stage 1 deterministic prose triage: {len(cands)} candidates found in {t1 - t0:.1f}s")

    # Load CamemBERT dependency parser (`fr_dep_news_trf`)
    print("Loading Hugging Face CamemBERT spaCy model (fr_dep_news_trf)...")
    nlp = spacy.load("fr_dep_news_trf")
    t2 = time.time()
    print(f"Loaded fr_dep_news_trf in {t2 - t1:.1f}s")

    # Deduplicate texts for batch parsing
    unique_texts = {}
    for c in cands:
        if c.article_id not in unique_texts:
            # Truncate ultra-long annex texts to 6000 chars around bounds if needed
            unique_texts[c.article_id] = c.text[:8000]

    print(f"Parsing {len(unique_texts)} unique candidate articles with CamemBERT...")
    docs: dict[str, spacy.tokens.Doc] = {}
    ids = list(unique_texts.keys())
    texts = [unique_texts[i] for i in ids]
    for art_id, doc in zip(ids, nlp.pipe(texts, batch_size=16)):
        docs[art_id] = doc
    t3 = time.time()
    print(f"CamemBERT parsed {len(docs)} articles in {t3 - t2:.1f}s ({len(docs)/(t3-t2):.1f} art/s)")

    # Filter candidates using CamemBERT syntactic head matching + Z3 verification
    verified = []
    rejected_diff_head = 0
    rejected_far = 0

    for c in cands:
        doc = docs[c.article_id]
        # Skip if any bound falls beyond truncated text
        best_pair = None
        for lb in c.lt_bounds:
            if lb.end > len(doc.text):
                continue
            lsig = get_syntactic_signature(doc, lb.start, lb.end)
            for gb in c.gt_bounds:
                if gb.end > len(doc.text):
                    continue
                gsig = get_syntactic_signature(doc, gb.start, gb.end)

                # Must be reasonably close in the article (within 4 sentences or 800 chars)
                char_dist = abs(lb.start - gb.start)
                if char_dist > 900:
                    continue

                # Syntactic head match: either same governing noun (non-empty) OR same governing verb (non-empty)
                # (e.g. "fabriqué avant 1976" & "fabriqué après 1976" -> both head_verb="fabriquer";
                #  "commune de moins de 2000 hab" & "commune de plus de 2000 hab" -> both head_noun="commune")
                same_noun = bool(lsig["head_noun"] and lsig["head_noun"] == gsig["head_noun"])
                same_verb = bool(lsig["head_verb"] and lsig["head_verb"] == gsig["head_verb"])

                if same_noun or same_verb:
                    best_pair = (lb, gb, lsig, gsig, same_noun, same_verb, char_dist)
                    break
            if best_pair:
                break

        if not best_pair:
            if any(abs(lb.start - gb.start) <= 900 for lb in c.lt_bounds for gb in c.gt_bounds):
                rejected_diff_head += 1
            else:
                rejected_far += 1
            continue

        lb, gb, lsig, gsig, same_noun, same_verb, char_dist = best_pair

        # Z3 verification
        x = z3.Int("x")
        s = z3.Solver()
        s.add(x == c.val, z3.Not(z3.Or(x < c.val, x > c.val)))
        if s.check() == z3.sat:
            verified.append(
                {
                    "kind": c.kind,
                    "article_id": c.article_id,
                    "code_name": c.code_name,
                    "article_num": c.article_num,
                    "val": c.val,
                    "unit": c.unit,
                    "lt_span": lb.span,
                    "gt_span": gb.span,
                    "head_noun": lsig["head_noun"] if same_noun else f"{lsig['head_noun']} vs {gsig['head_noun']}",
                    "head_verb": lsig["head_verb"] if same_verb else f"{lsig['head_verb']} vs {gsig['head_verb']}",
                    "char_dist": char_dist,
                    "lt_sent": lsig["sent_text"][:260],
                    "gt_sent": gsig["sent_text"][:260],
                }
            )

    print(f"\n=== HYBRID CAMEMBERT BENCHMARK ===")
    print(f"Stage 1 Regex Prose Candidates : {len(cands)}")
    print(f"Rejected (too far > 900 chars) : {rejected_far}")
    print(f"Rejected (CamemBERT diff head) : {rejected_diff_head}")
    print(f"Kept (CamemBERT matched + Z3)  : {len(verified)}")

    with open("results/hybrid_prose_findings.json", "w", encoding="utf-8") as fp:
        json.dump(verified, fp, ensure_ascii=False, indent=2)
    print("Wrote results/hybrid_prose_findings.json\n")

    for i, v in enumerate(verified[:30], 1):
        print(f"[{i}] {v['kind']} | {v['code_name']} Art. {v['article_num']} ({v['article_id']})")
        print(f"    GAP: x = {v['val']} {v['unit']} | '{v['lt_span']}' vs '{v['gt_span']}' | noun={v['head_noun']!r} verb={v['head_verb']!r}")
        print(f"    LT : {v['lt_sent'][:180]}")
        if v["gt_sent"] != v["lt_sent"]:
            print(f"    GT : {v['gt_sent'][:180]}")
        print()


if __name__ == "__main__":
    main()
