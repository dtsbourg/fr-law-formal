"""Run L2 audit (v0.2) across ingested French codes in SQLite and emit JSON + Lean 4 theorems."""

from __future__ import annotations

import json
import sqlite3
import time
from collections import Counter
from dataclasses import asdict

from lexer_l2 import (
    Finding,
    check_date_partition_gaps,
    check_empty_date_windows,
    check_impossible_dates,
    check_list_brackets,
)

DB_PATH = "data/legi_codes.sqlite"
OUT_JSON = "results/findings.json"
OUT_LEAN = "lean/FrLaw/Findings.lean"


def emit_lean(findings: list[Finding]) -> str:
    lines = [
        "import FrLaw.Model",
        "",
        "namespace FrLaw.Findings",
        "",
        "/- Automatically generated formal L2 theorems verified by Lean 4 (`decide` / `omega`). -/",
        "",
    ]

    used_names: set[str] = set()

    def unique_name(base: str) -> str:
        name = base
        idx = 2
        while name in used_names:
            name = f"{base}_{idx}"
            idx += 1
        used_names.add(name)
        return name

    def lean_branch(ub: list) -> str:
        conjs = []
        for op, val, _ in ub:
            lop = {"<": "<", "<=": "≤", ">": ">", ">=": "≥"}[op]
            conjs.append(f"x {lop} {val}")
        return "(" + " ∧ ".join(conjs) + ")"

    for f in findings:
        safe_id = f.article_id.replace("-", "_")
        if f.kind == "impossible_date":
            y = f.details["year"]
            m = f.details["month"]
            d = f.details["day"]
            tname = unique_name(f"impossible_date_{safe_id}")
            lines.append(f"/-- {f.code_name}, Art. {f.article_num} ({f.article_id}): \"{f.span}\" -/")
            lines.append(f"theorem {tname} : FrLaw.isValidDate {y} {m} {d} = false := by decide")
            lines.append("")
        elif f.kind == "empty_date_window":
            i1 = f.details["i1"]
            i2 = f.details["i2"]
            op2 = "<" if f.details["strict_upper"] else "≤"
            tname = unique_name(f"empty_window_{safe_id}")
            lines.append(f"/-- {f.code_name}, Art. {f.article_num} ({f.article_id}): \"{f.span}\" -/")
            lines.append(f"theorem {tname} : ¬ ∃ d : Int, d ≥ {i1} ∧ d {op2} {i2} := by")
            lines.append("  intro ⟨d, h1, h2⟩; omega")
            lines.append("")
        elif f.kind == "date_bracket_gap":
            v = f.details["gap_date"]
            branches = f.details["branches"]
            disj = " ∨ ".join(lean_branch(bs) for _, bs in branches)
            tname = unique_name(f"date_gap_{safe_id}_{v}")
            lines.append(f"/-- {f.code_name}, Art. {f.article_num} ({f.article_id}): {f.span} -/")
            lines.append(f"theorem {tname} : ∃ x : Int, x = {v} ∧ ¬ ({disj}) := by")
            lines.append(f"  exact ⟨{v}, rfl, by omega⟩")
            lines.append("")
        elif f.kind == "bracket_gap":
            v = f.details["gap_value"]
            branches = f.details["branches"]
            disj = " ∨ ".join(lean_branch(ub) for _, ub in branches)
            tname = unique_name(f"bracket_gap_{safe_id}_{v}")
            lines.append(f"/-- {f.code_name}, Art. {f.article_num} ({f.article_id}): {f.span} -/")
            lines.append(f"theorem {tname} : ∃ x : Int, x = {v} ∧ ¬ ({disj}) := by")
            lines.append(f"  exact ⟨{v}, rfl, by omega⟩")
            lines.append("")
        elif f.kind == "bracket_overlap":
            v = f.details["overlap_value"]
            branches = f.details["branches"]
            if len(branches) == 2:
                p0 = lean_branch(branches[0][1])
                p1 = lean_branch(branches[1][1])
                tname = unique_name(f"bracket_overlap_{safe_id}_{v}")
                lines.append(f"/-- {f.code_name}, Art. {f.article_num} ({f.article_id}): {f.span} -/")
                lines.append(f"theorem {tname} : ∃ x : Int, x = {v} ∧ {p0} ∧ {p1} := by")
                lines.append(f"  exact ⟨{v}, rfl, by omega, by omega⟩")
                lines.append("")

    lines.append("end FrLaw.Findings")
    return "\n".join(lines) + "\n"


def main() -> None:
    t0 = time.time()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute("SELECT id, code_name, num, text_clean FROM articles")

    all_findings: list[Finding] = []
    n_articles = 0

    for art_id, code_name, num, text in cur:
        n_articles += 1
        all_findings.extend(check_impossible_dates(art_id, code_name, num, text))
        all_findings.extend(check_empty_date_windows(art_id, code_name, num, text))
        all_findings.extend(check_date_partition_gaps(art_id, code_name, num, text))
        all_findings.extend(check_list_brackets(art_id, code_name, num, text))

    elapsed = time.time() - t0
    print(f"Audited {n_articles:,} in-force articles in {elapsed:.1f}s.")
    counts = Counter(f.kind for f in all_findings)
    print("Findings by kind:")
    for k, v in counts.most_common():
        print(f"  {k:22s}: {v}")

    with open(OUT_JSON, "w", encoding="utf-8") as fp:
        json.dump([asdict(f) for f in all_findings], fp, ensure_ascii=False, indent=2)
    print(f"Wrote {OUT_JSON}")

    lean_src = emit_lean(all_findings)
    with open(OUT_LEAN, "w", encoding="utf-8") as fp:
        fp.write(lean_src)
    print(f"Wrote {OUT_LEAN}")


if __name__ == "__main__":
    main()
