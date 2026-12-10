/-
Level 3 Executable Formalization of French Law:
Code de la route — Le Permis à points
(Art. L. 223-1, L. 223-2, L. 223-6, R. 223-1, R. 223-2, R. 223-4, R. 223-8)

All constants and transitions are traced directly to active DILA LEGI articles:
- L. 223-1 (LEGIARTI000036749888): initial capital M/2, probationary period (3y / 2y AAC),
  annual bonus (M/6 / M/4), invalidation at 0 points, exclusion of L. 223-6 al. 1 during probation.
- L. 223-2 (LEGIARTI000006840957) & R. 223-2 (LEGIARTI000006841413):
  délit = M/2 (6), contravention ≤ M/2 (6), simultaneous cumul cap = 2M/3 (8).
- L. 223-6 (LEGIARTI000023718484) & R. 223-4 (LEGIARTI000031823467) & R. 223-8 (LEGIARTI000053304270):
  6-month 1-point recovery, 2y/3y full recovery, awareness course (+4 pts, 1/yr),
  mandatory course if probationary loss ≥ M/4 (3 pts).
-/

namespace FrLaw.PermisAPoints

/-- Maximum statutory points (`R. 223-1`). -/
def MAX_POINTS : Nat := 12

/-- Initial probationary capital = M / 2 = 6 (`L. 223-1` al. 2). -/
def INIT_PROBATION_POINTS : Nat := MAX_POINTS / 2

/-- Simultaneous infraction cumulative cap = 2M / 3 = 8 (`L. 223-2 III`, `R. 223-2`). -/
def SIMULTANEOUS_CAP : Nat := (2 * MAX_POINTS) / 3

/-- Mandatory probationary course threshold = M / 4 = 3 (`L. 223-6` al. 4, `R. 223-4`). -/
def MANDATORY_STAGE_THRESHOLD : Nat := MAX_POINTS / 4

/-- Points recovered by an awareness course (`R. 223-8 II`). -/
def STAGE_RECOVERY : Nat := 4

inductive ProbationTrack where
  | standard  -- 36 months, +2 pts/year (`L. 223-1` al. 2)
  | aac       -- 24 months, +3 pts/year (`L. 223-1` al. 2, apprentissage anticipé)
  deriving Repr, DecidableEq

def probationMonths : ProbationTrack → Nat
  | .standard => 36
  | .aac      => 24

def annualProbationBonus : ProbationTrack → Nat
  | .standard => MAX_POINTS / 6  -- 2
  | .aac      => MAX_POINTS / 4  -- 3

inductive OffenseSeverity where
  | contr123 (pts : Nat)  -- 1st–3rd class contravention (2-year full recovery, `L. 223-6` al. 1)
  | contr45  (pts : Nat)  -- 4th–5th class contravention (3-year full recovery, `L. 223-6` al. 2)
  | delit                 -- Délit: always M/2 = 6 pts, 3-year full recovery (`L. 223-2 I`, `L. 223-6` al. 2)
  deriving Repr, DecidableEq

/-- Statutory point loss for a single offense (`L. 223-2 I–II`). -/
def offensePoints : OffenseSeverity → Nat
  | .contr123 p => min p (MAX_POINTS / 2)
  | .contr45  p => min p (MAX_POINTS / 2)
  | .delit      => MAX_POINTS / 2

def requiresThreeYearRecovery : OffenseSeverity → Bool
  | .contr123 _ => false
  | .contr45  _ => true
  | .delit      => true

/-- Cumulative point loss for simultaneous offenses (`L. 223-2 III`, `R. 223-2`). -/
def simultaneousDeduction (offenses : List OffenseSeverity) : Nat :=
  min SIMULTANEOUS_CAP (offenses.foldl (fun acc o => acc + offensePoints o) 0)

structure DriverState where
  points : Nat
  ceiling : Nat                     -- Current statutory max (starts at 6 in probation, up to 12)
  track : ProbationTrack
  monthsSinceLicense : Nat
  inProbation : Bool
  hadProbationOffense : Bool        -- Any point-losing offense during probation freezes annual bonus (`L. 223-1` al. 2)
  monthsSinceLastOffense : Nat
  lastOffensePts : Nat              -- Used for 6-month 1-point recovery (`L. 223-6` al. 3)
  lastOffenseNeeds3Yr : Bool        -- 2y vs 3y recovery (`L. 223-6` al. 1–2)
  monthsSinceLastStage : Option Nat -- At most 1 stage per 12 months (`L. 223-6` al. 4)
  mandatoryStagePending : Bool      -- Triggered if probationary deduction ≥ 3 pts (`R. 223-4`)
  deriving Repr, DecidableEq

def DriverState.isValid (s : DriverState) : Bool :=
  s.points > 0

/-- Initial state upon obtaining a new French driver's license (`L. 223-1` al. 2). -/
def initNewDriver (t : ProbationTrack) : DriverState :=
  { points := INIT_PROBATION_POINTS
    ceiling := INIT_PROBATION_POINTS
    track := t
    monthsSinceLicense := 0
    inProbation := true
    hadProbationOffense := false
    monthsSinceLastOffense := 0
    lastOffensePts := 0
    lastOffenseNeeds3Yr := false
    monthsSinceLastStage := none
    mandatoryStagePending := false }

/-- Initial state for an experienced driver with full 12 points. -/
def initFullDriver : DriverState :=
  { points := MAX_POINTS
    ceiling := MAX_POINTS
    track := .standard
    monthsSinceLicense := 36
    inProbation := false
    hadProbationOffense := false
    monthsSinceLastOffense := 0
    lastOffensePts := 0
    lastOffenseNeeds3Yr := false
    monthsSinceLastStage := none
    mandatoryStagePending := false }

inductive Event where
  | advanceMonths (m : Nat)
  | commitOffenses (offenses : List OffenseSeverity)
  | completeStage
  deriving Repr, DecidableEq

/-- Apply a single statutory transition (`L. 223-1`, `L. 223-2`, `L. 223-6`, `R. 223-2`, `R. 223-4`, `R. 223-8`). -/
def step (s : DriverState) (e : Event) : DriverState :=
  -- Art. L. 223-1 al. 3: "Lorsque le nombre de points est nul, le permis perd sa validité."
  -- An invalidated license cannot recover points; it is an absorbing state.
  if s.points == 0 then s
  else match e with
  | .commitOffenses offenses =>
      let loss := simultaneousDeduction offenses
      if loss == 0 then s
      else
        let newPts := s.points - loss
        let needs3 := offenses.any requiresThreeYearRecovery
        let mandatory := s.mandatoryStagePending || (s.inProbation && loss ≥ MANDATORY_STAGE_THRESHOLD)
        { s with
          points := newPts
          hadProbationOffense := s.hadProbationOffense || s.inProbation
          monthsSinceLastOffense := 0
          lastOffensePts := loss
          lastOffenseNeeds3Yr := needs3
          mandatoryStagePending := mandatory }

  | .completeStage =>
      -- Art. L. 223-6 al. 4 & R. 223-8 II: +4 pts capped at current ceiling, max 1 stage per 12 months.
      let eligible := match s.monthsSinceLastStage with
        | none   => true
        | some m => m ≥ 12
      if !eligible then s
      else
        { s with
          points := min s.ceiling (s.points + STAGE_RECOVERY)
          monthsSinceLastStage := some 0
          mandatoryStagePending := false }

  | .advanceMonths m =>
      let newLicMonths := s.monthsSinceLicense + m
      let newOffMonths := s.monthsSinceLastOffense + m
      let newStageMonths := s.monthsSinceLastStage.map (· + m)
      let probLimit := probationMonths s.track
      let stillProb := newLicMonths < probLimit

      -- Probationary annual bonus (`L. 223-1` al. 2): only if zero offenses during probation.
      let oldYears := min (s.monthsSinceLicense / 12) (probLimit / 12)
      let newYears := min (newLicMonths / 12) (probLimit / 12)
      let bonusYears := if s.hadProbationOffense then 0 else newYears - oldYears
      let bonusPts := bonusYears * annualProbationBonus s.track
      let newCeiling :=
        if !stillProb then MAX_POINTS
        else min MAX_POINTS (s.ceiling + bonusPts)
      let ptsAfterProb := min newCeiling (s.points + bonusPts)

      -- 6-month 1-point recovery (`L. 223-6` al. 3)
      let ptsAfter6m :=
        if s.lastOffensePts == 1 && s.monthsSinceLastOffense < 6 && newOffMonths ≥ 6 then
          min newCeiling (ptsAfterProb + 1)
        else ptsAfterProb

      -- 2-year / 3-year full restoration (`L. 223-6` al. 1–2 & `L. 223-1` al. 5)
      -- Note: L. 223-1 al. 5 excludes the 2-year restoration (L. 223-6 al. 1) during probation!
      let fullRecoveryNeeded := if s.lastOffenseNeeds3Yr then 36 else 24
      let canFullRecover :=
        s.lastOffensePts > 0 &&
        newOffMonths ≥ fullRecoveryNeeded &&
        (s.lastOffenseNeeds3Yr || !stillProb)
      let finalPts := if canFullRecover then newCeiling else ptsAfter6m

      { s with
        points := finalPts
        ceiling := newCeiling
        monthsSinceLicense := newLicMonths
        inProbation := stillProb
        monthsSinceLastOffense := newOffMonths
        lastOffensePts := if canFullRecover then 0 else s.lastOffensePts
        monthsSinceLastStage := newStageMonths }

def runTrace (s : DriverState) (events : List Event) : DriverState :=
  events.foldl step s

-- ============================================================================
-- FORMAL STATUTORY INVARIANTS & EDGE-CASE PROOFS
-- ============================================================================

/-- Safety invariant: `points ≤ ceiling ≤ 12` is preserved by every single transition. -/
theorem step_preserves_bounds (s : DriverState) (e : Event)
    (h1 : s.points ≤ s.ceiling) (h2 : s.ceiling ≤ MAX_POINTS) :
    (step s e).points ≤ (step s e).ceiling ∧ (step s e).ceiling ≤ MAX_POINTS := by
  unfold step
  by_cases hz : s.points = 0
  · simp [hz, h2]
  · simp only [beq_iff_eq, hz, ↓reduceIte]
    cases e with
    | commitOffenses offs =>
      dsimp only
      by_cases hl : simultaneousDeduction offs = 0
      · simp [hl, h1, h2]
      · simp only [hl, ↓reduceIte]
        exact ⟨by omega, h2⟩
    | completeStage =>
      dsimp only
      cases hm : s.monthsSinceLastStage with
      | none => simp [Nat.min_le_left, h2]
      | some k =>
        by_cases hk : k ≥ 12
        · simp [hk, Nat.min_le_left, h2]
        · simp [hk, h1, h2]
    | advanceMonths m =>
      dsimp only
      constructor
      · cases s.lastOffenseNeeds3Yr <;> simp only [Bool.false_eq_true, ↓reduceIte] <;> split
        · exact Nat.le_refl _
        · split <;> exact Nat.min_le_left _ _
        · exact Nat.le_refl _
        · split <;> exact Nat.min_le_left _ _
      · split
        · exact Nat.le_refl _
        · exact Nat.min_le_left _ _

/-- Universal trace safety: across ANY sequence of events, `points ≤ ceiling ≤ 12`. -/
theorem trace_preserves_bounds (s : DriverState) (es : List Event)
    (h1 : s.points ≤ s.ceiling) (h2 : s.ceiling ≤ MAX_POINTS) :
    (runTrace s es).points ≤ (runTrace s es).ceiling ∧ (runTrace s es).ceiling ≤ MAX_POINTS := by
  induction es generalizing s with
  | nil => exact ⟨h1, h2⟩
  | cons e rest ih =>
    have ⟨h1', h2'⟩ := step_preserves_bounds s e h1 h2
    exact ih (step s e) h1' h2'

/-- Invalidation (`points = 0`, `L. 223-1` al. 3) is permanently absorbing across ANY future events. -/
theorem invalidation_is_absorbing (s : DriverState) (es : List Event) (h0 : s.points = 0) :
    (runTrace s es).points = 0 := by
  induction es generalizing s with
  | nil => exact h0
  | cons e rest ih =>
    have hstep : step s e = s := by simp [step, h0]
    rw [runTrace, List.foldl_cons, hstep]
    exact ih s h0

/-- A clean standard probationary driver reaches exact 12 points after 36 months (`6 -> 8 -> 10 -> 12`). -/
theorem standard_probation_clean_reaches_12 :
    (runTrace (initNewDriver .standard) [.advanceMonths 12, .advanceMonths 12, .advanceMonths 12]).points = 12 := by
  decide

/-- A clean AAC probationary driver reaches exact 12 points after 24 months (`6 -> 9 -> 12`). -/
theorem aac_probation_clean_reaches_12 :
    (runTrace (initNewDriver .aac) [.advanceMonths 12, .advanceMonths 12]).points = 12 := by
  decide

/-- A brand-new probationary driver loses their license IMMEDIATELY on a single délit (`L. 223-2 I`). -/
theorem single_delit_invalidates_new_probationary (t : ProbationTrack) :
    (step (initNewDriver t) (.commitOffenses [.delit])).isValid = false := by
  cases t <;> decide

/-- Statutory edge case: a single délit on a new probationary driver simultaneously invalidates the
    license (`points = 0`) AND triggers `mandatoryStagePending = true` (`R. 223-4`), even though
    completing the stage can never restore an invalidated license! -/
theorem probationary_delit_triggers_useless_mandatory_stage :
    let s1 := step (initNewDriver .standard) (.commitOffenses [.delit])
    s1.points = 0 ∧ s1.mandatoryStagePending = true ∧ (step s1 .completeStage).points = 0 := by
  decide

/-- A full 12-point driver can NEVER lose their license from ANY simultaneous multi-infraction event
    (`L. 223-2 III` & `R. 223-2` cap at 8 points, always leaving ≥ 4 points). -/
theorem simultaneous_cap_protects_full_driver (offs : List OffenseSeverity) :
    (step initFullDriver (.commitOffenses offs)).points ≥ 4 := by
  have hcap : simultaneousDeduction offs ≤ SIMULTANEOUS_CAP := Nat.min_le_left _ _
  simp only [step, initFullDriver, MAX_POINTS, SIMULTANEOUS_CAP] at *
  by_cases h0 : simultaneousDeduction offs = 0
  · simp [h0]
  · simp [h0]; omega

/-- Probationary ceiling freeze (`L. 223-1` al. 2): even a single 1-point offense in year 1
    freezes the probationary ceiling at 6 (even after the 1 point is recovered at 6 months),
    so after 24 months the driver has only 6 points instead of 10! -/
theorem probation_1pt_offense_freezes_ceiling :
    let clean := runTrace (initNewDriver .standard) [.advanceMonths 24]
    let with1pt := runTrace (initNewDriver .standard)
      [.advanceMonths 6, .commitOffenses [.contr123 1], .advanceMonths 6, .advanceMonths 12]
    clean.points = 10 ∧ with1pt.points = 6 ∧ with1pt.ceiling = 6 := by
  decide

-- Executable demonstrations
#eval runTrace (initNewDriver .standard) [.advanceMonths 12, .commitOffenses [.contr45 4], .completeStage, .advanceMonths 24]
#eval runTrace initFullDriver [.commitOffenses [.delit, .delit, .contr45 4]]

end FrLaw.PermisAPoints
