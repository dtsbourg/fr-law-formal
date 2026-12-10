/-
Level 3 Executable Formalization of French Law:
Code de la propriété intellectuelle — Durée du droit d'auteur
(Art. L. 123-1 [LEGIARTI000006278937], L. 123-2 [LEGIARTI000006278939],
 L. 123-3 [LEGIARTI000006278941], L. 123-4 [LEGIARTI000006278943])

Protection lasts through December 31 of the expiration year (`year + 70`, or `pubYear + 25`
for late-disclosed posthumous works).
-/

namespace FrLaw.DroitAuteur

/-- Standard individual work (`Art. L. 123-1`): expires Dec 31 of `deathYear + 70`. -/
def individualExpiryYear (deathYear : Nat) : Nat :=
  deathYear + 70

/-- Collaborative work (`Art. L. 123-2`): 70 years after the death of the LAST surviving co-author. -/
def collaborativeExpiryYear (coAuthorDeathYears : List Nat) : Nat :=
  coAuthorDeathYears.foldl max 0 + 70

/-- Anonymous, pseudonymous, or collective work (`Art. L. 123-3`): 70 years from publication year. -/
def collectiveExpiryYear (publicationYear : Nat) : Nat :=
  publicationYear + 70

/-- Posthumous work (`Art. L. 123-4`):
    If disclosed during the standard 70-year post-mortem period (`pubYear ≤ deathYear + 70`),
    expires at `deathYear + 70`; if disclosed AFTER expiry (`pubYear > deathYear + 70`),
    grants a fresh 25-year exclusive term (`pubYear + 25`). -/
def posthumousExpiryYear (deathYear publicationYear : Nat) : Nat :=
  if publicationYear ≤ deathYear + 70 then deathYear + 70
  else publicationYear + 25

-- ============================================================================
-- FORMAL STATUTORY INVARIANTS & QUIRKS
-- ============================================================================

/-- Helper: `foldl max` is always ≥ its initial accumulator. -/
private theorem foldl_max_ge_init (xs : List Nat) (acc : Nat) :
    acc ≤ xs.foldl max acc := by
  induction xs generalizing acc with
  | nil => exact Nat.le_refl _
  | cons x rest ih =>
    simp only [List.foldl_cons]
    exact Nat.le_trans (Nat.le_max_left acc x) (ih (max acc x))

/-- Helper: `foldl max` is ≥ every element of the list. -/
private theorem foldl_max_ge_mem (xs : List Nat) (acc y : Nat) (hy : y ∈ xs) :
    y ≤ xs.foldl max acc := by
  induction xs generalizing acc with
  | nil => cases hy
  | cons x rest ih =>
    simp only [List.foldl_cons]
    rcases List.mem_cons.mp hy with rfl | hrest
    · exact Nat.le_trans (Nat.le_max_right acc y) (foldl_max_ge_init rest (max acc y))
    · exact ih (max acc x) hrest

/-- Collaborative protection (`Art. L. 123-2`): a collaborative work NEVER enters the public domain
    before ANY co-author's individual 70-year term has expired. -/
theorem collaborative_ge_any_coauthor (deaths : List Nat) (d : Nat) (hd : d ∈ deaths) :
    individualExpiryYear d ≤ collaborativeExpiryYear deaths := by
  unfold individualExpiryYear collaborativeExpiryYear
  have h := foldl_max_ge_mem deaths 0 d hd
  omega

/-- Posthumous revival (`Art. L. 123-4`): a work published 1 year AFTER the 70-year post-mortem
    term expires gets a fresh 25-year monopoly (ending at `deathYear + 96`), strictly longer
    than if it had been published 1 year earlier (ending at `deathYear + 70`)! -/
theorem posthumous_late_disclosure_revives_25yr (deathYear : Nat) :
    posthumousExpiryYear deathYear (deathYear + 71) = deathYear + 96 ∧
    posthumousExpiryYear deathYear (deathYear + 70) = deathYear + 70 := by
  unfold posthumousExpiryYear
  constructor
  · have h : ¬ (deathYear + 71 ≤ deathYear + 70) := by omega
    simp only [h, ↓reduceIte]
  · simp

#eval (individualExpiryYear 1950, collaborativeExpiryYear [1950, 1985, 1972], posthumousExpiryYear 1950 2021)

end FrLaw.DroitAuteur
