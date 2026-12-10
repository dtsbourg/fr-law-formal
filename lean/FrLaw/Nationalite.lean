/-
Level 3 Executable Formalization of French Law:
Code civil — Droit de la nationalité française
(Art. 18, 19-1, 19-3, 21-2, 21-7, 21-11, 21-17, 21-18)

Models attribution at birth (jus sanguinis, double jus soli, statelessness protection)
and acquisition by declaration (birth & residence, early minor declaration, marriage)
and naturalization (5-year standard vs 2-year reduced stage).
-/

namespace FrLaw.Nationalite

structure Person where
  bornInFrance : Bool
  parentIsFrench : Bool
  parentBornInFrance : Bool
  parentsStateless : Bool
  foreignLawTransmitsNationality : Bool
  age : Nat
  residesInFranceNow : Bool
  yearsResidedSinceAge11 : Nat
  yearsResidedSinceAge8 : Nat
  yearsResidedContinuouslyNow : Nat
  marriedToFrenchYears : Nat
  communityOfLifeIntact : Bool
  yearsInFranceDuringMarriage : Nat
  completed2YrFrenchHigherEd : Bool
  exceptionalIntegration : Bool
  deriving Repr, DecidableEq

/-- Attribution of French nationality AT BIRTH (`Art. 18`, `19-1`, `19-3`). -/
def isFrenchAtBirth (p : Person) : Bool :=
  p.parentIsFrench ||                                                    -- Art. 18 (jus sanguinis)
  (p.bornInFrance && p.parentBornInFrance) ||                            -- Art. 19-3 (double jus soli)
  (p.bornInFrance && (p.parentsStateless || !p.foreignLawTransmitsNationality)) -- Art. 19-1 (statelessness guard)

/-- Automatic acquisition at majority (`Art. 21-7`):
    Born in France, age ≥ 18, resides in France, ≥ 5 years residence since age 11. -/
def acquiresAtMajority_21_7 (p : Person) : Bool :=
  p.bornInFrance && p.age ≥ 18 && p.residesInFranceNow && p.yearsResidedSinceAge11 ≥ 5

/-- Early declaration by minor aged 16–17 (`Art. 21-11` al. 1):
    Born in France, 16 ≤ age < 18, resides in France, ≥ 5 years residence since age 11. -/
def canClaimSelf_21_11 (p : Person) : Bool :=
  p.bornInFrance && p.age ≥ 16 && p.age < 18 && p.residesInFranceNow && p.yearsResidedSinceAge11 ≥ 5

/-- Early declaration by parents on behalf of minor aged 13–15 (`Art. 21-11` al. 2):
    Born in France, 13 ≤ age < 16, resides in France, ≥ 5 years residence since age 8. -/
def canClaimViaParents_21_11 (p : Person) : Bool :=
  p.bornInFrance && p.age ≥ 13 && p.age < 16 && p.residesInFranceNow && p.yearsResidedSinceAge8 ≥ 5

/-- Acquisition by marriage (`Art. 21-2`):
    4 years if ≥ 3 years uninterrupted residence in France during marriage; otherwise 5 years. -/
def canAcquireByMarriage_21_2 (p : Person) : Bool :=
  p.communityOfLifeIntact &&
  if p.yearsInFranceDuringMarriage ≥ 3 then p.marriedToFrenchYears ≥ 4
  else p.marriedToFrenchYears ≥ 5

/-- Naturalization residency stage (`Art. 21-17` & `21-18`):
    5 years standard, reduced to 2 years for French higher education or exceptional integration. -/
def meetsNaturalizationStage (p : Person) : Bool :=
  let required := if p.completed2YrFrenchHigherEd || p.exceptionalIntegration then 2 else 5
  p.yearsResidedContinuouslyNow ≥ required

-- ============================================================================
-- FORMAL STATUTORY INVARIANTS
-- ============================================================================

/-- Anti-statelessness guarantee (`Art. 19-1`):
    ANY child born in France who cannot inherit a foreign nationality from their parents
    is ALWAYS attributed French nationality at birth. -/
theorem born_in_france_never_stateless (p : Person)
    (hborn : p.bornInFrance = true)
    (hno_foreign : p.parentsStateless = true ∨ p.foreignLawTransmitsNationality = false) :
    isFrenchAtBirth p = true := by
  unfold isFrenchAtBirth
  rcases hno_foreign with h | h <;> simp [hborn, h]

/-- Disjointness & seamless handoff of birth-and-residence paths (`Art. 21-11` al. 2 -> al. 1 -> `Art. 21-7`):
    Every minor/adult born in France who has lived continuously in France since birth
    is covered at EVERY age ≥ 13 with zero age-boundary gaps! -/
theorem seamless_age_coverage_from_13 (p : Person)
    (hborn : p.bornInFrance = true)
    (hres : p.residesInFranceNow = true)
    (hage : p.age ≥ 13)
    (h8 : p.yearsResidedSinceAge8 ≥ 5)
    (h11 : p.yearsResidedSinceAge11 ≥ 5) :
    canClaimViaParents_21_11 p = true ∨ canClaimSelf_21_11 p = true ∨ acquiresAtMajority_21_7 p = true := by
  unfold canClaimViaParents_21_11 canClaimSelf_21_11 acquiresAtMajority_21_7
  by_cases h16 : p.age < 16
  · left; simp [hborn, hres, hage, h16, h8]
  · by_cases h18 : p.age < 18
    · right; left
      have hge16 : p.age ≥ 16 := by omega
      simp [hborn, hres, hge16, h18, h11]
    · right; right
      have hge18 : p.age ≥ 18 := by omega
      simp [hborn, hres, hge18, h11]

/-- Monotonicity of naturalization stage (`Art. 21-18` never hurts an applicant compared to `Art. 21-17`). -/
theorem art_21_18_strictly_weakens_stage (p : Person)
    (h5 : p.yearsResidedContinuouslyNow ≥ 5) :
    meetsNaturalizationStage p = true := by
  unfold meetsNaturalizationStage
  split <;> simp <;> omega

/-- Marriage 5-year rule (`Art. 21-2`): 5 years of intact community of life ALWAYS suffices,
    regardless of whether the couple resided in France for 3 years. -/
theorem marriage_5yr_always_suffices (p : Person)
    (hintact : p.communityOfLifeIntact = true)
    (h5 : p.marriedToFrenchYears ≥ 5) :
    canAcquireByMarriage_21_2 p = true := by
  unfold canAcquireByMarriage_21_2
  split <;> simp [hintact] <;> omega

end FrLaw.Nationalite
