/-
Level 3 Executable Formalization of French Law:
Code de commerce — Catégories d'entreprises & Désignation d'un commissaire aux comptes
(Art. D. 123-200 [LEGIARTI000049216681, since 2024-03-01], D. 221-5 [LEGIARTI000049216674, since 2024-03-01])

2-of-3 statutory threshold rules over (balanceSheetEuros, netTurnoverEuros, avgEmployees).
-/

namespace FrLaw.TailleEntreprise

structure FirmMetrics where
  bilan : Nat      -- Total du bilan (euros)
  ca : Nat         -- Chiffre d'affaires net HT (euros)
  salaries : Nat   -- Nombre moyen de salariés
  deriving Repr, DecidableEq

/-- Count how many of the 3 statutory thresholds `(bLim, cLim, sLim)` a firm EXCEEDS (`>`). -/
def exceededCount (m : FirmMetrics) (bLim cLim sLim : Nat) : Nat :=
  (if m.bilan > bLim then 1 else 0) +
  (if m.ca > cLim then 1 else 0) +
  (if m.salaries > sLim then 1 else 0)

/-- `Art. D. 123-200 1°`: Micro-entreprise does NOT exceed 2 of (450k €, 900k €, 10 salariés). -/
def isMicro (m : FirmMetrics) : Bool :=
  exceededCount m 450000 900000 10 < 2

/-- `Art. D. 123-200 2°`: Petite entreprise does NOT exceed 2 of (7.5M €, 15M €, 50 salariés). -/
def isSmall (m : FirmMetrics) : Bool :=
  exceededCount m 7500000 15000000 50 < 2

/-- `Art. D. 123-200`: Moyenne entreprise does NOT exceed 2 of (25M €, 50M €, 250 salariés). -/
def isMedium (m : FirmMetrics) : Bool :=
  exceededCount m 25000000 50000000 250 < 2

/-- `Art. D. 221-5`: Mandatory statutory auditor (commissaire aux comptes) if firm EXCEEDS ≥ 2 of (5M €, 10M €, 50 salariés). -/
def requiresAuditor (m : FirmMetrics) : Bool :=
  exceededCount m 5000000 10000000 50 ≥ 2

inductive FirmCategory where
  | micro | small | medium | large
  deriving Repr, DecidableEq

def classify (m : FirmMetrics) : FirmCategory :=
  if isMicro m then .micro
  else if isSmall m then .small
  else if isMedium m then .medium
  else .large

-- ============================================================================
-- FORMAL STATUTORY INVARIANTS & INTERACTION PROOFS
-- ============================================================================

/-- Strict nesting: every micro-entreprise is automatically within the petite-entreprise thresholds. -/
theorem micro_implies_small (m : FirmMetrics) (h : isMicro m = true) :
    isSmall m = true := by
  unfold isMicro isSmall exceededCount at *
  simp only [decide_eq_true_eq] at *
  split at h <;> split at h <;> split at h <;>
  split <;> split <;> split <;> omega

/-- Strict nesting: every petite-entreprise is automatically within the moyenne-entreprise thresholds. -/
theorem small_implies_medium (m : FirmMetrics) (h : isSmall m = true) :
    isMedium m = true := by
  unfold isSmall isMedium exceededCount at *
  simp only [decide_eq_true_eq] at *
  split at h <;> split at h <;> split at h <;>
  split <;> split <;> split <;> omega

/-- A micro-entreprise NEVER triggers the mandatory statutory auditor under `D. 221-5`. -/
theorem micro_never_needs_auditor (m : FirmMetrics) (h : isMicro m = true) :
    requiresAuditor m = false := by
  unfold isMicro requiresAuditor exceededCount at *
  simp only [decide_eq_true_eq, decide_eq_false_iff_not] at *
  split at h <;> split at h <;> split at h <;>
  split <;> split <;> split <;> omega

/-- Cross-article interaction (`D. 123-200` vs `D. 221-5`, both updated March 1, 2024):
    Because `D. 123-200` raised "petite entreprise" to (7.5M €, 15M €, 50) while `D. 221-5`
    set the auditor threshold to (5M €, 10M €, 50), a firm can be classified as a "petite entreprise"
    AND STILL be legally required to appoint a commissaire aux comptes! -/
theorem small_firm_can_still_need_auditor :
    let m : FirmMetrics := ⟨6000000, 12000000, 30⟩
    classify m = .small ∧ requiresAuditor m = true := by
  decide

#eval (classify ⟨6000000, 12000000, 30⟩, requiresAuditor ⟨6000000, 12000000, 30⟩)

end FrLaw.TailleEntreprise
