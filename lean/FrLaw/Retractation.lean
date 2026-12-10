/-
Level 3 Executable Formalization of French Law:
Code de la consommation — Droit de rétractation & Garantie légale de conformité
(Art. L. 221-18, L. 221-20 [LEGIARTI000044563199], L. 221-24, L. 217-3, L. 217-7)
-/

namespace FrLaw.Retractation

/-- Standard withdrawal period in days (`Art. L. 221-18`). -/
def BASE_WITHDRAWAL_DAYS : Nat := 14

/-- Statutory extension in days when pre-contractual info is omitted (`Art. L. 221-20` al. 1: 12 months ≈ 365 days). -/
def EXTENSION_DAYS : Nat := 365

/-- Statutory withdrawal deadline (in days from receipt/conclusion, `Art. L. 221-18` & `L. 221-20`).
    `infoProvidedDay = none` means info was never provided; `some d` means provided on day `d`. -/
def withdrawalDeadlineDays (infoProvidedDay : Option Nat) : Nat :=
  match infoProvidedDay with
  | some d =>
      if d == 0 then BASE_WITHDRAWAL_DAYS
      else if d ≤ BASE_WITHDRAWAL_DAYS + EXTENSION_DAYS then d + BASE_WITHDRAWAL_DAYS
      else BASE_WITHDRAWAL_DAYS + EXTENSION_DAYS
  | none =>
      BASE_WITHDRAWAL_DAYS + EXTENSION_DAYS

/-- Legal conformity warranty duration in months (`Art. L. 217-3`).
    For digital goods with continuous supply > 24 months, equals `supplyMonths`; otherwise `24`. -/
def conformityWarrantyMonths (digitalSupplyMonths : Option Nat) : Nat :=
  match digitalSupplyMonths with
  | none   => 24
  | some m => if m > 24 then m else 24

/-- Burden-of-proof presumption duration in months (`Art. L. 217-7`):
    24 months for new goods (or `m` if continuous digital supply > 24m), 12 months for used goods (`biens d'occasion`). -/
def presumptionMonths (isUsedGood : Bool) (digitalSupplyMonths : Option Nat) : Nat :=
  match digitalSupplyMonths with
  | some m => if m > 24 then m else 24
  | none   => if isUsedGood then 12 else 24

-- ============================================================================
-- FORMAL STATUTORY INVARIANTS & EDGE-CASE PROOFS
-- ============================================================================

/-- Consumers ALWAYS get at least the 14-day withdrawal window (`Art. L. 221-18`). -/
theorem withdrawal_at_least_14_days (info : Option Nat) :
    withdrawalDeadlineDays info ≥ BASE_WITHDRAWAL_DAYS := by
  cases info with
  | none => decide
  | some d =>
    simp only [withdrawalDeadlineDays, BASE_WITHDRAWAL_DAYS, EXTENSION_DAYS]
    split
    · omega
    · by_cases h : d ≤ 14 + 365 <;> simp [h]

/-- Subtle statutory edge case in `Art. L. 221-20` al. 2:
    If the seller omits pre-contractual info and then supplies it late during the 12-month extension
    (e.g., on day 375 of the 379-day window), `d + 14 = 389 > 379` actually EXTENDS the withdrawal
    deadline PAST the 12-month + 14-day cap! -/
theorem late_info_can_extend_past_12m_cap :
    withdrawalDeadlineDays (some 375) > withdrawalDeadlineDays none := by
  decide

/-- The burden-of-proof presumption period NEVER exceeds the legal conformity warranty (`L. 217-7` ≤ `L. 217-3`). -/
theorem presumption_le_warranty (isUsed : Bool) (dig : Option Nat) :
    presumptionMonths isUsed dig ≤ conformityWarrantyMonths dig := by
  cases dig with
  | none => cases isUsed <;> decide
  | some m =>
    simp only [presumptionMonths, conformityWarrantyMonths]
    split <;> omega

/-- For brand-new physical goods, the burden-of-proof presumption covers the ENTIRE 24-month warranty. -/
theorem new_physical_good_full_presumption :
    presumptionMonths false none = conformityWarrantyMonths none := by
  rfl

#eval (withdrawalDeadlineDays (some 0), withdrawalDeadlineDays none, withdrawalDeadlineDays (some 375))

end FrLaw.Retractation
