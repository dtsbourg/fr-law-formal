namespace FrLaw

/-- Leap year predicate in the Gregorian calendar. -/
def isLeapYear (y : Int) : Bool :=
  (y % 4 == 0 && y % 100 != 0) || (y % 400 == 0)

/-- Number of days in month `m` of year `y` (0 if month is invalid). -/
def daysInMonth (y : Int) (m : Int) : Int :=
  if m == 1 || m == 3 || m == 5 || m == 7 || m == 8 || m == 10 || m == 12 then 31
  else if m == 4 || m == 6 || m == 9 || m == 11 then 30
  else if m == 2 then if isLeapYear y then 29 else 28
  else 0

/-- True iff `(y, m, d)` is a valid Gregorian calendar date. -/
def isValidDate (y m d : Int) : Bool :=
  m ≥ 1 && m ≤ 12 && d ≥ 1 && d ≤ daysInMonth y m

/-- Encode `(y, m, d)` as a monotonically ordered integer `YYYYMMDD`. -/
def dateInt (y m d : Int) : Int :=
  y * 10000 + m * 100 + d

end FrLaw
