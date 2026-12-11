/-
Multi-Article Formalization of French Law:
Code de la sécurité sociale — Allocations familiales & Complément dégressif
(Art. L. 521-1 [LEGIARTI000029963006], L. 521-3 [LEGIARTI000006743289],
 R. 521-1 [LEGIARTI000053603059, since 2026-03-01],
 D. 521-1 [LEGIARTI000030680318], D. 521-3 [LEGIARTI000044809227])

Scope & exclusions:
  - Covers the standard monthly `allocations familiales`, age bonus (`majoration pour âge`,
    age ≥ 18 since 2026-03-01), income-bracket modulation, and `complément dégressif`.
  - Excludes shared custody (`résidence alternée`, Art. R. 521-3, R. 521-4) and the one-year
    flat allowance for 20-year-olds (`allocation forfaitaire`, Art. D. 521-2).
  - Under Art. R. 532-3 (applied via Art. D. 521-4), the reference income `R` is taxable income
    from two years before payment (year N-2). Consequently, `totalResources = R + annualBenefit(R)`
    compares steady-state annual income levels rather than same-year earnings and benefit payments.

All rates in `D. 521-1 I` are represented in exact basis points of 1/100th of a percent
(`10000` = 100% of BMAF) so every halving is exact integer arithmetic:
  Bracket 1 (R ≤ P1): 2nd child = 3200 (32%), 3rd+ = 4100 (41%), age≥18 bonus = 1600 (16%)
  Bracket 2 (P1 < R ≤ P2): 1600 (16%), 2050 (20.5%), 800 (8%)  -- exact half!
  Bracket 3 (R > P2):      800 (8%),   1025 (10.25%), 400 (4%) -- exact quarter!

Proved theorems in this module:
  1. `bracket1_rate_is_4x` & `bracket2_rate_is_2x`: exact 4:2:1 bracket ratio for all `(n, k)`.
  2. `total_resources_no_cliff`: `R + annualBenefit(R)` is monotone in `R` whenever `P1 + 2 * B3 ≤ P2`.
  3. `emtr_100pct_plateau_above_P1` & `emtr_100pct_plateau_above_P2`: inside both
     `complément dégressif` bands `(P1, P1 + 2*B3]` and `(P2, P2 + B3]`, total resources are
     identically constant (`P1 + 4*B3` and `P2 + 2*B3`).
  4. `band_collision_creates_cliff`: whenever `P1 + 2 * B3 > P2`, a strict downward cliff
     appears at `P2`.
  5. `continuous_at_P1`: `totalResources` is continuous across `P1` when `P1 + 2 * B3 ≤ P2`.
-/

namespace FrLaw.AllocationsFamiliales

/-- Number of children eligible for the age bonus (`L. 521-3` + `R. 521-1`, age ≥ 18 since 2026-03-01):
    with 2 children the eldest is excluded; with ≥ 3 children every child ≥ 18 qualifies. -/
def eligibleAgeBonusChildren (totalChildren childrenAged18Plus : Nat) : Nat :=
  if totalChildren < 2 then 0
  else if totalChildren = 2 then
    if childrenAged18Plus = 0 then 0 else childrenAged18Plus - 1
  else childrenAged18Plus

/-- Annual base rate in bracket 3 (lowest bracket, in 0.01% units of 12×BMAF, `D. 521-1 I 3°`):
    Bracket 2 is EXACTLY `2 * baseRate3`, and Bracket 1 is EXACTLY `4 * baseRate3`! -/
def baseRate3 (totalChildren childrenAged18Plus : Nat) : Nat :=
  if totalChildren < 2 then 0
  else
    let base := 800 + (totalChildren - 2) * 1025
    let bonus := eligibleAgeBonusChildren totalChildren childrenAged18Plus * 400
    base + bonus

/-- Exact verification that `D. 521-1 I` brackets stand in an exact `4 : 2 : 1` ratio for all `(n, k)`. -/
theorem bracket1_rate_is_4x (n k : Nat) (hn : n ≥ 2) :
    4 * baseRate3 n k = 3200 + (n - 2) * 4100 + eligibleAgeBonusChildren n k * 1600 := by
  unfold baseRate3
  have h : ¬ (n < 2) := by omega
  simp only [h, ↓reduceIte]
  omega

theorem bracket2_rate_is_2x (n k : Nat) (hn : n ≥ 2) :
    2 * baseRate3 n k = 1600 + (n - 2) * 2050 + eligibleAgeBonusChildren n k * 800 := by
  unfold baseRate3
  have h : ¬ (n < 2) := by omega
  simp only [h, ↓reduceIte]
  omega

/-- Annual benefit (`D. 521-1 I & II`) including the `complément dégressif`, given:
    - `B3 ≥ 0`: annual benefit in bracket 3 (so bracket 2 is `2 * B3`, bracket 1 is `4 * B3`),
    - `P1, P2`: annual income ceilings (`D. 521-3 I & II`),
    - `R`: annual household income. -/
def annualBenefit (B3 P1 P2 R : Int) : Int :=
  if R ≤ P1 then
    4 * B3
  else if R ≤ P2 then
    if R < P1 + 2 * B3 then 2 * B3 + (P1 + 2 * B3 - R) else 2 * B3
  else
    if R < P2 + B3 then B3 + (P2 + B3 - R) else B3

/-- Total annual household resources: wage/income `R` plus family allowances `annualBenefit`. -/
def totalResources (B3 P1 P2 R : Int) : Int :=
  R + annualBenefit B3 P1 P2 R

-- ============================================================================
-- UNIVERSAL MULTI-ARTICLE THEOREMS
-- ============================================================================

/-- Universal NO-CLIFF theorem (`L. 521-1` + `D. 521-1` + `D. 521-3`):
    Whenever the two ceilings do not collide (`P1 + 2 * B3 ≤ P2`), steady-state annual
    resources `R + annualBenefit(R)` are monotone in reference income `R` (note: under
    `R. 532-3`, `R` is income from year N-2, so this compares steady-state annual levels). -/
theorem total_resources_no_cliff (B3 P1 P2 R1 R2 : Int)
    (hB : B3 ≥ 0) (hsep : P1 + 2 * B3 ≤ P2) (hle : R1 ≤ R2) :
    totalResources B3 P1 P2 R1 ≤ totalResources B3 P1 P2 R2 := by
  unfold totalResources annualBenefit
  repeat' split
  all_goals omega

/-- Exact 100% effective marginal tax rate plateau above Plafond 1 (`D. 521-1 II`):
    For ANY income `R` in `(P1, P1 + 2*B3]`, total household resources are IDENTICALLY `P1 + 4*B3`. -/
theorem emtr_100pct_plateau_above_P1 (B3 P1 P2 R : Int)
    (hsep : P1 + 2 * B3 ≤ P2) (hlo : P1 < R) (hhi : R ≤ P1 + 2 * B3) :
    totalResources B3 P1 P2 R = P1 + 4 * B3 := by
  unfold totalResources annualBenefit
  have h1 : ¬ (R ≤ P1) := by omega
  have h2 : R ≤ P2 := by omega
  simp only [h1, h2, ↓reduceIte]
  split <;> omega

/-- Exact 100% effective marginal tax rate plateau above Plafond 2 (`D. 521-1 II`):
    For ANY income `R` in `(P2, P2 + B3]`, total household resources are IDENTICALLY `P2 + 2*B3`. -/
theorem emtr_100pct_plateau_above_P2 (B3 P1 P2 R : Int)
    (hB : B3 ≥ 0) (hsep : P1 + 2 * B3 ≤ P2) (hlo : P2 < R) (hhi : R ≤ P2 + B3) :
    totalResources B3 P1 P2 R = P2 + 2 * B3 := by
  unfold totalResources annualBenefit
  have h1 : ¬ (R ≤ P1) := by omega
  have h2 : ¬ (R ≤ P2) := by omega
  simp only [h1, h2, ↓reduceIte]
  split <;> omega

/-- Exact boundary condition: when `P1 + 2 * B3 > P2` (i.e., when the bracket-2 annual
    benefit exceeds the gap `P2 - P1` between ceilings — roughly 15 to 24+ children under the
    statutory ceilings, depending on age bonuses and BMAF), a strict downward cliff appears at `P2`. -/
theorem band_collision_creates_cliff (B3 P1 P2 : Int)
    (hord : P1 < P2) (hcoll : P1 + 2 * B3 > P2) :
    totalResources B3 P1 P2 P2 > totalResources B3 P1 P2 (P2 + 1) := by
  unfold totalResources annualBenefit
  have h1 : ¬ (P2 ≤ P1) := by omega
  have h2 : P2 ≤ P2 := by omega
  have h3 : ¬ (P2 + 1 ≤ P1) := by omega
  have h4 : ¬ (P2 + 1 ≤ P2) := by omega
  simp only [h1, h2, h3, h4, ↓reduceIte]
  split <;> split <;> omega

/-- Continuity at `P1`: approaching `P1` from above gives the exact same resources as `P1`. -/
theorem continuous_at_P1 (B3 P1 P2 : Int) (hB : B3 > 0) (hsep : P1 + 2 * B3 ≤ P2) :
    totalResources B3 P1 P2 (P1 + 1) = totalResources B3 P1 P2 P1 := by
  have h := emtr_100pct_plateau_above_P1 B3 P1 P2 (P1 + 1) hsep (by omega) (by omega)
  have h0 : totalResources B3 P1 P2 P1 = P1 + 4 * B3 := by
    unfold totalResources annualBenefit
    simp only [Int.le_refl, ↓reduceIte]
  omega

end FrLaw.AllocationsFamiliales
