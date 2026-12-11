"""Second pass (v2.3) over results/patch_findings.json:
Checks every failing patch instruction against ALL historical versions of its target article,
parses all 1,331 overseas "compteur Lifou" HTML version tables (`html_raw` in legi_codes.sqlite)
including blank default-version cells and multi-territory cells, parses non-table title-level
freeze sentences, scopes inline freeze dates to the articles named in their own sentence, and
resolves territories from clause text -> article text -> full LEGI section path.

Classifications:
  trivial               differs only by ligature/hyphen/inner-quote/edge punctuation
  frozen_ok             a freeze applies to this target+territory, and old_text IS in the frozen version
  frozen_rot            a freeze applies, old_text was in an earlier version, but already gone before freeze_date
  frozen_never          a freeze applies, and old_text is in NO version of the target
  frozen_unparsed       freeze wording applies to this target, but no parseable date was extracted
  past_only             no freeze applies (identité législative / automatic); old_text was in an earlier version
  past_only_speciality  no freeze declared in a spécialité législative territory (NC, PF, WF, TAAF); undetermined
  never                 no freeze applies; old_text is in NO version of the target at all
"""

from __future__ import annotations

import collections
import datetime
import json
import re
import sqlite3
import subprocess
import sys
import tarfile
from pathlib import Path
from lxml import etree, html as lxml_html

sys.path.insert(0, str(Path(__file__).parent))
from ingest_legi import TAR_PATH, extract_clean_text  # noqa: E402
from patch_checks import QUOTED_SPAN_RE, norm_num, norm_trivial, norm_ws  # noqa: E402

GRAPH_PATH = "data/legi_graph.sqlite"
CODES_DB = "data/legi_codes.sqlite"
IN = Path("results/patch_findings.json")
CACHE = Path("data/patch_target_versions.json")
SEC_CACHE = Path("data/patch_src_sections.json")
OUT = Path("results/patch_history.json")

MONTHS = {m: i + 1 for i, m in enumerate(
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split())}
MONTH_ALT = "|".join(MONTHS)
FREEZE = re.compile(r"(?:dans\s+(?:sa|leur)\s+rédaction|rédaction)\s+(?:résultant|issue)\s+d[eu']\s*(?P<what>[^;\n]{0,180})", re.I)
DATE_RE = re.compile(rf"(?:du\s+)?(?P<d>1\s*er|\d{{1,2}})\s+(?P<m>{MONTH_ALT})\s+(?P<y>\d{{4}})", re.I)
REF_RE = re.compile(r"(?P<a>(?:LO|L|R|D|A)\*?\.?\s?\d+(?:-\d+)*)(?:\s+(?:à|au)\s+(?P<b>(?:LO|L|R|D|A)\*?\.?\s?\d+(?:-\d+)*))?")

TERRITORIES = [
    ("nouvelle_caledonie", re.compile(r"Nouvelle-Calédonie", re.I)),
    ("polynesie", re.compile(r"Polynésie\s+française", re.I)),
    ("wallis", re.compile(r"Wallis[\s\-]+et[\s\-]+Futuna|îles\s+Wallis", re.I)),
    ("mayotte", re.compile(r"\bMayotte\b", re.I)),
    ("spm", re.compile(r"Saint-Pierre-et-Miquelon", re.I)),
    ("st_barthelemy", re.compile(r"Saint-Barthélemy", re.I)),
    ("st_martin", re.compile(r"Saint-Martin", re.I)),
    ("taaf", re.compile(r"Terres\s+australes", re.I)),
    ("guadeloupe", re.compile(r"\bGuadeloupe\b", re.I)),
    ("guyane", re.compile(r"\bGuyane\b", re.I)),
    ("martinique", re.compile(r"\bMartinique\b", re.I)),
    ("reunion", re.compile(r"\bLa\s+Réunion\b", re.I)),
]


IDENTITE_TERRITORIES = {
    "guadeloupe", "guyane", "martinique", "reunion",
    "mayotte", "st_barthelemy", "st_martin", "spm",
}
SPECIALITY_TERRITORIES = {"nouvelle_caledonie", "polynesie", "wallis", "taaf"}

ROMAN_VAL = {"I": 1, "IER": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9}
TITLE_FREEZE_RE = re.compile(r"\b(?:le\s+titre|au\s+titre)\s+(Ier|I|II|III|IV|V|VI|VII|VIII|IX)\b(?!\s*:)", re.I)


def classify_regime(terrs: set[str]) -> str:
    has_id = bool(terrs & IDENTITE_TERRITORIES)
    has_sp = bool(terrs & SPECIALITY_TERRITORIES)
    if has_id and has_sp:
        return "mixed"
    if has_sp:
        return "specialite"
    if has_id:
        return "identite"
    return "unnamed"


def detect_territories(text: str) -> set[str]:
    return {name for name, rx in TERRITORIES if rx.search(text or "")}


def detect_territories_from_path(sec_path: str) -> set[str]:
    """Walk LEGI section path from innermost to outermost and return the first segment naming a territory.
    Avoids inheriting all 5 territories from a broad 'Livre VIII' parent when 'Titre IV' narrows it."""
    if not sec_path:
        return set()
    for seg in reversed(sec_path.split(" > ")):
        ts = detect_territories(seg)
        if ts:
            return ts
    return set()


def num_key(n: str):
    n = norm_num(n)
    m = re.match(r"^([A-Z]+)(\d+(?:-\d+)*)([A-Z]*)$", n)
    if not m:
        return None
    return m.group(1), tuple(int(x) for x in m.group(2).split("-")), m.group(3)


def parse_fr_date(text: str) -> str | None:
    # Return the LATEST valid French date mentioned in `text` (handles "modifiée par la loi du ...")
    found = []
    for m in DATE_RE.finditer(text or ""):
        d_raw = re.sub(r"\s+", "", m.group("d").lower())
        d = 1 if d_raw == "1er" else int(d_raw)
        mo = MONTHS[m.group("m").lower()]
        y = int(m.group("y"))
        if 1950 <= y <= 2030 and 1 <= d <= 31:
            found.append(f"{y:04d}-{mo:02d}-{d:02d}")
    return max(found) if found else None


def add_months(iso_date: str, months: int) -> str:
    y, m, d = (int(x) for x in iso_date.split("-"))
    total = y * 12 + (m - 1) + months
    ny, nm = divmod(total, 12)
    nm += 1
    nd = min(d, 28)
    return f"{ny:04d}-{nm:02d}-{nd:02d}"


def build_lifou_table_index(codes_conn: sqlite3.Connection) -> dict[str, list[tuple[set[str], list, str]]]:
    """Parse all overseas 'compteur Lifou' HTML tables from legi_codes.sqlite.
    Returns: code_cid -> list of (territories_set, [(key_a, key_b_or_None), ...], freeze_date_iso).
    """
    rows = codes_conn.execute(
        """SELECT code_cid, num, text_clean, html_raw FROM articles
           WHERE has_table = 1 AND (
             text_clean LIKE '%colonne de droite%'
             OR text_clean LIKE '%rédaction indiquée%'
             OR text_clean LIKE '%rédaction résultant%'
             OR text_clean LIKE '%rédaction en vigueur%'
           )"""
    ).fetchall()

    index: dict[str, list] = collections.defaultdict(list)
    n_rows_parsed = 0

    for cid, num, txt, raw_html in rows:
        terrs = detect_territories(txt[:600])
        # Extract default freeze date from opening sentence ("...dans leur rédaction résultant de ..., sauf mention contraire dans le tableau")
        default_fdate = None
        fm0 = FREEZE.search(txt[:600])
        if fm0:
            default_fdate = parse_fr_date(fm0.group("what"))
        try:
            doc = lxml_html.fromstring(raw_html)
        except Exception:
            continue
        for tr in doc.xpath(".//table//tr"):
            cells = [" ".join(c.itertext()).strip() for c in tr.xpath("./td|./th")]
            if len(cells) < 2:
                continue
            left, right = cells[0], cells[-1]
            # Parse article numbers / ranges from left column
            ranges = []
            for r in REF_RE.finditer(left):
                ka = num_key(r.group("a"))
                kb = num_key(r.group("b")) if r.group("b") else None
                if ka:
                    ranges.append((ka, kb))
            if not ranges:
                continue

            # Handle multi-territory cells (e.g. "Ordonnance ... en Polynésie française \n Loi ... en Nouvelle-Calédonie")
            sublines = [ln.strip() for ln in re.split(r"[\n;]+", right) if ln.strip()]
            has_terr_split = len(sublines) >= 2 and any(detect_territories(ln) for ln in sublines)
            if has_terr_split:
                for ln in sublines:
                    fd = parse_fr_date(ln)
                    if not fd:
                        continue
                    lt = detect_territories(ln) or terrs
                    index[cid].append((norm_num(num), lt, ranges, fd))
                    n_rows_parsed += 1
            else:
                # Parse freeze date from right column, or inherit table's opening default when right cell is blank
                fdate = parse_fr_date(right)
                if not fdate and default_fdate and not right.strip():
                    fdate = default_fdate
                if not fdate:
                    continue
                index[cid].append((norm_num(num), terrs, ranges, fdate))
                n_rows_parsed += 1

    print(f"Parsed {n_rows_parsed:,} Lifou version-table rows across {len(rows):,} table articles ({len(index)} codes)")
    return index


def same_overseas_chapter(src_num: str, tbl_num: str) -> bool:
    """True if src_num and tbl_num belong to the same overseas title/chapter (e.g. L935-10 & L930-1, R594-3 & R594-2)."""
    s = norm_num(src_num)
    t = norm_num(tbl_num)
    if s == t:
        return True
    ms = re.match(r"^([A-Z]+)(\d+)", s)
    mt = re.match(r"^([A-Z]+)(\d+)", t)
    if not (ms and mt) or ms.group(1) != mt.group(1):
        return False
    ds, dt = ms.group(2), mt.group(2)
    # Exact 3-digit chapter match (e.g. R594-* & R594-*) OR same 2-digit overseas title when table ends in 0 (L930-1 -> L935-10)
    if len(ds) >= 3 and len(dt) >= 3 and ds[:3] == dt[:3]:
        return True
    if len(ds) >= 3 and len(dt) >= 3 and ds[:2] == dt[:2] and dt[2] == "0":
        return True
    return False


def build_title_freeze_index(codes_conn: sqlite3.Connection) -> dict[str, list[tuple[str, set[str], int, int, str]]]:
    """Parse non-table overseas extension articles that freeze whole titles (e.g., CSI L. 346-1 freezing
    'Le titre Ier' at loi n° 2026-725 du 3 août 2026). Returns cid -> [(art_num, terrs, book_digit, title_digit, fdate)]."""
    rows = codes_conn.execute(
        """SELECT code_cid, num, text_clean FROM articles
           WHERE has_table = 0 AND text_clean LIKE '%rédaction résultant%'"""
    ).fetchall()
    idx: dict[str, list] = collections.defaultdict(list)
    for cid, num, txt in rows:
        if not txt:
            continue
        fm = FREEZE.search(txt[:500])
        if not fm:
            continue
        fdate = parse_fr_date(fm.group("what"))
        if not fdate:
            continue
        terrs = detect_territories(txt[:500])
        mnum = re.match(r"^[A-Z]+\*?(\d)", norm_num(num))
        if not mnum:
            continue
        book_d = int(mnum.group(1))
        for tm in TITLE_FREEZE_RE.finditer(txt):
            td = ROMAN_VAL.get(tm.group(1).upper())
            if td:
                idx[cid].append((norm_num(num), terrs, book_d, td, fdate))
    return idx


def split_sentences(text: str) -> list[str]:
    """Split French legislative text into sentences without breaking on 'L. 123-4', 'Art. 1', or 'I.'."""
    if not text:
        return []
    out = []
    for para in text.split("\n"):
        para = para.strip()
        if not para:
            continue
        # Split on sentence-ending '.' followed by space + uppercase, NOT preceded by short code prefix/Roman/digit
        parts = re.split(r"(?<![A-Z\d])\.\s+(?=[A-ZÉÈÊÀÂÎÔÙ])", para)
        out.extend(p.strip() for p in parts if p.strip())
    return out


PART_HDR_RE = re.compile(
    r"(?:^|\n)\s*(?:I|II|III|IV|V|VI|VII|VIII|IX|X)(?:\s+(?:bis|ter|quater))?\s*[\.\-–—‒]",
)


def extract_clause_part(src_text: str, instruction: str, old_text: str) -> str | None:
    """Return the numbered top-level part (I, II, III, ...) of `src_text` that contains this clause, if any."""
    if not src_text:
        return None
    hdrs = list(PART_HDR_RE.finditer(src_text))
    if len(hdrs) < 2:
        return None
    # Locate the clause inside src_text using normalized whitespace search for old_text or instruction snippet
    pos = src_text.find(old_text) if old_text else -1
    if pos == -1 and old_text:
        # Try loose whitespace match on first 30 chars of old_text
        pat = r"\s+".join(re.escape(w) for w in old_text.split()[:6])
        m = re.search(pat, src_text) if pat else None
        if m:
            pos = m.start()
    if pos == -1:
        return None
    for i, h in enumerate(hdrs):
        start = h.start()
        end = hdrs[i + 1].start() if i + 1 < len(hdrs) else len(src_text)
        if start <= pos < end:
            return src_text[start:end].strip()
    return None


def sentence_covers_target(sent: str, tk, require_explicit: bool = False) -> tuple[bool, bool]:
    """Check whether a freeze sentence applies to target `tk`.
    Returns (covers_target, is_table_intro)."""
    is_tbl = bool(re.search(r"tableau|colonne\s+de\s+(?:droite|gauche)", sent, re.I))
    if is_tbl:
        return False, True
    fm = FREEZE.search(sent)
    subj = sent[: fm.start()] if fm else sent
    # Strip quoted spans and "à l'exception/exclusion de ..." clauses from subject so excluded articles aren't treated as the sole target
    subj = QUOTED_SPAN_RE.sub(" ", subj)
    subj = re.sub(r",?\s*à\s+l'(?:exception|exclusion)\s+[^,;.]*", " ", subj, flags=re.I)
    ranges = []
    for r in REF_RE.finditer(subj):
        ka = num_key(r.group("a"))
        kb = num_key(r.group("b")) if r.group("b") else None
        if ka:
            ranges.append((ka, kb))
    if ranges:
        # Sentence names specific articles/ranges: ONLY applies if `tk` is among them!
        if not tk:
            return False, False
        hit = any(
            ka == tk or (kb and ka[0] == kb[0] == tk[0] and (ka[1], ka[2]) <= (tk[1], tk[2]) <= (kb[1], kb[2]))
            for ka, kb in ranges
        )
        return hit, False
    if require_explicit:
        return False, False
    # Sentence names NO specific articles (e.g. "Les dispositions du présent livre sont applicables dans leur rédaction résultant de ...")
    return True, False


def lookup_freeze_dates(
    lifou_idx: dict,
    title_idx: dict,
    cid: str,
    src_num: str,
    target_num: str,
    src_text: str,
    src_terrs: set[str],
    clause_part: str | None = None,
) -> list[str]:
    """Find exact freeze date(s) for `(cid, target_num)` from:
    0) the opening sentence of the clause's own numbered part (I, II, III...) if it declares a version (wins over other parts),
    1) sentence-scoped inline wording in `src_text`,
    2) Lifou HTML tables (splitting multi-territory cells), or
    3) non-table title-level freeze articles."""
    tk = num_key(target_num)
    dates: list[str] = []

    # 0) If the clause's own numbered part (I, II, III...) declares a version in its opening sentence,
    #    that date wins over freeze dates declared in other numbered parts of the same article.
    if clause_part:
        part_sents = split_sentences(clause_part)
        if part_sents:
            open_sent = part_sents[0]
            fm = FREEZE.search(open_sent)
            if fm:
                fd = parse_fr_date(fm.group("what"))
                is_tbl = bool(re.search(r"tableau|colonne\s+de\s+(?:droite|gauche)", open_sent, re.I))
                if fd and not is_tbl:
                    covers, _ = sentence_covers_target(open_sent, tk)
                    # Also covers if the opening sentence introduces the part's own adaptations ("sous réserve des adaptations suivantes")
                    # or applies a whole chapter/title/book alongside an individual article.
                    introduces_part = bool(
                        re.search(r"sous\s+réserve\s+des\s+adaptations\s+suivantes", open_sent, re.I)
                        or re.search(r"\b(?:chapitre|titre|livre|section)\b", open_sent[: fm.start()], re.I)
                    )
                    if covers or introduces_part:
                        return [fd]

    # 1) Sentence-scoped inline freeze in `src_text`: ONLY attach a date if the SAME sentence
    #    declares that freeze for `target_num` (or generally without naming specific articles).
    for sent in split_sentences(src_text):
        fm = FREEZE.search(sent)
        if not fm:
            continue
        fd = parse_fr_date(fm.group("what"))
        if not fd:
            continue
        covers, is_tbl = sentence_covers_target(sent, tk)
        if not covers or is_tbl:
            continue
        sent_terrs = detect_territories(sent)
        if src_terrs and sent_terrs and not (src_terrs & sent_terrs):
            continue
        dates.append(fd)

    # 2) Lifou HTML tables in the same code: match by territory OR (when unnamed) same overseas chapter!
    if tk and cid in lifou_idx:
        terr_matches = []
        chap_matches = []
        for t_num, t_terrs, ranges, fdate in lifou_idx[cid]:
            hit = False
            for ka, kb in ranges:
                if ka == tk or (kb and ka[0] == kb[0] == tk[0] and (ka[1], ka[2]) <= (tk[1], tk[2]) <= (kb[1], kb[2])):
                    hit = True
                    break
            if hit:
                if src_terrs and (t_terrs & src_terrs):
                    terr_matches.append(fdate)
                elif not src_terrs and same_overseas_chapter(src_num, t_num):
                    chap_matches.append(fdate)
        if src_terrs:
            dates.extend(terr_matches)
        else:
            dates.extend(chap_matches)

    # 3) Non-table title-level freeze articles (e.g. CSI L. 346-1 freezing "Le titre Ier" for L. 31x-*)
    if not dates and tk and cid in title_idx:
        t_first = str(tk[1][0])
        if len(t_first) >= 3:
            t_book, t_title = int(t_first[0]), int(t_first[1])
            for a_num, a_terrs, book_d, title_d, fdate in title_idx[cid]:
                if book_d == t_book and title_d == t_title:
                    if (src_terrs and (a_terrs & src_terrs)) or (not src_terrs and same_overseas_chapter(src_num, a_num)):
                        dates.append(fdate)

    return sorted(set(dates))


def collect_missing_src_sections(misses, existing: dict) -> dict:
    """Stream LEGI archive ONLY for source articles whose full <CONTEXTE> section path isn't cached yet."""
    needed = {m["src_id"] for m in misses} - set(existing.keys())
    if not needed:
        return existing
    print(f"Streaming LEGI archive for {len(needed):,} source article section paths...", flush=True)
    out = dict(existing)
    proc = subprocess.Popen(["gzip", "-dc", TAR_PATH], stdout=subprocess.PIPE)
    with tarfile.open(fileobj=proc.stdout, mode="r|") as tf:
        for m in tf:
            if "/ARTI/" not in m.name or not m.name.endswith(".xml"):
                continue
            aid = Path(m.name).stem
            if aid not in needed:
                continue
            root = etree.fromstring(tf.extractfile(m).read())
            titles = [t.strip() for t in root.xpath(".//CONTEXTE//TITRE_TM/text()") if t and t.strip()]
            out[aid] = " > ".join(titles)
    proc.wait()
    return out


def collect_missing_versions(conn, misses, existing: dict) -> dict:
    """Stream LEGI archive ONLY for target articles not yet in `existing` cache."""
    have_keys = {tuple(v["key"]) for v in existing.values()}
    needed_keys = {(m["target_cid"], norm_num(m["target_num"])) for m in misses} - have_keys
    if not needed_keys:
        return existing

    cids = {k[0] for k in needed_keys}
    want = {}
    for i, cid, num in conn.execute(
        f"SELECT id, text_cid, num FROM nodes WHERE text_cid IN ({','.join('?' * len(cids))})", list(cids)
    ):
        if (cid, norm_num(num)) in needed_keys:
            want[i] = (cid, norm_num(num))

    if not want:
        return existing

    print(f"Streaming LEGI archive for {len(want):,} additional versions across {len(needed_keys):,} new target articles...", flush=True)
    out = dict(existing)
    proc = subprocess.Popen(["gzip", "-dc", TAR_PATH], stdout=subprocess.PIPE)
    with tarfile.open(fileobj=proc.stdout, mode="r|") as tf:
        for m in tf:
            if "/ARTI/" not in m.name or not m.name.endswith(".xml"):
                continue
            aid = Path(m.name).stem
            if aid not in want:
                continue
            root = etree.fromstring(tf.extractfile(m).read())
            ma = root.find("META/META_SPEC/META_ARTICLE")
            out[aid] = {
                "key": list(want[aid]),
                "debut": ma.findtext("DATE_DEBUT"),
                "fin": ma.findtext("DATE_FIN"),
                "text": extract_clean_text(root.find("BLOC_TEXTUEL/CONTENU"))[0],
            }
    proc.wait()
    return out


FROZEN_WORDS = re.compile(
    r"colonne de (?:droite|gauche)|rédaction indiquée|rédaction (?:résultant|issue)|dans (?:sa|leur) rédaction",
    re.I,
)


def loose(s: str) -> str:
    return norm_trivial(s)


def version_matches_at_freeze(vs: list, old: str, body_fn, fdate: str, use_loose: bool = False) -> bool:
    """True if `old` occurs in the version in force on `fdate` OR any version taking effect within
    [-3 months, +18 months] of `fdate` (handles deferred effective dates of laws/ordinances)."""
    if not vs:
        return False
    lo_d = add_months(fdate, -3)
    hi_d = add_months(fdate, 18)

    # Candidate versions: the one active at fdate + any version starting in [lo_d, hi_d]
    cands = []
    live_at = [v for v in vs if (v["debut"] or "") <= fdate]
    if live_at:
        cands.append(live_at[-1])
    else:
        cands.append(vs[0])
    for v in vs:
        deb = v["debut"] or ""
        if lo_d <= deb <= hi_d and v not in cands:
            cands.append(v)

    if use_loose:
        lo_old = loose(old)
        return any(lo_old in loose(body_fn(v["text"])) for v in cands)
    return any(old in norm_ws(body_fn(v["text"])) for v in cands)


def main() -> None:
    conn = sqlite3.connect(GRAPH_PATH)
    codes_conn = sqlite3.connect(CODES_DB)
    data = json.loads(IN.read_text())
    misses = data["non_case_misses"] + data["case_only_misses"]

    cid_of = dict(conn.execute("SELECT id, text_cid FROM nodes WHERE kind = 'code' AND in_force = 1"))
    for m in misses:
        m["target_cid"] = m.get("target_cid") or cid_of[m["target_id"]]

    existing = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    versions = collect_missing_versions(conn, misses, existing)
    if len(versions) > len(existing):
        CACHE.write_text(json.dumps(versions, ensure_ascii=False))

    existing_sec = json.loads(SEC_CACHE.read_text()) if SEC_CACHE.exists() else {}
    src_sections = collect_missing_src_sections(misses, existing_sec)
    if len(src_sections) > len(existing_sec):
        SEC_CACHE.write_text(json.dumps(src_sections, ensure_ascii=False, indent=1))

    by_key = collections.defaultdict(list)
    for v in versions.values():
        by_key[tuple(v["key"])].append(v)

    lifou_idx = build_lifou_table_index(codes_conn)
    title_idx = build_title_freeze_index(codes_conn)

    src_text = dict(conn.execute("SELECT id, text FROM nodes WHERE kind = 'code' AND in_force = 1"))
    frozen_texts = collections.defaultdict(list)
    for cid, fnum, t in conn.execute(
        "SELECT text_cid, num, text FROM nodes WHERE kind = 'code' AND in_force = 1 AND "
        "(text LIKE '%colonne de droite%' OR text LIKE '%rédaction indiquée%' OR text LIKE '%rédaction résultant%' "
        "OR text LIKE '%rédaction issue%')"
    ):
        frozen_texts[cid].append((norm_num(fnum), detect_territories(t[:600]), t))

    def has_any_freeze_wording(m, src_terrs: set[str]) -> bool:
        """True ONLY if some sentence actually declaring a freeze for `target_num` has unparsed wording
        (not merely because another article or another sentence in the same article freezes a different article)."""
        tk = num_key(m["target_num"])
        st = src_text.get(m["src_id"], "")
        for sent in split_sentences(st):
            if FROZEN_WORDS.search(sent):
                covers, is_tbl = sentence_covers_target(sent, tk)
                if covers and not is_tbl:
                    return True
        src_nn = norm_num(m["src_num"])
        for fnum, fterrs, t in frozen_texts[m["target_cid"]]:
            if fnum == src_nn:
                continue
            if src_terrs and fterrs and not (src_terrs & fterrs):
                continue
            if not src_terrs and not same_overseas_chapter(m["src_num"], fnum):
                continue
            for sent in split_sentences(t):
                if FROZEN_WORDS.search(sent):
                    covers, is_tbl = sentence_covers_target(sent, tk, require_explicit=True)
                    if covers and not is_tbl:
                        return True
        return False

    counts = collections.Counter()
    for m in misses:
        vs = sorted(by_key[(m["target_cid"], norm_num(m["target_num"]))], key=lambda v: v["debut"] or "")
        old = m["old_text"]
        body = (lambda t: re.sub(r"[«“\"][^»”\"]*[»”\"]", " ", t)) if m["mode"] == "self_article" else (lambda t: t)
        exact_past = [v for v in vs if old in norm_ws(body(v["text"]))]
        m["versions"] = len(vs)
        m["matching_versions"] = [f"{v['debut']}..{v['fin']}" for v in exact_past]

        stxt = src_text.get(m["src_id"], "")
        sec_path = src_sections.get(m["src_id"], "")
        m["section_path"] = sec_path
        # Resolve territory: clause heading (quote-stripped) -> article opening (quote-stripped) -> LEGI section path -> full article (quote-stripped)
        inst_no_q = QUOTED_SPAN_RE.sub(" ", m.get("instruction", ""))
        stxt_open_no_q = QUOTED_SPAN_RE.sub(" ", stxt[:800])
        sterrs = (
            detect_territories(inst_no_q)
            or detect_territories(stxt_open_no_q)
            or detect_territories_from_path(sec_path)
            or detect_territories(QUOTED_SPAN_RE.sub(" ", stxt))
        )
        m["territories"] = sorted(sterrs)
        m["regime"] = classify_regime(sterrs)
        m["speciality_territory"] = bool(sterrs & SPECIALITY_TERRITORIES)
        clause_part = extract_clause_part(stxt, m.get("instruction", ""), old)
        fdates = lookup_freeze_dates(lifou_idx, title_idx, m["target_cid"], m["src_num"], m["target_num"], stxt, sterrs, clause_part=clause_part)
        m["freeze_dates"] = fdates

        current = norm_ws(body(vs[-1]["text"])) if vs else ""
        if vs and loose(old) in loose(current):
            m["class"] = "trivial"
        elif fdates:
            # Test against EVERY applicable freeze date!
            if any(version_matches_at_freeze(vs, old, body, fd, use_loose=False) for fd in fdates):
                m["class"] = "frozen_ok"
            elif any(version_matches_at_freeze(vs, old, body, fd, use_loose=True) for fd in fdates):
                m["class"] = "trivial"
            elif exact_past:
                m["class"] = "frozen_rot"
            else:
                m["class"] = "frozen_never"
        elif has_any_freeze_wording(m, sterrs):
            m["class"] = "frozen_unparsed"
        elif exact_past:
            # In speciality territories (NC, PF, WF, TAAF), metropolitan amendments don't apply automatically
            m["class"] = "past_only_speciality" if m["regime"] == "specialite" else "past_only"
        else:
            m["class"] = "never"

        counts[(m["class"], m["mode"])] += 1

    print(f"\n=== TRACK A (v2.3) + LIFOU/TITLE/SECTION-PATH: {len(misses)} failing instructions ===")
    print(f"  {'class':24} {'direct_heading':>15} {'inherited':>12} {'self_article':>14} {'TOTAL':>8}")
    for cls in ("trivial", "frozen_ok", "frozen_rot", "frozen_never", "frozen_unparsed", "past_only", "past_only_speciality", "never"):
        d = counts[(cls, "direct_heading")]
        inh = counts[(cls, "inherited_heading")]
        sf = counts[(cls, "self_article")]
        print(f"  {cls:24} {d:15} {inh:12} {sf:14} {d+inh+sf:8}")

    # Print non-case direct_heading total vs distinct AND regime breakdown
    print("\n=== NON-CASE direct_heading: TOTAL vs DISTINCT (target, old_text) & REGIME ===")
    for cls in ("frozen_ok", "frozen_rot", "frozen_never", "frozen_unparsed", "past_only", "past_only_speciality", "never"):
        sub = [x for x in misses if not x.get("case_only") and x["mode"] == "direct_heading" and x["class"] == cls]
        dist = len({(x["target_cid"], norm_num(x["target_num"]), x["old_text"]) for x in sub})
        reg = dict(collections.Counter(x["regime"] for x in sub))
        print(f"  {cls:24} total={len(sub):4}  distinct={dist:4}  regime={reg}")

    OUT.write_text(json.dumps(misses, ensure_ascii=False, indent=1))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
