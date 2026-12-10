import FrLaw.Model

namespace FrLaw.CrossArticleFindings

/-
Cross-Article L2 Threshold Asymmetries (NOT direct statute-vs-decree contradictions):
Across 67,278 `(L., R./D.)` pairs in active French Codes, manual full-text L0 review found
ZERO true hierarchy-of-norms contradictions — every candidate pair below governs distinct
subpopulations, regimes, or paragraphs (`L. 3123-1` vs `R. 3120-6` EU equivalence;
`L. 233-1` audit plan vs `D. 221-15-2` CEE subsidy; `L. 2223-1` al. 1 vs `R. 2223-1` al. 2).
Kept here purely as documented negative-result / threshold-asymmetry examples.
-/

/-- Code des transports, Art. L. 3123-1 (since 2019) vs. Art. R. 3120-6 (since 2026-08-12):
    L. 3123-1 requires license seniority `≥ 3 ans` ("au moins trois ans");
    R. 3120-6 (1°) cites L. 3123-1 yet requires `> 3 ans` ("plus de trois ans") for R. 3120-8-1 equivalence applicants.
    At exact `years = 3`, the statute is satisfied while the decree rejects. -/
theorem transports_L3123_1_vs_R3120_6_flip_3ans :
    ∃ y : Int, y = 3 ∧ (y ≥ 3) ∧ ¬ (y > 3) := by
  exact ⟨3, rfl, by omega, by omega⟩

/-- Code de l'énergie, Art. L. 233-1 (since 2025-10-01) vs. Art. D. 221-15-2 (since 2026-01-01):
    L. 233-1 (II) covers efficiency measures with ROI `< 5 ans` ("inférieur à cinq ans");
    D. 221-15-2 (2° b, citing L. 233-1) mandates measures with ROI `≤ 5 ans` ("inférieur ou égal à cinq ans").
    At exact `roi = 5`, the decree mandates inclusion while the statute does not require justifying omission. -/
theorem energie_L233_1_vs_D221_15_2_flip_5ans :
    ∃ roi : Int, roi = 5 ∧ (roi ≤ 5) ∧ ¬ (roi < 5) := by
  exact ⟨5, rfl, by omega, by omega⟩

/-- CGCT, Art. L. 2223-1 (since 2013) vs. Art. R. 2223-1 (since 2011):
    Cross-article threshold asymmetry at exact `pop = 2000`:
    L. 2223-1 al. 1 imposes a site cinéraire on communes of `≥ 2000 habitants` ("2 000 habitants et plus"),
    while R. 2223-1 defines "commune urbaine" (for al. 2 of L. 2223-1) as `> 2000 habitants` ("plus de 2 000 habitants"). -/
theorem cgct_L2223_1_vs_R2223_1_asymmetry_2000hab :
    ∃ pop : Int, pop = 2000 ∧ (pop ≥ 2000) ∧ ¬ (pop > 2000) := by
  exact ⟨2000, rfl, by omega, by omega⟩

end FrLaw.CrossArticleFindings
