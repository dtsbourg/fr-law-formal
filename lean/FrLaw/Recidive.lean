/-
Level 3 Executable Formalization of French Law:
Code pénal — Récidive légale des personnes physiques
(Art. 132-8, 132-9, 132-10, 132-11)

Encodes exact statutory lookback windows (permanent, 10 years, 5 years, 1 year)
and maximum sentence escalations (doubling, 30 years, perpétuité).
-/

namespace FrLaw.Recidive

inductive PrisonMax where
  | years (n : Nat)
  | life              -- Réclusion / détention criminelle à perpétuité
  deriving Repr, DecidableEq

inductive OffenseKind where
  | crime (maxYears : Nat)               -- 15, 20, or 30 years (or life)
  | delit (maxYears : Nat) (maxFine : Nat) -- 0..10 years
  | contr5 (maxFine : Nat)               -- 5th-class contravention (1500 € standard)
  deriving Repr, DecidableEq

structure RecidiveCase where
  prior : OffenseKind
  current : OffenseKind
  yearsSincePriorEnd : Nat
  sameOrAssimilated : Bool
  reglementProvidesRecidive : Bool
  deriving Repr, DecidableEq

/-- Maximum prison sentence under French recidivism rules (`Art. 132-8`, `132-9`, `132-10`). -/
def maxPrisonSentence (c : RecidiveCase) : PrisonMax :=
  match c.prior, c.current with
  -- Art. 132-8: Prior crime OR 10-year délit -> new crime (NO time limit!)
  | .crime _, .crime y | .delit 10 _, .crime y =>
      if y == 20 || y == 30 then .life
      else if y == 15 then .years 30
      else .years y
  -- Art. 132-9 al. 1: Prior crime OR 10-year délit -> new 10-year délit within 10 years
  | .crime _, .delit 10 _ | .delit 10 _, .delit 10 _ =>
      if c.yearsSincePriorEnd ≤ 10 then .years 20 else .years 10
  -- Art. 132-9 al. 2: Prior crime OR 10-year délit -> new délit with `1 < y < 10` within 5 years
  | .crime _, .delit y _ | .delit 10 _, .delit y _ =>
      if y > 1 && y < 10 && c.yearsSincePriorEnd ≤ 5 then .years (2 * y)
      else if c.sameOrAssimilated && c.yearsSincePriorEnd ≤ 5 then
        -- Falls back to Art. 132-10 ONLY if prior was a délit (not a crime)
        match c.prior with
        | .delit _ _ => .years (2 * y)
        | _          => .years y
      else .years y
  -- Art. 132-10: Prior délit -> same or assimilated délit within 5 years
  | .delit _ _, .delit y _ =>
      if c.sameOrAssimilated && c.yearsSincePriorEnd ≤ 5 then .years (2 * y)
      else .years y
  -- Default: no prison escalation
  | _, .crime y   => .years y
  | _, .delit y _ => .years y
  | _, .contr5 _  => .years 0

/-- Maximum fine under Art. 132-9, 132-10, 132-11 (5th-class contravention escalates to 3 000 € within 1 year). -/
def maxFineEuros (c : RecidiveCase) : Nat :=
  match c.prior, c.current with
  | .contr5 _, .contr5 f =>
      if c.reglementProvidesRecidive && c.sameOrAssimilated && c.yearsSincePriorEnd ≤ 1 then 3000
      else f
  | .crime _, .delit 10 f | .delit 10 _, .delit 10 f =>
      if c.yearsSincePriorEnd ≤ 10 then 2 * f else f
  | .crime _, .delit y f | .delit 10 _, .delit y f =>
      if y > 1 && y < 10 && c.yearsSincePriorEnd ≤ 5 then 2 * f
      else match c.prior with
        | .delit _ _ => if c.sameOrAssimilated && c.yearsSincePriorEnd ≤ 5 then 2 * f else f
        | _          => f
  | .delit _ _, .delit _ f =>
      if c.sameOrAssimilated && c.yearsSincePriorEnd ≤ 5 then 2 * f else f
  | _, .delit _ f => f
  | _, .contr5 f  => f
  | _, .crime _   => 0

-- ============================================================================
-- FORMAL STATUTORY PROOFS & DISCOVERED EDGE CASES
-- ============================================================================

/-- Art. 132-8 is permanent: a prior crime ALWAYS escalates a 20-year crime to life imprisonment,
    even 50 years later! -/
theorem art_132_8_permanent_escalation (yrsElapsed : Nat) :
    maxPrisonSentence ⟨.crime 15, .crime 20, yrsElapsed, false, false⟩ = .life := by
  rfl

/-- Statutory gap/quirk in Art. 132-9 al. 2:
    A person previously convicted of a CRIME who commits a 1-year délit the VERY NEXT YEAR
    is NOT in legal recidivism (`1 < y < 10` excludes `y = 1`!), so their sentence is NOT doubled —
    whereas a 2-year délit IS doubled to 4 years! -/
theorem art_132_9_excludes_1yr_delit_after_crime :
    maxPrisonSentence ⟨.crime 20, .delit 1 15000, 1, false, false⟩ = .years 1 ∧
    maxPrisonSentence ⟨.crime 20, .delit 2 30000, 1, false, false⟩ = .years 4 := by
  decide

/-- Lookback boundary in Art. 132-9 al. 1 vs al. 2:
    At year 6 after prior sentence expiration, a 10-year délit is STILL doubled (10-year window),
    while a 9-year délit is NO LONGER doubled (5-year window). -/
theorem art_132_9_lookback_cliff_at_year_6 :
    maxPrisonSentence ⟨.crime 20, .delit 10 150000, 6, false, false⟩ = .years 20 ∧
    maxPrisonSentence ⟨.crime 20, .delit 9  150000, 6, false, false⟩ = .years 9 := by
  decide

/-- Art. 132-11: Repeat 5th-class contravention within 1 year doubles standard 1,500 € cap to 3,000 €. -/
theorem art_132_11_contr5_cap :
    maxFineEuros ⟨.contr5 1500, .contr5 1500, 1, true, true⟩ = 3000 ∧
    maxFineEuros ⟨.contr5 1500, .contr5 1500, 2, true, true⟩ = 1500 := by
  decide

end FrLaw.Recidive
