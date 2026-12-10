/-
Level 3 Executable Formalization of French Law:
Code électoral — Scrutin municipal de liste à deux tours & Prime majoritaire
(Art. L. 260, L. 262 [LEGIARTI000051645279, since 2026-03-15], L. 264 [LEGIARTI000006353613])
-/

namespace FrLaw.ScrutinMunicipal

/-- Majority bonus seats (`Art. L. 262 I`):
    Half of `totalSeats`, rounded UP if `totalSeats > 4`, rounded DOWN if `totalSeats < 4`
    (when `totalSeats = 4`, `4 / 2 = 2` is exact). -/
def majorityBonus (totalSeats : Nat) : Nat :=
  if totalSeats > 4 then (totalSeats + 1) / 2
  else totalSeats / 2

/-- Remaining seats allocated proportionally via D'Hondt (`plus forte moyenne`, `Art. L. 262 I`). -/
def proportionalSeats (totalSeats : Nat) : Nat :=
  totalSeats - majorityBonus totalSeats

/-- Whether a list wins outright in Round 1 (strictly > 50% of valid votes cast, `Art. L. 262 I`). -/
def winsRound1 (listVotes totalValidVotes : Nat) : Bool :=
  listVotes * 2 > totalValidVotes

/-- Whether a list qualifies to stand in Round 2 (≥ 10% of valid votes cast, `Art. L. 264`). -/
def qualifiesRound2 (listVotes totalValidVotes : Nat) : Bool :=
  totalValidVotes > 0 && listVotes * 10 ≥ totalValidVotes

/-- Whether a list qualifies to merge/fuse onto a Round 2 list (≥ 5% of valid votes cast, `Art. L. 264`). -/
def qualifiesFusion (listVotes totalValidVotes : Nat) : Bool :=
  totalValidVotes > 0 && listVotes * 20 ≥ totalValidVotes

/-- Minimum and maximum number of candidates on a list (`Art. L. 260`): `[totalSeats, totalSeats + 2]`. -/
def validListSize (candidates totalSeats : Nat) : Bool :=
  candidates ≥ totalSeats && candidates ≤ totalSeats + 2

-- ============================================================================
-- FORMAL STATUTORY INVARIANTS
-- ============================================================================

/-- Exact seat conservation: `majorityBonus + proportionalSeats = totalSeats` for ALL council sizes. -/
theorem seats_conserved (n : Nat) :
    majorityBonus n + proportionalSeats n = n := by
  simp only [proportionalSeats, majorityBonus]
  split <;> omega

/-- For any council with `≥ 4` seats, the winning list ALWAYS receives at least half the seats
    from the majority bonus alone (`Art. L. 262 I`). -/
theorem majority_bonus_at_least_half (n : Nat) (hn : n ≥ 4) :
    majorityBonus n * 2 ≥ n := by
  unfold majorityBonus
  split <;> omega

/-- For any odd-sized council with `> 4` seats (the standard French municipal council sizes: 7, 11, 15, 19, 23, 27, 29, 33...),
    the majority bonus alone guarantees a STRICT absolute majority (`bonus * 2 > n`). -/
theorem odd_council_strict_majority (n : Nat) (hn : n > 4) (hodd : n % 2 = 1) :
    majorityBonus n * 2 > n := by
  unfold majorityBonus
  simp only [hn, ↓reduceIte]
  omega

/-- Hierarchy of Round 2 thresholds (`Art. L. 264`):
    Any list that qualifies for Round 2 (`≥ 10%`) automatically qualifies for list fusion (`≥ 5%`). -/
theorem round2_implies_fusion (v t : Nat) (h : qualifiesRound2 v t = true) :
    qualifiesFusion v t = true := by
  unfold qualifiesRound2 qualifiesFusion at *
  simp only [Bool.and_eq_true, decide_eq_true_eq] at *
  exact ⟨h.1, by omega⟩

/-- At most ONE list can win outright in Round 1 (two distinct lists cannot both exceed 50%). -/
theorem at_most_one_round1_winner (v1 v2 total : Nat) (hsum : v1 + v2 ≤ total) :
    ¬ (winsRound1 v1 total = true ∧ winsRound1 v2 total = true) := by
  unfold winsRound1
  simp only [decide_eq_true_eq]
  omega

#eval (majorityBonus 29, proportionalSeats 29, majorityBonus 3, proportionalSeats 3)

end FrLaw.ScrutinMunicipal
