"""Regression test over the history of French law.

Runs the table check from `table_parser.py` on every recorded version of every
code article that contains a table, and reports the alarms that an edit
introduced: findings present in a version but not in the version it replaced.

    .venv/bin/python src/history_check.py            # the table check
    .venv/bin/python src/history_check.py --strict   # also test every integer boundary

The first run streams the LEGI archive once (about two minutes) and caches the
table-bearing versions in data/history_tables.pkl. Later runs take seconds.

On the 8 November 2026 archive: 9,737 versions of 3,171 articles, 6,566
replacements, two new alarms (R. 5216-1 and R. 5215-2-1 of the CGCT, both
from décret n° 2026-380), and 22 alarms present since the article was created.
The strict check also finds the exact-100,000 hole in the same decree, along
with 15 false alarms from tables it misreads.
"""

from __future__ import annotations

import argparse
import collections
import json
import pickle
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from lxml import etree
from lxml import html as lhtml

sys.path.insert(0, str(Path(__file__).parent))
from table_parser import check_article_tables, parse_cell_interval  # noqa: E402

ARCHIVE = Path("data/legi_global.tar.gz")
CACHE = Path("data/history_tables.pkl")
OUT = Path("results/history_check.json")

# (code_cid, code_name, num, date_debut, date_fin, etat, article_id, html)
Version = tuple[str, str, str, str, str, str, str, str]


def extract(archive: Path) -> list[Version]:
    """Every version of every code article whose text contains a table."""
    proc = subprocess.Popen(["gzip", "-dc", str(archive)], stdout=subprocess.PIPE)
    out: list[Version] = []
    with tarfile.open(fileobj=proc.stdout, mode="r|") as tf:
        for m in tf:
            if (
                not m.isfile()
                or "code_en_vigueur" not in m.name
                or "/ARTI/" not in m.name
                or not m.name.endswith(".xml")
            ):
                continue
            raw = tf.extractfile(m).read()
            if b"<table" not in raw.lower():
                continue
            root = etree.fromstring(raw)
            text = root.find(".//CONTEXTE/TEXTE")
            content = root.find(".//BLOC_TEXTUEL/CONTENU")
            if text is None or content is None:
                continue
            title = text.find("TITRE_TXT")
            name = (title.get("c_titre_court") or title.text or "") if title is not None else ""
            get = lambda p: (root.findtext(p) or "").strip()  # noqa: E731
            out.append(
                (
                    text.get("cid", ""),
                    name,
                    get(".//META_ARTICLE/NUM"),
                    get(".//META_ARTICLE/DATE_DEBUT"),
                    get(".//META_ARTICLE/DATE_FIN"),
                    get(".//META_ARTICLE/ETAT"),
                    get(".//META_COMMUN/ID"),
                    etree.tostring(content, encoding="unicode", method="xml"),
                )
            )
    return out


def histories(rows: list[Version]) -> dict[tuple[str, str], list[Version]]:
    """Versions grouped by article (code, number), oldest first."""
    by_article: dict[tuple[str, str], list[Version]] = collections.defaultdict(list)
    for r in rows:
        by_article[(r[0], r[2])].append(r)
    for versions in by_article.values():
        versions.sort(key=lambda r: (r[3], r[4]))
    return by_article


def finding_keys(r: Version) -> dict:
    """The table check's findings for one version, keyed so they compare across versions."""
    keys = {}
    for f in check_article_tables(r[6], r[1], r[2], r[7]):
        if f.kind == "table_gap":
            key = (f.kind, str((f.details["row_a"], f.details["row_b"])))
        else:
            key = (f.kind, f.details.get("gap_value", f.details.get("overlap_value", 0)))
        keys[key] = f
    return keys


def table_check(by_article) -> dict:
    versions = replacements = 0
    new, born = [], []
    for article in by_article.values():
        prev = None
        for r in article:
            found = finding_keys(r)
            versions += 1
            if prev is None:
                born += [dict(code=r[1], num=r[2], since=r[3], id=r[6], span=found[k].span) for k in found]
            else:
                replacements += 1
                new += [
                    dict(code=r[1], num=r[2], since=r[3], id=r[6], span=found[k].span)
                    for k in found
                    if k not in prev
                ]
            prev = found
    return dict(versions=versions, articles=len(by_article), replacements=replacements, new=new, born=born)


def bracket_columns(raw: str):
    """Columns of readable brackets in each table of an article."""
    out = []
    for table in lhtml.fromstring(raw).xpath(".//table"):
        grid = [[" ".join(" ".join(c.itertext()).split()) for c in tr.xpath("./th|./td")] for tr in table.xpath(".//tr")]
        grid = [row for row in grid if row]
        if len(grid) < 3:
            continue
        for ci in range(min(max(map(len, grid)), 4)):
            iv = [parse_cell_interval(row[ci], i, []) for i, row in enumerate(grid[1:], 1) if ci < len(row)]
            iv = [x for x in iv if x]
            if len(iv) >= 2:
                out.append(iv)
    return out


def integer_holes(iv) -> set:
    """Integers between two consecutive rows that no row of the column covers."""
    ops = {"<": lambda x, v: x < v, "<=": lambda x, v: x <= v, ">": lambda x, v: x > v, ">=": lambda x, v: x >= v}
    covered = lambda x, b: all(ops[o](x, v) for o, v in b)  # noqa: E731
    holes = set()
    for a, b in zip(iv, iv[1:]):
        hi = [(o, v) for o, v in a.bounds if o in ("<", "<=")]
        lo = [(o, v) for o, v in b.bounds if o in (">", ">=")]
        if not hi or not lo or hi[0][1] > lo[0][1]:
            continue
        start = hi[0][1] + (hi[0][0] == "<=")
        end = lo[0][1] - (lo[0][0] == ">=")
        for x in {start, end}:
            if start <= x <= end and not any(covered(x, i.bounds) for i in iv):
                holes.add((a.raw_text, b.raw_text))
                break
    return holes


def strict_check(by_article) -> dict:
    cells = lambda raw: ["|".join(" ".join(" ".join(c.itertext()).split()) for c in t.xpath(".//td|.//th")) for t in lhtml.fromstring(raw).xpath(".//table")]  # noqa: E731
    replacements = changed = readable = readable_changed = 0
    new = []
    for article in by_article.values():
        prev = None
        for r in article:
            cols = bracket_columns(r[7])
            holes = set().union(*[integer_holes(c) for c in cols]) if cols else set()
            text = cells(r[7])
            if prev:
                replacements += 1
                differs = text != prev[2]
                both = bool(cols) and bool(prev[0])
                changed += differs
                readable += both
                readable_changed += both and differs
                new += [dict(code=r[1], num=r[2], since=r[3], id=r[6], rows=list(h)) for h in holes - prev[1]]
            prev = (cols, holes, text)
    return dict(
        replacements=replacements,
        table_changed=changed,
        readable_both_sides=readable,
        readable_and_changed=readable_changed,
        new=new,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--strict", action="store_true", help="also test every integer boundary between rows")
    args = ap.parse_args()

    if CACHE.exists():
        rows = pickle.loads(CACHE.read_bytes())
    else:
        print(f"Extracting table-bearing versions from {ARCHIVE} …", file=sys.stderr)
        rows = extract(ARCHIVE)
        CACHE.write_bytes(pickle.dumps(rows))
    by_article = histories(rows)

    t0 = time.time()
    result = dict(table_check=table_check(by_article))
    if args.strict:
        result["strict"] = strict_check(by_article)
    elapsed = time.time() - t0

    tc = result["table_check"]
    print(
        f"{tc['versions']:,} versions of {tc['articles']:,} articles, {tc['replacements']:,} replacements: "
        f"{len(tc['new'])} new alarms, {len(tc['born'])} present since creation ({elapsed:.1f}s)"
    )
    for n in sorted(tc["new"], key=lambda n: n["since"]):
        print(f"  new  {n['since']}  {n['code']} {n['num']}  {n['span']}")
    if args.strict:
        st = result["strict"]
        print(
            f"strict: {st['readable_both_sides']:,} replacements readable on both sides "
            f"({st['readable_and_changed']:,} changed the table), {len(st['new'])} new integer holes"
        )
        for n in sorted(st["new"], key=lambda n: n["since"]):
            print(f"  hole {n['since']}  {n['code']} {n['num']}  {n['rows'][0]!r} → {n['rows'][1]!r}")

    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print(f"Wrote {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
