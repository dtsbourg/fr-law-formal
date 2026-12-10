/-
Level 3 Executable Formalization of French Law:
Code civil — Réserve héréditaire & Quotité disponible
(Art. 913 [LEGIARTI000043982288, since 2021-11-01], Art. 914-1 [LEGIARTI000006433720])

All estate shares are represented in exact TWELFTHS (`12` = 100% of the estate):
  1/2 = 6/12,  1/3 = 4/12,  2/3 = 8/12,  1/4 = 3/12,  3/4 = 9/12.
-/

namespace FrLaw.Succession

/-- Disposable portion (`quotité disponible`) in exact twelfths of the estate (`Art. 913` & `914-1`). -/
def quotiteTwelfths (numChildren : Nat) (hasSurvivingSpouse : Bool) : Nat :=
  match numChildren with
  | 0 => if hasSurvivingSpouse then 9 else 12  -- 3/4 with spouse (`Art. 914-1`), 100% otherwise
  | 1 => 6                                      -- 1/2 (`Art. 913`)
  | 2 => 4                                      -- 1/3 (`Art. 913`)
  | _ => 3                                      -- 1/4 for 3+ children (`Art. 913`)

/-- Forced-heirship reserve (`réserve héréditaire`) in exact twelfths of the estate. -/
def reserveTwelfths (numChildren : Nat) (hasSurvivingSpouse : Bool) : Nat :=
  12 - quotiteTwelfths numChildren hasSurvivingSpouse

-- ============================================================================
-- FORMAL STATUTORY INVARIANTS
-- ============================================================================

/-- Exact estate conservation: `réserve + quotité = 12/12` (100%) for ALL family configurations. -/
theorem estate_conserved (c : Nat) (s : Bool) :
    reserveTwelfths c s + quotiteTwelfths c s = 12 := by
  unfold reserveTwelfths quotiteTwelfths
  rcases c with _ | _ | _ | _ <;> cases s <;> simp

/-- The testator ALWAYS retains at least 1/4 (`3/12`) of the estate as disposable portion. -/
theorem quotite_at_least_quarter (c : Nat) (s : Bool) :
    quotiteTwelfths c s ≥ 3 := by
  unfold quotiteTwelfths
  rcases c with _ | _ | _ | _ <;> cases s <;> simp

/-- Monotonicity: having more children NEVER shrinks the total forced-heirship reserve. -/
theorem reserve_monotone_in_children (c : Nat) (s : Bool) :
    reserveTwelfths c s ≤ reserveTwelfths (c + 1) s := by
  unfold reserveTwelfths quotiteTwelfths
  rcases c with _ | _ | _ | _ <;> cases s <;> simp

/-- Whenever there is at least 1 child, the surviving spouse does NOT alter the reserve (`Art. 914-1`
    only applies "à défaut de descendant"). -/
theorem children_displace_spouse_reserve (c : Nat) (hc : c ≥ 1) :
    reserveTwelfths c true = reserveTwelfths c false := by
  unfold reserveTwelfths quotiteTwelfths
  rcases c with _ | _ | _ | _
  · omega
  · rfl
  · rfl
  · rfl

#eval (reserveTwelfths 0 true, reserveTwelfths 1 false, reserveTwelfths 2 false, reserveTwelfths 5 false)

end FrLaw.Succession
