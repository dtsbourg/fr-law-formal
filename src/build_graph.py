"""Build the reference graph of French law from the LEGI archive.

Streams every article version in data/legi_global.tar.gz (codes and uncodified
laws and decrees, in force or not) and writes data/legi_graph.sqlite:

  nodes  one row per article version: its text, number, status and dates, and
         whether *any* version of the same article is in force on the snapshot
         date (`alive`). Text is kept only for versions in force.
  links  every <LIEN> of every version in force (citations, creations,
         modifications, repeals, transfers, codifications), and for the other
         versions only the links that record their fate (FATE).

A LEGIARTI id names one version of an article, and citations often point at an
older version. A citation is stale only when no version of the cited article is
in force, which is what `alive` records.

    .venv/bin/python src/build_graph.py      # about ten minutes
"""

from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).parent))
from ingest_legi import SNAPSHOT_DATE, TAR_PATH, extract_clean_text, in_force  # noqa: E402

GRAPH_PATH = "data/legi_graph.sqlite"
# Link types that record what became of an article: repealed by, moved to, replaced by.
FATE = {"ABROGATION", "ABROGE", "TRANSFERT", "TRANSFERE", "CONCORDANCE", "CONCORDE", "CODIFICATION",
        "PEREMPTION", "PERIME", "ANNULATION", "ANNULE", "DISJONCTION", "DISJOINT"}


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=OFF;
        DROP TABLE IF EXISTS nodes;
        DROP TABLE IF EXISTS links;
        CREATE TABLE nodes (
            id TEXT PRIMARY KEY,
            kind TEXT,          -- code | tnc (uncodified law or decree)
            text_cid TEXT,      -- JORFTEXT or LEGITEXT of the containing text
            text_title TEXT,
            text_nature TEXT,   -- CODE, LOI, DECRET, ORDONNANCE, ARRETE, ...
            num TEXT,
            etat TEXT,
            date_debut TEXT,
            date_fin TEXT,
            in_force INTEGER,   -- this version is in force on the snapshot date
            alive INTEGER,      -- some version of this article is in force
            current_id TEXT,    -- the version in force, if any
            section_id TEXT,    -- innermost LEGISCTA section
            section_title TEXT,
            text TEXT           -- only for versions in force
        );
        CREATE TABLE links (
            src_id TEXT,
            typelien TEXT,
            sens TEXT,
            dst_id TEXT,
            dst_cidtexte TEXT,
            dst_nature TEXT,
            dst_num TEXT,
            dst_date TEXT,
            label TEXT
        );
        """
    )


def parse(xml: bytes, as_of: str):
    try:
        root = etree.fromstring(xml)
    except Exception:
        return None
    art_id = (root.findtext("META/META_COMMUN/ID") or "").strip()
    ma = root.find("META/META_SPEC/META_ARTICLE")
    if not art_id or ma is None:
        return None
    etat = (ma.findtext("ETAT") or "").strip()
    debut = (ma.findtext("DATE_DEBUT") or "").strip()
    fin = (ma.findtext("DATE_FIN") or "").strip()
    num = (ma.findtext("NUM") or "").strip()
    live = in_force(etat, debut, fin, as_of)

    texte = root.find("CONTEXTE/TEXTE")
    text_cid = nature = title = ""
    section_id = section_title = ""
    if texte is not None:
        text_cid = texte.get("cid", "")
        nature = texte.get("nature", "")
        titles = texte.findall("TITRE_TXT")
        if titles:
            title = (titles[-1].get("c_titre_court") or titles[-1].text or "").strip()
        tms = texte.findall(".//TITRE_TM")
        if tms:
            section_id = tms[-1].get("id", "")
            section_title = " ".join((tms[-1].text or "").split())

    alive, current = 0, ""
    for la in root.iter("LIEN_ART"):
        if in_force(la.get("etat", ""), la.get("debut", ""), la.get("fin", ""), as_of):
            alive, current = 1, la.get("id", "")
    if live:
        alive, current = 1, art_id

    text = extract_clean_text(root.find("BLOC_TEXTUEL/CONTENU"))[0] if live else ""
    node = (art_id, "", text_cid, title, nature, num, etat, debut, fin, int(live), alive, current,
            section_id, section_title, text)

    links = []
    for l in root.iter("LIEN"):
        # Versions in force keep every link; the others keep only what happened to them.
        if live or l.get("typelien", "") in FATE:
            links.append((art_id, l.get("typelien", ""), l.get("sens", ""), l.get("id", ""), l.get("cidtexte", ""),
                          l.get("naturetexte", ""), l.get("num", ""), l.get("datesignatexte", ""),
                          " ".join((l.text or "").split())))
    return node, links


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--as-of", default=SNAPSHOT_DATE)
    args = ap.parse_args()

    t0 = time.time()
    conn = sqlite3.connect(GRAPH_PATH)
    init_db(conn)
    nodes, links = [], []
    n_files = 0

    def flush() -> None:
        conn.executemany("INSERT OR REPLACE INTO nodes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", nodes)
        conn.executemany("INSERT INTO links VALUES (?,?,?,?,?,?,?,?,?)", links)
        conn.commit()
        nodes.clear()
        links.clear()

    proc = subprocess.Popen(["gzip", "-dc", TAR_PATH], stdout=subprocess.PIPE)
    assert proc.stdout is not None
    with tarfile.open(fileobj=proc.stdout, mode="r|") as tf:
        for m in tf:
            if not m.isfile() or "/ARTI/" not in m.name or not m.name.endswith(".xml"):
                continue
            parts = m.name.split("/")
            kind = "code" if parts[3].startswith("code_") else "tnc" if parts[3].startswith("TNC_") else ""
            if not kind:
                continue
            f = tf.extractfile(m)
            parsed = parse(f.read(), args.as_of) if f else None
            if parsed is None:
                continue
            node, ls = parsed
            nodes.append((node[0], kind) + node[2:])
            links.extend(ls)
            n_files += 1
            if len(nodes) >= 20000:
                flush()
                print(f"  {n_files:,} versions ({time.time() - t0:.0f}s)", flush=True)
    proc.wait()
    flush()

    conn.executescript(
        """
        CREATE INDEX idx_links_src ON links(src_id);
        CREATE INDEX idx_links_dst ON links(dst_id);
        CREATE INDEX idx_links_type ON links(typelien, sens);
        CREATE INDEX idx_nodes_text ON nodes(text_cid, num);
        CREATE INDEX idx_nodes_force ON nodes(in_force);
        """
    )
    print(f"Done in {time.time() - t0:.0f}s: {n_files:,} versions.")
    for row in conn.execute("SELECT kind, SUM(in_force), COUNT(*) FROM nodes GROUP BY kind"):
        print(f"  {row[0]}: {row[1]:,} in force of {row[2]:,} versions")
    print(f"  links: {conn.execute('SELECT COUNT(*) FROM links').fetchone()[0]:,}")
    conn.close()


if __name__ == "__main__":
    main()
