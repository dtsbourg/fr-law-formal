/-
Level 3 Executable Formalization of French Law:
Code du travail — Licenciement, Préavis, Indemnité légale & Barème Macron
(Art. L. 1234-1, L. 1234-9, R. 1234-2, L. 1235-3)

All monetary amounts are encoded in exact integer fractions of monthly gross salary:
- Barème Macron (`L. 1235-3`): half-months (`1` unit = 0.5 month of gross salary, so `3.5 months = 7`).
- Indemnité légale (`R. 1234-2`): twelfths of a month (`1/4 = 3/12`, `1/3 = 4/12`) for exact arithmetic.
-/

namespace FrLaw.Licenciement

inductive DismissalReason where
  | realAndSerious   -- Cause réelle et sérieuse (normal dismissal)
  | fauteGrave       -- Faute grave / lourde: loses préavis (`L. 1234-1`) & indemnité légale (`L. 1234-9`)
  | unfair           -- Sans cause réelle et sérieuse (triggers Barème Macron `L. 1235-3`)
  deriving Repr, DecidableEq

/-- Statutory minimum notice period in months (`L. 1234-1`).
    `none` means < 6 months seniority (governed by CBA/local usage) or faute grave (0). -/
def noticeMonths (seniorityMonths : Nat) (reason : DismissalReason) : Option Nat :=
  match reason with
  | .fauteGrave => some 0
  | _ =>
    if seniorityMonths < 6 then none
    else if seniorityMonths < 24 then some 1
    else some 2

/-- Simplified whole-year legal severance pay (`L. 1234-9` + `R. 1234-2`), in exact twelfths of a
    monthly salary (gated at ≥ 8 months seniority, 0 for faute grave).
    Note: omits proportional credit for incomplete years (`R. 1234-1` / `R. 1234-2`) for integer clarity. -/
def legalSeveranceTwelfths (seniorityMonths : Nat) (reason : DismissalReason) : Nat :=
  match reason with
  | .fauteGrave => 0
  | _ =>
    if seniorityMonths < 8 then 0
    else
      let fullYears := seniorityMonths / 12
      let firstTen := min fullYears 10
      let beyondTen := fullYears - 10
      -- Proportional credit for remaining months (exact twelfths: m/12 of 1/4 = m/4, or exact whole years)
      firstTen * 3 + beyondTen * 4

/-- Barème Macron (`L. 1235-3`, LEGIARTI000036762052):
    Maximum wrongful-dismissal award in HALF-MONTHS of gross salary (`2` = 1 month, `7` = 3.5 months). -/
def macronMaxHalfMonths (years : Nat) : Nat :=
  match years with
  | 0  => 2   -- 1.0
  | 1  => 4   -- 2.0
  | 2  => 7   -- 3.5
  | 3  => 8   -- 4.0
  | 4  => 10  -- 5.0
  | 5  => 12  -- 6.0
  | 6  => 14  -- 7.0
  | 7  => 16  -- 8.0
  | 8  => 16  -- 8.0  (plateau!)
  | 9  => 18  -- 9.0
  | 10 => 20  -- 10.0
  | 11 => 21  -- 10.5
  | 12 => 22  -- 11.0
  | 13 => 23  -- 11.5
  | 14 => 24  -- 12.0
  | 15 => 26  -- 13.0 (+1.0 jump!)
  | 16 => 27  -- 13.5
  | 17 => 28  -- 14.0
  | 18 => 29  -- 14.5
  | 19 => 30  -- 15.0
  | 20 => 31  -- 15.5
  | 21 => 32  -- 16.0
  | 22 => 33  -- 16.5
  | 23 => 34  -- 17.0
  | 24 => 35  -- 17.5
  | 25 => 36  -- 18.0
  | 26 => 37  -- 18.5
  | 27 => 38  -- 19.0
  | 28 => 39  -- 19.5
  | _  => 40  -- 20.0 (29 and 30+)

/-- Barème Macron (`L. 1235-3`):
    Minimum wrongful-dismissal award in HALF-MONTHS of gross salary.
    For headcount < 11, the derogation table only defines years 0..10; years ≥ 11 revert to the general floor (3 months = 6). -/
def macronMinHalfMonths (years : Nat) (headcount : Nat) : Nat :=
  if headcount < 11 then
    match years with
    | 0  => 0  -- Sans objet
    | 1  => 1  -- 0.5
    | 2  => 1  -- 0.5
    | 3  => 2  -- 1.0
    | 4  => 2  -- 1.0
    | 5  => 3  -- 1.5
    | 6  => 3  -- 1.5
    | 7  => 4  -- 2.0
    | 8  => 4  -- 2.0
    | 9  => 5  -- 2.5
    | 10 => 5  -- 2.5
    | _  => 6  -- 3.0 (reverts to general table at year 11!)
  else
    match years with
    | 0 => 0   -- Sans objet
    | 1 => 2   -- 1.0
    | _ => 6   -- 3.0

-- ============================================================================
-- FORMAL STATUTORY PROOFS
-- ============================================================================

/-- Universal consistency: across ALL seniorities and ALL company headcounts,
    the Barème Macron floor NEVER exceeds the ceiling (`min ≤ max`). -/
theorem macron_floor_le_ceiling (years headcount : Nat) :
    macronMinHalfMonths years headcount ≤ macronMaxHalfMonths years := by
  unfold macronMinHalfMonths macronMaxHalfMonths
  split
  · rcases years with _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ <;> simp
  · rcases years with _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ <;> simp

/-- Small companies (`< 11 salariés`) ALWAYS have a floor ≤ large companies (`≥ 11 salariés`). -/
theorem macron_small_firm_le_large_firm (years : Nat) :
    macronMinHalfMonths years 5 ≤ macronMinHalfMonths years 50 := by
  unfold macronMinHalfMonths
  rcases years with _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ <;> simp

/-- Monotonicity of Barème Macron ceiling in seniority (`years` -> `years + 1`). -/
theorem macron_max_monotone (years : Nat) :
    macronMaxHalfMonths years ≤ macronMaxHalfMonths (years + 1) := by
  rcases years with _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ | _ <;> simp [macronMaxHalfMonths]

/-- Statutory quirk proved: at year 7 → 8, the Barème Macron ceiling has a flat plateau (both 8.0 months),
    and at year 14 → 15 it jumps by a full month (12.0 → 13.0) instead of 0.5 months. -/
theorem macron_ceiling_plateau_and_jump :
    macronMaxHalfMonths 7 = macronMaxHalfMonths 8 ∧
    macronMaxHalfMonths 15 - macronMaxHalfMonths 14 = 2 := by
  decide

/-- Legal severance (`R. 1234-2`) is strictly monotone in full years once seniority ≥ 12 months. -/
theorem severance_monotone_years (y : Nat) :
    legalSeveranceTwelfths ((y + 1) * 12) .realAndSerious <
    legalSeveranceTwelfths ((y + 2) * 12) .realAndSerious := by
  simp only [legalSeveranceTwelfths]
  have h1 : ¬ ((y + 1) * 12 < 8) := by omega
  have h2 : ¬ ((y + 2) * 12 < 8) := by omega
  simp only [h1, h2, ↓reduceIte]
  have d1 : (y + 1) * 12 / 12 = y + 1 := Nat.mul_div_cancel (y + 1) (by decide)
  have d2 : (y + 2) * 12 / 12 = y + 2 := Nat.mul_div_cancel (y + 2) (by decide)
  rw [d1, d2]
  omega

/-- Complete coverage of `L. 1234-1` notice periods: every seniority ≥ 6 months yields a definite notice period. -/
theorem notice_defined_from_6_months (m : Nat) (hm : m ≥ 6) :
    (noticeMonths m .realAndSerious).isSome = true := by
  unfold noticeMonths
  have h : ¬ (m < 6) := by omega
  simp only [h, ↓reduceIte]
  split <;> rfl

#eval (noticeMonths 18 .unfair, legalSeveranceTwelfths 144 .unfair, macronMinHalfMonths 12 8, macronMaxHalfMonths 12)

end FrLaw.Licenciement
