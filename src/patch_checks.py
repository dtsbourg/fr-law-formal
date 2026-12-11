"""Track A (v2): High-precision corpus-wide in-text patch-applies check across all 165,362 active code articles.

Key precision improvements over v1 (following patch_handcheck.json):
1. Strip ALL quoted spans (`«...»`, `“...”`, `"..."`) before looking for target article headings,
   so article numbers inside quoted text are NEVER mistaken for the target article.
2. Only bind targets from true legislative heading prepositions:
     - "A l'article X"
     - "Au <subdiv> de l'article X"
     - "L'article X est [ainsi] modifié"
     - "Pour l'application [à ...] de l'article X"
   Never bind to scope phrases ("défini à l'article", "mentionné à l'article", "prévu à l'article").
3. Track heading scope across sub-bullets (`a)`, `b)`, `c)`) under a numbered heading (`1° A l'article X :`),
   and reset cleanly whenever a new heading targets a different/repealed/multi-article target.
4. Normalize trivial formatting differences (`1 er` -> `1er`, `/` spacing, punctuation spacing) while keeping
   case and accents strict.
"""

from __future__ import annotations

import collections
import json
import re
import sqlite3
import time
from pathlib import Path

GRAPH_PATH = "data/legi_graph.sqlite"
OUT = Path("results/patch_findings.json")

QUOTE_OPEN = r"[«\"“]"
QUOTE_CLOSE = r"[»\"”]"

PATCH_RE = re.compile(
    r"(?P<kind>les\s+mots|le\s+mot|le\s+nombre|les\s+nombres|la\s+référence|les\s+références|"
    r"la\s+date|le\s+taux|le\s+montant|la\s+somme|les\s+chiffres|le\s+chiffre)\s*:\s*"
    + QUOTE_OPEN + r"\s*(?P<old>[^»\"”\n]{2,180}?)\s*" + QUOTE_CLOSE
    + r"\s*(?:sont\s+(?:remplacés|supprimés)|est\s+(?:remplacé|remplacée|supprimé|supprimée))",
    re.I,
)

# Quoted span stripper (so article numbers inside replacement quotes are invisible to heading parser)
QUOTED_SPAN_RE = re.compile(r"«[^»\n]*»|“[^”\n]*”|\"[^\"\n]*\"")

ART_NUM_PAT = (
    r"(?:(?:LO|L|R|D|A)\*?\s*\.?\s*\d[\d\-A-Za-z]*(?:\s+[A-Z](?![a-zà-ÿ]))?"
    r"|\d[\d\-]*(?:\s+(?:bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies|[A-Z](?![a-zà-ÿ])))?)"
)

# Strict legislative heading patterns (ONLY true patch targets, never "mentionné à l'article" / "prévu à l'article")
HEADING_RE = re.compile(
    r"(?:^|[;\n]\s*|\.\s+|,\s+)"
    r"(?:(?:[IVX]+\s*[\.\-–—]|\d+°(?:\s+(?:bis|ter|quater|quinquies))?|[a-z]\)|[-–—])\s*)*"
    r"(?:"
    rf"(?:A|À)\s+l'article\s+(?P<n1>{ART_NUM_PAT})(?![\d\-])(?P<tail1>[^,;\n:.]{{0,40}})"
    rf"|Au(?:x)?\s+(?:[^,;\n:.]{{1,75}}?)\s+de\s+l'article\s+(?P<n2>{ART_NUM_PAT})(?![\d\-])(?P<tail2>[^,;\n:.]{{0,40}})"
    rf"|L'article\s+(?P<n3>{ART_NUM_PAT})(?![\d\-])\s+est\s+(?:(?:ainsi\s+)?modifié|applicable)(?P<tail3>[^,;\n:.]{{0,25}})"
    rf"|Pour\s+(?:l'application|son\s+application)\s+(?:[^,;\n:.]{{0,55}}?\s+)?de\s+l'article\s+(?P<n4>{ART_NUM_PAT})(?![\d\-])(?P<tail4>[^,;\n:.]{{0,40}})"
    r")",
    re.I,
)

# Multi-article heading ("Aux articles X et Y", "Pour l'application des articles X à Y") -> resets current target to None!
MULTI_HEADING_RE = re.compile(
    r"(?:^|[;\n]\s*|\.\s+)"
    r"(?:(?:[IVX]+\s*[\.\-–—]|\d+°(?:\s+(?:bis|ter|quater))?|[a-z]\)|[-–—])\s*)*"
    r"(?:Aux\s+articles\s+|Les\s+articles\s+|Pour\s+l'application\s+(?:[^,;\n:.]{0,40}?\s+)?des\s+articles\s+|Dans\s+tous\s+les\s+articles)",
    re.I,
)

OTHER_CODE_RE = re.compile(r"\bdu\s+(?:code\s+[a-zà-ÿ']+|même\s+code)\b", re.I)


def norm_ws(s: str) -> str:
    """Normalize whitespace, DILA <sup>er</sup> split ('1 er' -> '1er'), '/' spacing, and apostrophes (keep case & accents!)."""
    s = s.replace("\u00a0", " ").replace("\u202f", " ").replace("’", "'").replace("–", "-").replace("—", "-")
    s = " ".join(s.split())
    s = re.sub(r"\b1\s+er\b", "1er", s)
    s = re.sub(r"\s+([,.;:])", r"\1", s)
    s = re.sub(r"\s*/\s*", "/", s)
    return s


def norm_num(num: str) -> str:
    return re.sub(r"[\s.*]", "", num or "").upper()


def norm_trivial(s: str) -> str:
    """Normalize purely typographical differences: ligatures (œ/oe, æ/ae), inner quotes, hyphens, comma/edge spacing."""
    s = norm_ws(s)
    s = s.replace("œ", "oe").replace("Œ", "OE").replace("æ", "ae").replace("Æ", "AE")
    s = re.sub(r"[«»“”\"]", " ", s)
    s = s.replace("-", " ")
    s = re.sub(r"\s*([,;:])\s*", r"\1 ", s)
    s = re.sub(r"\(\s*(UE|CE|CEE)\s*\)", r"\1", s)
    s = " ".join(s.split())
    return s.strip(" ,;.")


def loose_match(old: str, hay: str) -> bool:
    """True if `old` matches `hay` after normalizing purely typographical diffs (ligatures, hyphens, inner quotes, edge punctuation)."""
    o = norm_trivial(old)
    return bool(o) and o in norm_trivial(hay)


def extract_target_heading(seg_clean: str, cid: str, self_num: str, by_cid_num: dict) -> tuple[str | None, str]:
    """Scan a quote-stripped segment for the last explicit heading target.
    Returns (resolved_num_or_None, status) where status in ('found', 'multi_or_other', 'none')."""
    events: list[tuple[int, str, str | None]] = []
    for m in MULTI_HEADING_RE.finditer(seg_clean):
        events.append((m.start(), "multi", None))
    for m in HEADING_RE.finditer(seg_clean):
        num = m.group("n1") or m.group("n2") or m.group("n3") or m.group("n4")
        tail = m.group("tail1") or m.group("tail2") or m.group("tail3") or m.group("tail4") or ""
        # Reject if immediately followed by "et à l'article" or "du code <other>"
        if re.search(r"\bet\s+(?:à\s+l'article|de\s+l'article)", tail, re.I) or OTHER_CODE_RE.search(tail):
            events.append((m.start(), "other", None))
            continue
        nn = norm_num(num)
        # If a trailing single-letter suffix was grabbed (e.g. "R. 421-24 A"), fall back to base num if suffix doesn't exist
        if (cid, nn) not in by_cid_num and re.search(r"\s+[A-Z]$", num):
            base_nn = norm_num(re.sub(r"\s+[A-Z]$", "", num))
            if (cid, base_nn) in by_cid_num or base_nn == norm_num(self_num):
                nn = base_nn
        if nn == norm_num(self_num):
            events.append((m.start(), "self", nn))
        elif (cid, nn) in by_cid_num:
            events.append((m.start(), "found", nn))
        else:
            # Explicit heading pointing to a repealed article or another code -> clear target!
            events.append((m.start(), "missing_target", None))

    if not events:
        return None, "none"
    events.sort(key=lambda e: e[0])
    _, kind, val = events[-1]
    if kind == "found":
        return val, "found"
    if kind == "self":
        return val, "self"
    return None, "multi_or_other"


def is_same_article_scope(seg_clean: str) -> bool:
    return bool(
        re.search(
            r"(?:du\s+présent\s+article|(?:au|du)\s+(?:[1-9]\d*°\s+du\s+)?(?:I|II|III|IV)\b|"
            r"au\s+(?:premier|deuxième|second|troisième|quatrième|cinquième|dernier)\s+alinéa)",
            seg_clean,
            re.I,
        )
    )


def main() -> None:
    t0 = time.time()
    conn = sqlite3.connect(GRAPH_PATH)
    rows = conn.execute(
        """SELECT id, text_cid, text_title, num, date_debut, text
           FROM nodes WHERE kind = 'code' AND in_force = 1 AND text IS NOT NULL"""
    ).fetchall()

    by_cid_num: dict[tuple[str, str], tuple] = {}
    for r in rows:
        by_cid_num[(r[1], norm_num(r[3]))] = r

    print(f"Loaded {len(rows):,} active code articles in {time.time()-t0:.1f}s")

    total_patches = 0
    resolved_direct = 0
    resolved_inherited = 0
    resolved_self = 0
    unresolved = 0

    misses_non_case = []
    misses_case_only = []
    misses_trivial = []

    for art_id, cid, code_name, num, date_debut, text in rows:
        if "A modifié les dispositions suivantes" in text:
            continue
        matches = list(PATCH_RE.finditer(text))
        if not matches:
            continue

        is_lifou_table = bool(re.search(r"(?:colonne\s+de\s+gauche\s+du\s+tableau|tableau\s+ci-après)", text[:600], re.I))
        opening_clean = QUOTED_SPAN_RE.sub(" <Q> ", text[:450])
        open_target, open_status = extract_target_heading(opening_clean, cid, num, by_cid_num)
        is_overseas_dispatch = is_lifou_table or bool(
            re.search(
                r"(?:Pour\s+l'application\s+(?:des\s+articles|du\s+présent\s+(?:livre|titre|chapitre))|"
                r"sont\s+applicables\s+(?:en|à|aux|dans)\b)",
                opening_clean,
                re.I,
            )
        )

        # Walk sequentially through the article, updating `active_target` whenever a heading appears!
        active_target: str | None = open_target if open_status == "found" else None
        cursor = 0

        for m in matches:
            total_patches += 1
            old_norm = norm_ws(m.group("old"))
            if len(old_norm) < 2:
                cursor = m.end()
                continue

            # Inspect the quote-stripped text between previous match and this match
            between = text[cursor : m.start()]
            cursor = m.end()
            between_clean = QUOTED_SPAN_RE.sub(" <Q> ", between)

            # Check if a new Roman numeral section (e.g. "\nII. - ") started in `between`
            # Preserve `open_target` if II says "Pour l'application du I" and I only applied a single article!
            if re.search(r"\n\s*[IVX]+\s*[\.\-–]", between_clean):
                if open_target and open_status == "found" and re.search(r"Pour\s+l'application\s+du\s+I\b", between_clean, re.I):
                    active_target = open_target
                else:
                    active_target = None

            new_tgt, status = extract_target_heading(between_clean, cid, num, by_cid_num)
            direct_in_clause = False
            if status == "found":
                active_target = new_tgt
                # Direct if the heading is in the SAME clause (no ';' between heading and patch)
                last_clause = between_clean.split(";")[-1]
                dt, ds = extract_target_heading(last_clause, cid, num, by_cid_num)
                direct_in_clause = (ds == "found" and dt == new_tgt)
            elif status == "multi_or_other":
                active_target = None
            elif status == "self":
                active_target = norm_num(num)

            # Determine final target
            target_row = None
            mode = None
            if active_target and active_target != norm_num(num):
                target_row = by_cid_num.get((cid, active_target))
                if target_row is not None:
                    mode = "direct_heading" if direct_in_clause else "inherited_heading"
                    if direct_in_clause:
                        resolved_direct += 1
                    else:
                        resolved_inherited += 1
                else:
                    unresolved += 1
                    continue
            elif (active_target == norm_num(num)) or (
                active_target is None
                and not is_overseas_dispatch
                and open_status != "multi_or_other"
                and (is_same_article_scope(between_clean) or is_same_article_scope(opening_clean))
            ):
                mode = "self_article"
                resolved_self += 1
                # Strip quoted spans from self-article when checking its body
                body_no_quotes = norm_ws(QUOTED_SPAN_RE.sub(" ", text[: m.start()] + " " + text[m.end() :]))
                if old_norm not in body_no_quotes:
                    if loose_match(old_norm, body_no_quotes):
                        misses_trivial.append((art_id, num, old_norm))
                    else:
                        rec = {
                            "mode": mode,
                            "direct_heading": True,
                            "src_id": art_id, "src_cid": cid, "src_code": code_name, "src_num": num, "src_date": date_debut,
                            "target_id": art_id, "target_cid": cid, "target_code": code_name, "target_num": num, "target_date": date_debut,
                            "old_text": old_norm,
                            "case_only": old_norm.lower() in body_no_quotes.lower(),
                            "instruction": norm_ws(text[max(0, m.start() - 140) : min(len(text), m.end() + 80)]),
                        }
                        (misses_case_only if rec["case_only"] else misses_non_case).append(rec)
                continue
            else:
                unresolved += 1
                continue

            # Cross-article check against target_row
            t_id, t_cid, t_code, t_num, t_date, t_text = target_row
            hay = norm_ws(t_text)
            if old_norm not in hay:
                # Skip chained patch where an earlier instruction in the SAME source article introduced `old_norm`
                if old_norm in norm_ws(text[: m.start()]):
                    continue
                if loose_match(old_norm, hay):
                    misses_trivial.append((art_id, num, old_norm))
                    continue
                rec = {
                    "mode": mode,
                    "direct_heading": direct_in_clause,
                    "src_id": art_id, "src_cid": cid, "src_code": code_name, "src_num": num, "src_date": date_debut,
                    "target_id": t_id, "target_cid": t_cid, "target_code": t_code, "target_num": t_num, "target_date": t_date,
                    "old_text": old_norm,
                    "case_only": old_norm.lower() in hay.lower(),
                    "instruction": norm_ws(text[max(0, m.start() - 140) : min(len(text), m.end() + 80)]),
                }
                (misses_case_only if rec["case_only"] else misses_non_case).append(rec)

    print(f"\n=== TRACK A (v2): STRICT HEADING PATCH-APPLIES AUDIT ({time.time()-t0:.1f}s) ===")
    print(f"Total replacement/deletion instructions       : {total_patches:,}")
    print(f"  Resolved via direct clause heading          : {resolved_direct:,}")
    print(f"  Resolved via inherited heading (sub-bullet) : {resolved_inherited:,}")
    print(f"  Resolved to self article                    : {resolved_self:,}")
    print(f"  Unresolved (multi/other-code/repealed)      : {unresolved:,}")
    print(f"Trivial punctuation-edge diffs (excluded)     : {len(misses_trivial):,}")
    print(f"Case-only mismatches                          : {len(misses_case_only):,}")
    print(f"TRUE non-case text mismatches                 : {len(misses_non_case):,}")
    print("  By mode:", dict(collections.Counter(x["mode"] for x in misses_non_case)))

    OUT.write_text(
        json.dumps(
            {
                "stats": {
                    "total_patches": total_patches,
                    "resolved_direct": resolved_direct,
                    "resolved_inherited": resolved_inherited,
                    "resolved_self": resolved_self,
                    "unresolved": unresolved,
                    "trivial": len(misses_trivial),
                    "case_only": len(misses_case_only),
                    "non_case": len(misses_non_case),
                },
                "non_case_misses": misses_non_case,
                "case_only_misses": misses_case_only,
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
