"""Check the retirement-age cluster (src/clusters/retraite.py) and write its Lean model.

  1. Every extracted case quotes its article word for word.
  2. Z3 looks for gaps and overlaps inside each rule, and for inputs that break
     the properties one expects of the cluster as a whole: born later never
     opens earlier, an exception never does worse than the rule, the four
     long-career categories are ordered.
  3. Every property Z3 cannot break is written to lean/FrLaw/Retraite.lean as a
     theorem over all birth months, and every property it breaks is written as
     the counterexample it found.

    .venv/bin/python src/check_retraite.py && (cd lean && lake build)
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import z3

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clusters import retraite as R  # noqa: E402
from rulebook import GRAPH_PATH, M, Rule, check_quotes, show  # noqa: E402

LEAN_OUT = Path("lean/FrLaw/Retraite.lean")
FROM = M(1961, 9)  # first cohort the current wording of L. 161-17-2 covers


def z3_rule(rule: Rule, b):
    cases = sorted(rule.cases, key=lambda c: -10**9 if c.lo is None else c.lo)
    expr = z3.IntVal(cases[-1].value)
    for c in reversed(cases[:-1]):
        expr = z3.If(b <= c.hi, z3.IntVal(c.value), expr)
    return expr


def within(c, b):
    parts = []
    if c.lo is not None:
        parts.append(b >= c.lo)
    if c.hi is not None:
        parts.append(b <= c.hi)
    return z3.And(*parts) if parts else z3.BoolVal(True)


def find(*constraints):
    s = z3.Solver()
    s.add(*constraints)
    return s.model() if s.check() == z3.sat else None


def partition(rule: Rule) -> list[str]:
    b = z3.Int("b")
    out = []
    for i, c in enumerate(rule.cases):
        for d in rule.cases[i + 1:]:
            m = find(within(c, b), within(d, b))
            if m:
                out.append(f"{rule.name}: cases overlap at {show(m[b].as_long())}")
    lo = min((c.lo for c in rule.cases if c.lo is not None), default=None)
    dom = [b >= lo] if lo is not None else []
    m = find(*dom, *[z3.Not(within(c, b)) for c in rule.cases])
    if m:
        out.append(f"{rule.name}: no case covers {show(m[b].as_long())}")
    return out


def ranges(pred, start=FROM, stop=M(1975, 12)) -> list[str]:
    """Birth months in [start, stop] where pred holds, as ranges (rules are constant after 1971)."""
    out, run = [], None
    for x in range(start, stop + 2):
        hit = x <= stop and pred(x)
        if hit and run is None:
            run = x
        if not hit and run is not None:
            out.append(f"{show(run)}..{show(x - 1)}" + ("+" if x - 1 == stop else ""))
            run = None
    return out


def main() -> int:
    conn = sqlite3.connect(GRAPH_PATH)
    problems = check_quotes(R.RULES, R.SOURCES, conn)
    print(f"Quotes: {sum(len(r.cases) for r in R.RULES)} cases, {len(problems)} not found")
    for p in problems:
        print("  " + p)

    print("\nPartition of each rule (gaps and overlaps):")
    for r in R.RULES:
        found = partition(r)
        print(f"  {r.name}: " + ("; ".join(found) if found else "ok"))

    b1, b2 = z3.Ints("b1 b2")
    legal1, legal2 = z3_rule(R.legal_age, b1), z3_rule(R.legal_age, b2)
    lc20_1, lc20_2 = z3_rule(R.long_career_20, b1), z3_rule(R.long_career_20, b2)

    print("\nBorn later, retire later? (counterexamples from Z3)")
    checks = {
        "legal age never decreases (from 1961-09)": [b1 >= FROM, b1 < b2, legal1 > legal2],
        "long-career age (start before 20) never decreases": [b1 >= FROM, b1 < b2, lc20_1 > lc20_2],
        "long-career opening date never moves earlier, from 1961-09": [b1 >= FROM, b1 < b2, b1 + lc20_1 > b2 + lc20_2],
        "long-career opening date never moves earlier, any cohort": [b1 < b2, b1 + lc20_1 > b2 + lc20_2],
        "... among openings after the decree took effect": [b1 < b2, b1 + lc20_1 > b2 + lc20_2,
                                                           b1 + lc20_1 >= R.ENTRY_INTO_FORCE],
    }
    for label, cs in checks.items():
        m = find(*cs)
        if m:
            x, y = m[b1].as_long(), m[b2].as_long()
            print(f"  BROKEN  {label}: born {show(x)} -> {R.long_career_20.at(x) if 'long' in label else R.legal_age.at(x)} "
                  f"months, born {show(y)} -> {R.long_career_20.at(y) if 'long' in label else R.legal_age.at(y)} months")
        else:
            print(f"  holds   {label}")

    print("\nDoes each long-career category actually lower the age? (cohorts from 1961-09)")
    for r in (R.long_career_16, R.long_career_18, R.long_career_20, R.long_career_21):
        dead = ranges(lambda x, r=r: r.at(x) >= R.legal_age.at(x))
        print(f"  {r.name}: no lower than the legal age for " + (", ".join(dead) if dead else "no cohort"))
    same = ranges(lambda x: R.long_career_18.at(x) == R.long_career_20.at(x))
    print(f"  start before 18 gives the same age as start before 20 for: {', '.join(same) or 'no cohort'}")
    order = ranges(lambda x: not (R.long_career_16.at(x) <= R.long_career_18.at(x) <= R.long_career_20.at(x)
                                  <= R.long_career_21.at(x)), start=M(1950, 1))
    print(f"  categories out of order (16 ≤ 18 ≤ 20 ≤ 21) for: {', '.join(order) or 'no cohort'}")

    write_lean()
    print(f"\nWrote {LEAN_OUT}")
    return 1 if problems else 0


def lean_def(rule: Rule, unit: str) -> str:
    cases = sorted(rule.cases, key=lambda c: -10**9 if c.lo is None else c.lo)
    lines = [f"/-- {rule.doc} In {unit}.", "    Sources, in order:"]
    lines += [f"    - {c.article}: « {c.quote} »" for c in cases]
    if rule.outside:
        lines.append(f"    Outside its scope ({rule.outside}) the value below is meaningless.")
    for n in rule.notes:
        lines.append(f"    Note: {n}")
    lines[-1] += " -/"
    lines.append(f"def {rule.name} (b : Int) : Int :=")
    body, indent = [], "  "
    for c in cases[:-1]:
        body.append(f"{indent}if b ≤ {c.hi} then {c.value}  -- ≤ {show(c.hi)}")
        body.append(f"{indent}else")
    body.append(f"{indent}{cases[-1].value}")
    return "\n".join(lines + body)


def write_lean() -> None:
    m = {k: M(*v) for k, v in {"m61_9": (1961, 9), "m63_8": (1963, 8), "m65_11": (1965, 11), "m65_12": (1965, 12),
                                 "m58_1": (1958, 1), "m66_1": (1966, 1), "m63_9": (1963, 9), "m63_12": (1963, 12),
                                 "m69_12": (1969, 12), "m61_8": (1961, 8)}.items()}
    defs = "\n\n".join([
        lean_def(R.legal_age, "months of age"),
        lean_def(R.full_rate_quarters, "quarters"),
        lean_def(R.long_career_16, "months of age"),
        lean_def(R.long_career_18, "months of age"),
        lean_def(R.long_career_20, "months of age"),
        lean_def(R.long_career_21, "months of age"),
    ])
    LEAN_OUT.write_text(f"""/-
Retirement age in the Code de la sécurité sociale (in force on 8 November 2026):
L. 161-17-2, L. 161-17-3, L. 351-1-1 and D. 351-1-1, read together.

Generated by src/check_retraite.py from src/clusters/retraite.py, where every
case quotes its article; the quotes are checked against the text in force.

A birth month is the integer 12 * year + (month - 1): {show(m['m61_9'])} is {m['m61_9']}.
Ages are in months. Every theorem quantifies over all birth months from the
first cohort the current wording covers, so none of them is a single evaluation.
-/

namespace FrLaw.Retraite

-- Hypotheses such as `{m['m61_9']} ≤ b` state the scope of the wording even where
-- the proof does not need them.
set_option linter.unusedVariables false

{defs}

/-! ## The legal age and the full-rate duration never go down for later cohorts -/

theorem legalAge_mono (b₁ b₂ : Int) (h : {m['m61_9']} ≤ b₁) (hle : b₁ ≤ b₂) :
    legalAge b₁ ≤ legalAge b₂ := by
  unfold legalAge; repeat' split
  all_goals omega

theorem fullRateQuarters_mono (b₁ b₂ : Int) (h : {m['m58_1']} ≤ b₁) (hle : b₁ ≤ b₂) :
    fullRateQuarters b₁ ≤ fullRateQuarters b₂ := by
  unfold fullRateQuarters; repeat' split
  all_goals omega

/-! ## D. 351-1-1 II 2° computes some ages from L. 161-17-2, and the model agrees -/

theorem longCareer20_refers_to_legalAge (b : Int)
    (h : ({m['m63_9']} ≤ b ∧ b ≤ {m['m63_12']}) ∨ ({m['m66_1']} ≤ b ∧ b ≤ {m['m69_12']})) :
    longCareer20 b = legalAge b - 30 := by
  unfold longCareer20 legalAge; repeat' split
  all_goals omega

/-! ## The long-career exception (start before 20) always beats the rule -/

theorem longCareer20_lt_legalAge (b : Int) (h : {m['m61_9']} ≤ b) :
    longCareer20 b < legalAge b := by
  unfold longCareer20 legalAge; repeat' split
  all_goals omega

/-! ## Start before 21 lowers nobody's age for the cohorts September 1961 – 1965

After the LFSS 2026 lowered the legal age of these cohorts to 63 or less, the
fourth long-career category (63 years) is never below it. It helps again from
the 1966 cohort on. -/

theorem longCareer21_never_lower (b : Int) (h₁ : {m['m61_9']} ≤ b) (h₂ : b ≤ {m['m65_12']}) :
    legalAge b ≤ longCareer21 b := by
  unfold longCareer21 legalAge; repeat' split
  all_goals omega

theorem longCareer21_lower_from_1966 (b : Int) (h : {m['m66_1']} ≤ b) :
    longCareer21 b < legalAge b := by
  unfold longCareer21 legalAge; repeat' split
  all_goals omega

/-! ## Start before 18 gives nothing more than start before 20 for September 1961 – August 1963 -/

theorem longCareer18_same_as_20 (b : Int) (h₁ : {m['m61_9']} ≤ b) (h₂ : b ≤ {m['m63_8']}) :
    longCareer18 b = longCareer20 b := by
  unfold longCareer18 longCareer20; repeat' split
  all_goals omega

/-! ## The categories are ordered: an earlier start never gives a later age -/

theorem longCareer_ordered (b : Int) :
    longCareer16 b ≤ longCareer18 b ∧ longCareer18 b ≤ longCareer20 b ∧ longCareer20 b ≤ longCareer21 b := by
  unfold longCareer16 longCareer18 longCareer20 longCareer21; repeat' split
  all_goals omega

/-! ## Born later, retire later: true of the opening date, not of the age

The age for a start before 20 goes down by one month between November and
December 1965 (60 years 9 months, then 60 years 8 months), so both cohorts open
in the same month. What never goes backwards is the date the pension opens,
birth month plus age, for every cohort the replacements of II cover. -/

theorem longCareer20_age_not_mono :
    longCareer20 {m['m65_12']} < longCareer20 {m['m65_11']} := by decide

-- Two inputs of twelve cases each: 144 branches, each closed by `omega`.
set_option maxHeartbeats 4000000 in
theorem longCareer20_opening_mono (b₁ b₂ : Int) (h : {m['m61_9']} ≤ b₁) (hle : b₁ ≤ b₂) :
    b₁ + longCareer20 b₁ ≤ b₂ + longCareer20 b₂ := by
  unfold longCareer20; repeat' split
  all_goals omega

/-- Across the edge of II the opening date does jump backwards: August 1961 opens
    two years after September 1961. Both dates passed years before the decree took
    effect, so nobody can be affected. -/
theorem longCareer20_opening_jumps_at_edge :
    {m['m61_9']} + longCareer20 {m['m61_9']} < {m['m61_8']} + longCareer20 {m['m61_8']} ∧
    {m['m61_8']} + longCareer20 {m['m61_8']} < {R.ENTRY_INTO_FORCE} := by decide

end FrLaw.Retraite
""")


if __name__ == "__main__":
    sys.exit(main())
