/-
Level 3 Executable Formalization of French Law:
Code de procédure pénale — Prescription de l'action publique & Garde à vue
(Art. 7, 8, 9 [Loi n° 2017-242], Art. 63 & 706-88)
-/

namespace FrLaw.ProcedurePenale

inductive InfractionClass where
  | contravention            -- 1 year (`Art. 9`)
  | delit                    -- 6 years (`Art. 8`)
  | crime                    -- 20 years (`Art. 7` al. 1)
  | crimeTerrorOrMinorVictim -- 30 years (`Art. 7` al. 3, minor victim clock starts at age 18)
  deriving Repr, DecidableEq

/-- Statutory limitation period in years (`Art. 7`, `8`, `9`). -/
def prescriptionYears : InfractionClass → Nat
  | .contravention            => 1
  | .delit                    => 6
  | .crime                    => 20
  | .crimeTerrorOrMinorVictim => 30

/-- Age of a minor victim when the 30-year limitation period expires (`Art. 7` al. 3):
    Clock starts at majority (age 18) if `victimAgeAtOffense < 18`. -/
def minorVictimExpirationAge (victimAgeAtOffense : Nat) : Nat :=
  (if victimAgeAtOffense < 18 then 18 else victimAgeAtOffense) + 30

inductive CustodyRegime where
  | standard        -- 24h (`Art. 63 II`)
  | extended        -- 48h (with prosecutor authorization, `Art. 63 II`)
  | organizedCrime  -- 96h (`Art. 706-88` al. 1–3)
  | imminentTerror  -- 144h (`Art. 706-88` al. 4 / `706-88-1`)
  deriving Repr, DecidableEq

/-- Maximum police custody (`garde à vue`) duration in hours. -/
def maxGardeAVueHours : CustodyRegime → Nat
  | .standard       => 24
  | .extended       => 48
  | .organizedCrime => 96
  | .imminentTerror => 144

-- ============================================================================
-- FORMAL STATUTORY INVARIANTS
-- ============================================================================

/-- Strict prescription hierarchy: `1 < 6 < 20 < 30` years. -/
theorem prescription_strict_hierarchy :
    prescriptionYears .contravention < prescriptionYears .delit ∧
    prescriptionYears .delit < prescriptionYears .crime ∧
    prescriptionYears .crime < prescriptionYears .crimeTerrorOrMinorVictim := by
  decide

/-- Baseline limitation age for a minor victim (`Art. 7` al. 3, absent interruption,
    suspension, or the rolling extension / `prescription glissante` of `Art. 7` al. 4):
    clock starts at majority (age 18) if `victimAgeAtOffense < 18`, giving baseline expiry at age 48. -/
theorem minor_victim_baseline_expires_at_48 (age : Nat) (h : age < 18) :
    minorVictimExpirationAge age = 48 := by
  unfold minorVictimExpirationAge
  simp only [h, ↓reduceIte]

/-- Strict custody duration ladder and universal 144-hour statutory ceiling. -/
theorem garde_a_vue_bounded_by_144 (r : CustodyRegime) :
    maxGardeAVueHours r ≤ 144 := by
  cases r <;> decide

theorem garde_a_vue_strict_ladder :
    maxGardeAVueHours .standard < maxGardeAVueHours .extended ∧
    maxGardeAVueHours .extended < maxGardeAVueHours .organizedCrime ∧
    maxGardeAVueHours .organizedCrime < maxGardeAVueHours .imminentTerror := by
  decide

#eval (minorVictimExpirationAge 10, maxGardeAVueHours .organizedCrime, maxGardeAVueHours .imminentTerror)

end FrLaw.ProcedurePenale
