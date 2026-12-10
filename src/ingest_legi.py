"""Stream DILA LEGI global tar.gz and ingest all active French Code articles into SQLite.

An article is active if it is in force on the archive's snapshot date:
`ETAT = VIGUEUR`, or `ETAT = ABROGE_DIFF` (in force now, repeal already
scheduled) with DATE_DEBUT <= snapshot < DATE_FIN. The second group holds
about 5,300 articles in the 8 November 2026 archive, including almost all of
the legislative part of the Code de procédure pénale, which is being recodified.
"""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import subprocess
import sys
import tarfile
import time
from lxml import etree

DB_PATH = "data/legi_codes.sqlite"
TAR_PATH = "data/legi_global.tar.gz"
# Date of the archive in TAR_PATH (Freemium_legi_global_20261108-140000.tar.gz).
SNAPSHOT_DATE = "2026-11-08"


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=OFF;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS articles (
            id TEXT PRIMARY KEY,
            code_cid TEXT,
            code_name TEXT,
            num TEXT,
            etat TEXT,
            date_debut TEXT,
            date_fin TEXT,
            has_table INTEGER,
            text_clean TEXT,
            html_raw TEXT,
            jorf_cids TEXT
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_code_name ON articles(code_name);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_etat ON articles(etat);")
    conn.commit()


def extract_clean_text(contenu_elem) -> tuple[str, str, int]:
    if contenu_elem is None:
        return "", "", 0
    raw_html = etree.tostring(contenu_elem, encoding="unicode", method="xml")
    has_table = 1 if "<table" in raw_html.lower() else 0

    # Replace block tags with newlines before extracting text
    parts: list[str] = []
    for node in contenu_elem.iter():
        tag = (node.tag or "").lower() if isinstance(node.tag, str) else ""
        if tag in ("p", "br", "tr", "div", "li"):
            parts.append("\n")
        if node.text:
            parts.append(node.text)
        if node.tail:
            parts.append(node.tail)

    text = "".join(parts)
    # Normalize whitespace within lines, keep paragraph breaks
    lines = [" ".join(line.split()) for line in text.splitlines()]
    clean = "\n".join(line for line in lines if line)
    return clean, raw_html, has_table


def in_force(etat: str, date_debut: str, date_fin: str, as_of: str) -> bool:
    if etat == "VIGUEUR":
        return True
    # In force today, with a repeal already scheduled for a later date.
    return etat == "ABROGE_DIFF" and date_debut <= as_of < date_fin


def parse_article_xml(xml_bytes: bytes, as_of: str = SNAPSHOT_DATE) -> tuple | None:
    try:
        root = etree.fromstring(xml_bytes)
    except Exception:
        return None

    etat = (root.findtext(".//META_ARTICLE/ETAT") or "").strip()
    date_debut = (root.findtext(".//META_ARTICLE/DATE_DEBUT") or "").strip()
    date_fin = (root.findtext(".//META_ARTICLE/DATE_FIN") or "").strip()
    if not in_force(etat, date_debut, date_fin, as_of):
        return None

    art_id = (root.findtext(".//META_COMMUN/ID") or "").strip()
    num = (root.findtext(".//META_ARTICLE/NUM") or "").strip()

    texte_elem = root.find(".//CONTEXTE/TEXTE")
    code_cid = texte_elem.get("cid", "") if texte_elem is not None else ""
    code_name = ""
    if texte_elem is not None:
        t_el = texte_elem.find("TITRE_TXT")
        if t_el is not None:
            code_name = (t_el.get("c_titre_court") or t_el.text or "").strip()

    contenu = root.find(".//BLOC_TEXTUEL/CONTENU")
    clean, raw_html, has_table = extract_clean_text(contenu)

    # Collect originating JORF text IDs for L0 provenance
    jorf_cids = set()
    for lien in root.findall(".//LIENS/LIEN"):
        cid = lien.get("cidtexte", "")
        if cid.startswith("JORFTEXT"):
            jorf_cids.add(cid)

    return (
        art_id,
        code_cid,
        code_name,
        num,
        etat,
        date_debut,
        date_fin,
        has_table,
        clean,
        raw_html if has_table else "",
        ",".join(sorted(jorf_cids)),
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Index the code articles in force in a LEGI archive.")
    ap.add_argument("--as-of", default=SNAPSHOT_DATE, help="snapshot date of the archive, YYYY-MM-DD")
    args = ap.parse_args()

    if not os.path.exists(TAR_PATH):
        print(f"Missing {TAR_PATH}", file=sys.stderr)
        sys.exit(1)

    t0 = time.time()
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    scanned = 0
    inserted = 0
    batch = []

    print(f"Streaming {TAR_PATH} via gzip -dc for active code articles (code_en_vigueur)...", flush=True)
    proc = subprocess.Popen(["gzip", "-dc", TAR_PATH], stdout=subprocess.PIPE)
    assert proc.stdout is not None
    with tarfile.open(fileobj=proc.stdout, mode="r|") as tf:
        for member in tf:
            if not member.isfile():
                continue
            name = member.name
            if "code_en_vigueur" not in name or "/ARTI/" not in name or not name.endswith(".xml"):
                continue
            scanned += 1
            f = tf.extractfile(member)
            if f is None:
                continue
            row = parse_article_xml(f.read(), args.as_of)
            if row is not None:
                batch.append(row)
                inserted += 1
                if len(batch) >= 5000:
                    conn.executemany(
                        "INSERT OR REPLACE INTO articles VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        batch,
                    )
                    conn.commit()
                    batch.clear()
                    elapsed = time.time() - t0
                    print(f"  scanned={scanned:,} active_inserted={inserted:,} ({elapsed:.1f}s)", flush=True)
    proc.wait()

    if batch:
        conn.executemany("INSERT OR REPLACE INTO articles VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
        conn.commit()

    elapsed = time.time() - t0
    print(f"Done in {elapsed:.1f}s! Scanned {scanned:,} code XMLs, inserted {inserted:,} articles in force on {args.as_of}.")
    for etat, cnt in conn.execute("SELECT etat, COUNT(*) FROM articles GROUP BY etat ORDER BY etat"):
        print(f"  {cnt:7,}  {etat}")

    # Print summary of top codes
    cur = conn.execute("SELECT code_name, COUNT(*) FROM articles GROUP BY code_name ORDER BY COUNT(*) DESC LIMIT 15")
    print("\nTop 15 codes in force:")
    for name, cnt in cur.fetchall():
        print(f"  {cnt:6,}  {name}")
    conn.close()


if __name__ == "__main__":
    main()
