"""Dangling references in French law, from the graph built by build_graph.py.

A reference is dangling when an article in force cites an article number that
no longer exists: no article with that number in that text is in force. (The
link ids in LEGI name one version of the cited article; legally the citation
"article L. 2325-5" means whatever L. 2325-5 is today, so we resolve by number.)

Each dangling reference is then sorted by what became of the cited article:
  moved       an article in force descends from it (CONCORDE / TRANSFERE links),
              so the reference is a renumbering a reader can follow;
  redirected  the repealing text says references to what it repealed now point
              at the corresponding new provisions (SUBSTITUTION);
  repealed    neither: the reference leads nowhere.
Only texts in the archive are searched for a substitution clause, and only the
repealing text itself, so `repealed` is an upper bound.
Citations whose own text marks them as deliberate ("dans sa rédaction
antérieure", "demeure applicable", ...) are flagged as such.

Also reported: regulatory articles (R., D.) whose every citation to the
legislative part of their own code leads nowhere ("basis gone"), and the texts
whose repeals left the most references behind.

    .venv/bin/python src/graph_checks.py
"""

from __future__ import annotations

import collections
import json
import re
import sqlite3
from pathlib import Path

GRAPH_PATH = "data/legi_graph.sqlite"
ARCHIVE_DATE = "2026-11-08"
OUT = Path("results/graph_findings.json")
DESCENT = ("CONCORDE", "TRANSFERE", "TRANSFERT")
# A recodifying text usually says that references to what it repealed now point
# at the corresponding new provisions. References it left behind are redirected.
SUBSTITUTION = re.compile(
    r"références? (faites )?(à|aux) (des |les )?(dispositions|articles).{0,120}?(abrogé|supprimé).{0,250}?"
    r"(sont |s'entendent )?(remplacées|comme)",
    re.I | re.S,
)

DELIBERATE = re.compile(
    r"rédaction (antérieure|en vigueur (avant|jusqu)|issue)|dans (sa|leur) rédaction|abrogé|ancien article|"
    r"applicable(s)? (avant|jusqu)|demeure(nt)? applicable|reste(nt)? applicable",
    re.I,
)


def norm_num(num: str) -> str:
    """'L. 123-4' and 'L123-4' compare equal; star marks (R*) are dropped."""
    return re.sub(r"[\s.*]", "", num or "").upper()


def _num_regex(num: str) -> re.Pattern | None:
    """Regex matching article number `num` at word/number boundaries (avoids 'L12' matching 'L123-4')."""
    raw = (num or "").strip()
    if not raw:
        return None
    # Split optional leading letter prefix (L, R, D, A, LO, etc.) + optional * + body
    m = re.match(r"^([A-Za-z]+)\*?\s*\.?\s*(.+)$", raw)
    if m:
        pat = re.escape(m.group(1)) + r"\*?\.?\s*" + re.escape(m.group(2))
    else:
        pat = re.escape(raw)
    # Allow flexible whitespace inside multi-word numbers like "39 decies B" or "L 123-4"
    pat = re.sub(r"\\\s+", r"\\s+", pat)
    return re.compile(r"(?<![A-Za-z0-9])" + pat + r"(?![0-9-])", re.I)


def mentions(text: str, num: str) -> bool:
    rx = _num_regex(num)
    return bool(rx and rx.search(text or ""))


def is_deliberate(text: str, num: str) -> bool:
    """Check DELIBERATE wording in a ±180-char window around each mention of `num` (not the whole article)."""
    rx = _num_regex(num)
    if not rx or not text:
        return False
    matches = list(rx.finditer(text))
    if not matches:
        return False
    # Considered deliberate only if EVERY mention of `num` sits near deliberate/historical phrasing
    for m in matches:
        lo = max(0, m.start() - 180)
        hi = min(len(text), m.end() + 180)
        if not DELIBERATE.search(text[lo:hi]):
            return False
    return True


def range_bound(text: str, num: str) -> bool:
    """True when the number only closes or opens a range ("articles L. 1 à L. 9"):
    the range still means something after one end is repealed."""
    m = re.match(r"^([A-Z]*)\**(.*)$", num or "")
    n = (re.escape(m.group(1)) + r"\*?\.?\s?" if m.group(1) else "") + re.escape(m.group(2))
    return bool(re.search(r"articles?[^;]{0,80}\bà\s+(l'article\s+)?" + n + r"(?![\d-])", text or "")
                or re.search(n + r"\s+à\s+(l'article\s+)?[A-Z]*\.?\s?\d", text or ""))


def citing_sens(conn) -> tuple[str, dict]:
    """Which `sens` means 'this article cites the target'? Measured on a sample, not assumed."""
    out = {}
    for sens in ("cible", "source"):
        rows = conn.execute(
            """SELECT n.text, l.dst_num FROM links l JOIN nodes n ON n.id = l.src_id
               WHERE l.typelien = 'CITATION' AND l.sens = ? AND n.in_force = 1 AND l.dst_num != ''
               ORDER BY random() LIMIT 2000""",
            (sens,),
        ).fetchall()
        out[sens] = {"sampled": len(rows), "target_number_in_text": sum(mentions(t, n) for t, n in rows)}
    best = max(out, key=lambda s: out[s]["target_number_in_text"] / max(1, out[s]["sampled"]))
    return best, out


def main() -> None:
    conn = sqlite3.connect(GRAPH_PATH)
    sens, direction = citing_sens(conn)
    print(f"Citing direction: sens={sens} "
          + ", ".join(f"{s}: {d['target_number_in_text']}/{d['sampled']}" for s, d in direction.items()))

    # Treat a number as in force if any non-"mort-né" version is marked in_force,
    # covers the archive date (2026-11-08), or comes back via a future VIGUEUR_DIFF version.
    in_force_nums = {
        (cid, norm_num(n))
        for cid, n in conn.execute(
            """SELECT text_cid, num FROM nodes
               WHERE in_force = 1
                  OR (etat != '' AND etat NOT LIKE '%MORT_NE%'
                      AND ((date_debut <= ? AND date_fin > ?) OR etat = 'VIGUEUR_DIFF'))""",
            (ARCHIVE_DATE, ARCHIVE_DATE),
        )
    }
    versions = collections.defaultdict(set)  # (text_cid, num) -> version ids
    last_end = collections.defaultdict(str)  # (text_cid, num) -> date the last version ended
    for i, cid, n, fin in conn.execute("SELECT id, text_cid, num, date_fin FROM nodes"):
        versions[(cid, norm_num(n))].add(i)
        last_end[(cid, norm_num(n))] = max(last_end[(cid, norm_num(n))], fin or "")
    alive = {i for (i,) in conn.execute("SELECT id FROM nodes WHERE alive = 1")}

    # Article (text_cid, num) -> ids of articles in force that descend from it.
    descends = collections.defaultdict(set)
    node_key = {i: k for k, ids in versions.items() for i in ids}
    for src, dst in conn.execute(
        f"SELECT src_id, dst_id FROM links WHERE sens = 'cible' AND typelien IN {DESCENT}"
    ):
        if src in alive and dst in node_key:
            descends[node_key[dst]].add(src)
    # What repealed it: the ABROGE link on the last version.
    repealed_by = {}
    for src, label in conn.execute("SELECT src_id, label FROM links WHERE typelien = 'ABROGE' AND sens = 'cible'"):
        if src in node_key:
            repealed_by[node_key[src]] = re.sub(r"\s*\(\w+\)$", "", label)

    redirecting = {t for t, x in conn.execute("SELECT text_title, text FROM nodes WHERE text LIKE '%référence%'")
                   if SUBSTITUTION.search(x or "")}

    rows = conn.execute(
        """SELECT s.id, s.kind, s.text_cid, s.text_title, s.num, s.text,
                  d.text_cid, d.text_title, d.num, d.etat, d.date_fin
           FROM links l JOIN nodes s ON s.id = l.src_id JOIN nodes d ON d.id = l.dst_id
           WHERE l.typelien = 'CITATION' AND l.sens = ? AND s.in_force = 1""",
        (sens,),
    )
    dangling, seen = [], set()
    for sid, kind, scid, stitle, snum, stext, dcid, dtitle, dnum, detat, dfin in rows:
        if not detat:
            continue  # drop empty LEGI placeholders (no etat, dates 2999-01-01)
        key = (dcid, norm_num(dnum))
        if key in in_force_nums or (sid, key) in seen:
            continue
        seen.add((sid, key))
        if not mentions(stext, dnum):
            continue  # the link is metadata only; the text does not name the number
        dangling.append({
            "src_id": sid,
            "src_kind": kind,
            "src_cid": scid,
            "src_text": stitle,
            "src_num": snum,
            "cited_cid": dcid,
            "cited_text": dtitle,
            "cited_num": dnum,
            "cited_end": last_end[key] or dfin,
            "fate": "moved" if descends.get(key)
            else "redirected" if repealed_by.get(key, "").split(" - art.")[0] in redirecting
            else "repealed",
            "repealed_by": repealed_by.get(key, ""),
            "deliberate": is_deliberate(stext, dnum),
            "range_bound": range_bound(stext, dnum),
        })

    live = [r for r in dangling if not r["deliberate"]]
    print(f"\nDangling references (text names a number with no article in force): {len(dangling):,}")
    print(f"  flagged deliberate by their own wording: {len(dangling) - len(live):,}")
    for kind in ("code", "tnc"):
        sub = [r for r in live if r["src_kind"] == kind]
        fate = collections.Counter(r["fate"] for r in sub)
        print(f"  from {kind:4} articles: {len(sub):6,}  (moved {fate['moved']:,}, "
              f"redirected by a clause {fate['redirected']:,}, repealed {fate['repealed']:,})")

    worst = [r for r in live if r["src_kind"] == "code" and r["fate"] == "repealed" and not r["range_bound"]]
    print(f"\nCode references to repealed articles, not a range end: {len(worst):,} "
          f"({sum(bool(r['repealed_by']) for r in worst):,} with a known repealing text)")
    print("\nCode references to repealed articles, by year of repeal:")
    years = collections.Counter(r["cited_end"][:4] for r in worst)
    for y in sorted(years)[-10:]:
        print(f"  {y}: {years[y]}")
    print("\nRepealing texts that left the most code references dangling:")
    for t, n in collections.Counter(r["repealed_by"] for r in worst if r["repealed_by"]).most_common(10):
        print(f"  {n:4}  {t}")

    # Regulatory articles whose basis in their own code's legislative part is gone.
    by_src = collections.defaultdict(list)
    for r in live:
        if r["src_kind"] == "code" and r["src_cid"] == r["cited_cid"]:
            by_src[(r["src_id"], r["src_text"], r["src_num"])].append(r)
    cites_L = collections.defaultdict(set)
    for sid, title, num, dnum in conn.execute(
        f"""SELECT s.id, s.text_title, s.num, l.dst_num FROM links l JOIN nodes s ON s.id = l.src_id
            WHERE l.typelien = 'CITATION' AND l.sens = '{sens}' AND s.in_force = 1 AND s.kind = 'code'"""
    ):
        if re.match(r"^(R|D)", norm_num(num)) and re.match(r"^L", norm_num(dnum)):
            cites_L[sid].add(norm_num(dnum))
    basis_gone = []
    for (sid, title, num), refs in by_src.items():
        L_refs = [r for r in refs if norm_num(r["cited_num"]).startswith("L") and r["fate"] == "repealed"]
        if re.match(r"^(R|D)", norm_num(num)) and L_refs and {norm_num(r["cited_num"]) for r in L_refs} >= cites_L[sid]:
            basis_gone.append({"code": title, "num": num, "id": sid, "cites": [r["cited_num"] for r in L_refs],
                               "repealed_by": sorted({r["repealed_by"] for r in L_refs})})
    print(f"\nRegulatory articles whose every cited L. article of their code is repealed: {len(basis_gone)}")

    OUT.write_text(json.dumps({"citing_sens": sens, "direction": direction, "dangling": dangling,
                               "basis_gone": basis_gone}, ensure_ascii=False, indent=1))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
