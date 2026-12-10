import FrLaw.Model

namespace FrLaw.Findings

/- Automatically generated formal L2 theorems verified by Lean 4 (`decide` / `omega`). -/

/-- Code de commerce, Art. R752-6 (LEGIARTI000046423477): x = 300 m2 uncovered between ['-'] and ['-', '-'] -/
theorem bracket_gap_LEGIARTI000046423477_300 : ∃ x : Int, x = 300 ∧ ¬ ((x > 300) ∨ (x < 300) ∨ (x > 300)) := by
  exact ⟨300, rfl, by omega⟩

/-- Code de la consommation, Art. D412-50 (LEGIARTI000048180184): date = 28 juin 2025 (20250628) uncovered between strict `<` and `>` -/
theorem date_gap_LEGIARTI000048180184_20250628 : ∃ x : Int, x = 20250628 ∧ ¬ ((x < 20250628) ∨ (x < 20250628) ∨ (x > 20250628)) := by
  exact ⟨20250628, rfl, by omega⟩

/-- Code de la propriété intellectuelle, Art. R514-6 (LEGIARTI000006280350): date = 15 septembre 1992 (19920915) uncovered between strict `<` and `>` -/
theorem date_gap_LEGIARTI000006280350_19920915 : ∃ x : Int, x = 19920915 ∧ ¬ ((x < 19920915) ∨ (x < 19920915) ∨ (x > 19920915)) := by
  exact ⟨19920915, rfl, by omega⟩

/-- Code général des collectivités territoriales, Art. L1111-9-1 (LEGIARTI000045210209): x = 30000 habitants uncovered between ['4°'] and ['3°', '5°'] -/
theorem bracket_gap_LEGIARTI000045210209_30000 : ∃ x : Int, x = 30000 ∧ ¬ ((x > 30000) ∨ (x < 30000) ∨ (x > 30000) ∨ (x < 3500)) := by
  exact ⟨30000, rfl, by omega⟩

/-- Code général des collectivités territoriales, Art. D3142-1 (LEGIARTI000006397296): x = 2000 habitants uncovered between ['1°'] and ['2°'] -/
theorem bracket_gap_LEGIARTI000006397296_2000 : ∃ x : Int, x = 2000 ∧ ¬ ((x < 2000 ∧ x < 2000) ∨ (x > 2000 ∧ x > 2000)) := by
  exact ⟨2000, rfl, by omega⟩

/-- Code général des collectivités territoriales, Art. R2336-3 (LEGIARTI000027375982): x = 10000 euros uncovered between ['1°'] and ['2°'] -/
theorem bracket_gap_LEGIARTI000027375982_10000 : ∃ x : Int, x = 10000 ∧ ¬ ((x < 10000) ∨ (x > 10000)) := by
  exact ⟨10000, rfl, by omega⟩

/-- Code général des collectivités territoriales, Art. R2336-6 (LEGIARTI000027375968): x = 10000 euros uncovered between ['1°'] and ['2°'] -/
theorem bracket_gap_LEGIARTI000027375968_10000 : ∃ x : Int, x = 10000 ∧ ¬ ((x < 10000) ∨ (x > 10000)) := by
  exact ⟨10000, rfl, by omega⟩

/-- Code général des collectivités territoriales, Art. D1111-2 (LEGIARTI000046756142): x = 30000 habitants uncovered between ['b)'] and ['c)'] -/
theorem bracket_gap_LEGIARTI000046756142_30000 : ∃ x : Int, x = 30000 ∧ ¬ ((x < 30000) ∨ (x > 30000) ∨ (x < 3500)) := by
  exact ⟨30000, rfl, by omega⟩

/-- Code général des collectivités territoriales, Art. Rubrique 1 (LEGIARTI000049914040): date = 1er janvier 1956 (19560101) uncovered between strict `<` and `>` -/
theorem date_gap_LEGIARTI000049914040_19560101 : ∃ x : Int, x = 19560101 ∧ ¬ ((x < 19560101) ∨ (x > 19560101)) := by
  exact ⟨19560101, rfl, by omega⟩

/-- Code rural et de la pêche maritime, Art. R781-63 (LEGIARTI000053336832): date = 1er janvier 1964 (19640101) uncovered between strict `<` and `>` -/
theorem date_gap_LEGIARTI000053336832_19640101 : ∃ x : Int, x = 19640101 ∧ ¬ ((x < 19640101) ∨ (x > 19640101)) := by
  exact ⟨19640101, rfl, by omega⟩

/-- Code des pensions militaires d'invalidité et des victimes de la guerre., Art. R343-2 (LEGIARTI000033819198): date = 16 juin 1940 (19400616) uncovered between strict `<` and `>` -/
theorem date_gap_LEGIARTI000033819198_19400616 : ∃ x : Int, x = 19400616 ∧ ¬ ((x < 19400616) ∨ (x > 19400616)) := by
  exact ⟨19400616, rfl, by omega⟩

/-- Code de l'environnement, Art. R581-2 (LEGIARTI000006839681): x = 2000 habitants uncovered between ['1°'] and ['2°'] -/
theorem bracket_gap_LEGIARTI000006839681_2000 : ∃ x : Int, x = 2000 ∧ ¬ ((x < 2000) ∨ (x > 2000) ∨ (x > 10000)) := by
  exact ⟨2000, rfl, by omega⟩

/-- Code de l'environnement, Art. R543-21 (LEGIARTI000027298318): date = 1er janvier 1976 (19760101) uncovered between strict `<` and `>` -/
theorem date_gap_LEGIARTI000027298318_19760101 : ∃ x : Int, x = 19760101 ∧ ¬ ((x < 19760101) ∨ (x > 19760101 ∧ x < 19810101)) := by
  exact ⟨19760101, rfl, by omega⟩

/-- Code de l'environnement, Art. R543-21 (LEGIARTI000027298318): date = 1er janvier 1981 (19810101) uncovered between strict `<` and `>` -/
theorem date_gap_LEGIARTI000027298318_19810101 : ∃ x : Int, x = 19810101 ∧ ¬ ((x > 19760101 ∧ x < 19810101) ∨ (x > 19810101)) := by
  exact ⟨19810101, rfl, by omega⟩

/-- Code de l'énergie, Art. D111-63 (LEGIARTI000034381212): x = 24 heures matches both ['a)', '2°'] -/
theorem bracket_overlap_LEGIARTI000034381212_24 : ∃ x : Int, x = 24 ∧ (x ≤ 24) ∧ (x ≥ 24) := by
  exact ⟨24, rfl, by omega, by omega⟩

end FrLaw.Findings
