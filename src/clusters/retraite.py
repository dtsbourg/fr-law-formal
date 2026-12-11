"""Retirement age in the Code de la sécurité sociale, as in force on 8 November 2026.

Five articles that only make sense together:

  L. 351-1     the pension opens at the age set by L. 161-17-2; full rate needs
               the duration of insurance set by L. 161-17-3.
  L. 161-17-2  legal age by birth date (as rewritten by the LFSS 2026, which
               suspended the 2023 reform for the cohorts born from September 1961).
  L. 161-17-3  duration of insurance for the full rate, by birth date.
  L. 351-1-1   long careers: the age is lowered for people who started work young;
               a decree sets the ages, up to four of them, the highest start age
               at most 21, the duration at most the one of L. 351-1.
  D. 351-1-1   that decree: four start ages, four lowered ages, and for the
               cohorts 1961–1970 a list of replacements of "soixante-deux ans".

The input of every rule is the birth month (see rulebook.M). Outputs are ages in
months, durations in quarters.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rulebook import M, Case, Rule, years  # noqa: E402

CSS = "Code de la sécurité sociale%"
SOURCES = {
    "L161-17-2": (CSS, "L161-17-2"),
    "L161-17-3": (CSS, "L161-17-3"),
    "L351-1-1": (CSS, "L351-1-1"),
    "D351-1-1": (CSS, "D351-1-1"),
}
ENTRY_INTO_FORCE = M(2026, 9)  # current version of D. 351-1-1

legal_age = Rule(
    name="legalAge",
    doc="Age at which the pension opens (L. 161-17-2), in months, by birth month.",
    outside="born before September 1961: the article points to its wording before the LFSS 2026",
    cases=[
        Case(M(1961, 9), M(1961, 12), years(62, 3), "L161-17-2",
             "1° Soixante-deux ans et trois mois, pour les assurés nés entre le 1er septembre 1961 et le 31 décembre 1961"),
        Case(M(1962, 1), M(1962, 12), years(62, 6), "L161-17-2",
             "2° Soixante-deux ans et six mois, pour les assurés nés en 1962"),
        Case(M(1963, 1), M(1965, 3), years(62, 9), "L161-17-2",
             "3° Soixante-deux ans et neuf mois, pour les assurés nés entre le 1er janvier 1963 et le 31 mars 1965"),
        Case(M(1965, 4), M(1965, 12), years(63), "L161-17-2",
             "4° Soixante-trois ans, pour les assurés nés entre le 1er avril et le 31 décembre 1965"),
        Case(M(1966, 1), M(1966, 12), years(63, 3), "L161-17-2",
             "5° Soixante-trois ans et trois mois, pour les assurés nés en 1966"),
        Case(M(1967, 1), M(1967, 12), years(63, 6), "L161-17-2",
             "6° Soixante-trois ans et six mois, pour les assurés nés en 1967"),
        Case(M(1968, 1), M(1968, 12), years(63, 9), "L161-17-2",
             "7° Soixante-trois ans et neuf mois, pour les assurés nés en 1968"),
        Case(M(1969, 1), None, years(64), "L161-17-2",
             "est fixé à soixante-quatre ans pour les assurés nés à compter du 1er janvier 1969"),
    ],
)

full_rate_quarters = Rule(
    name="fullRateQuarters",
    doc="Quarters of insurance needed for the full rate (L. 161-17-3), by birth month.",
    outside="born before 1958: earlier law",
    cases=[
        Case(M(1958, 1), M(1960, 12), 167, "L161-17-3",
             "1° 167 trimestres, pour les assurés nés entre le 1er janvier 1958 et le 31 décembre 1960"),
        Case(M(1961, 1), M(1961, 8), 168, "L161-17-3",
             "2° 168 trimestres, pour les assurés nés entre le 1er janvier 1961 et le 31 août 1961"),
        Case(M(1961, 9), M(1962, 12), 169, "L161-17-3",
             "3° 169 trimestres, pour les assurés nés entre le 1er septembre 1961 et le 31 décembre 1962"),
        Case(M(1963, 1), M(1965, 3), 170, "L161-17-3",
             "4° 170 trimestres, pour les assurés nés entre le 1er janvier 1963 et le 31 mars 1965"),
        Case(M(1965, 4), M(1965, 12), 171, "L161-17-3",
             "5° 171 trimestres, pour les assurés nés entre le 1er avril 1965 et le 31 décembre 1965"),
        Case(M(1966, 1), None, 172, "L161-17-3",
             "6° 172 trimestres, pour les assurés nés à partir du 1er janvier 1966"),
    ],
)

# Long careers, D. 351-1-1 I: four start ages, four lowered ages.
long_career_16 = Rule("longCareer16", "Lowered age for a start before 16 (D. 351-1-1 I 1°).", [
    Case(None, None, years(58), "D351-1-1",
         "1° A cinquante-huit ans pour les assurés qui ont débuté leur activité avant l'âge de seize ans")])
long_career_18 = Rule("longCareer18", "Lowered age for a start before 18 (D. 351-1-1 I 2°).", [
    Case(None, None, years(60), "D351-1-1",
         "2° A soixante ans pour les assurés qui ont débuté leur activité avant l'âge de dix-huit ans")])
long_career_21 = Rule("longCareer21", "Lowered age for a start before 21 (D. 351-1-1 I 4°).", [
    Case(None, None, years(63), "D351-1-1",
         "4° A soixante-trois ans pour les assurés qui ont débuté leur activité avant l'âge de vingt-et-un ans")])

# Start before 20 (I 3°), with the replacements of II for the cohorts 1961-1970.
# II 2° defines two cohorts by reference to L. 161-17-2: "l'âge prévu à l'article
# L. 161-17-2 minoré de deux ans et six mois". Those values are computed from
# legal_age here and the Lean model states them the same way.
_minus_30 = lambda b: legal_age.at(b) - years(2, 6)  # noqa: E731
long_career_20 = Rule(
    name="longCareer20",
    doc="Lowered age for a start before 20 (D. 351-1-1 I 3° and II), by birth month.",
    notes=[
        "I 3° reads 'A soixante-deux pour', without 'ans'; II 2° to 5° replace the words "
        "'soixante-deux ans'. Read here as intended (62 years, then replaced). The same wording is in "
        "the Journal officiel text of décret n° 2023-436 du 3 juin 2023 (NOR MTRS2311551D), art. 3, "
        "and survived the amendments of 2026.",
    ],
    cases=[
        Case(None, M(1961, 8), years(62), "D351-1-1",
             "3° A soixante-deux pour les assurés qui ont débuté leur activité avant l'âge de vingt ans"),
        Case(M(1961, 9), M(1963, 8), years(60), "D351-1-1",
             "1° Pour les assurés nés entre le 1er septembre 1961 et 31 août 1963 inclus, le nombre : “ soixante-deux ” "
             "est remplacé par le nombre : “ soixante ”"),
        Case(M(1963, 9), M(1963, 12), _minus_30(M(1963, 9)), "D351-1-1",
             "2° Pour les assurés nés entre le 1er septembre 1963 et le 31 décembre 1963 inclus"),
        Case(M(1964, 1), M(1964, 12), years(60, 6), "D351-1-1",
             "3° Pour les assurés nés en 1964, les mots : “soixante-deux ans” sont remplacés par les mots : "
             "“soixante ans et six mois”"),
        Case(M(1965, 1), M(1965, 11), years(60, 9), "D351-1-1",
             "nés entre le 1er janvier 1965 et le 30 novembre 1965 inclus"),
        Case(M(1965, 12), M(1965, 12), years(60, 8), "D351-1-1",
             "“soixante ans et neuf mois” et “soixante ans et huit mois”"),
        Case(M(1966, 1), M(1966, 12), _minus_30(M(1966, 1)), "D351-1-1",
             "pour les assurés nés entre le 1er janvier 1966 et le 31 décembre 1969 inclus, les mots : “ soixante-deux ans ” "
             "sont remplacés par les mots : “ l'âge prévu à l'article L. 161-17-2 minoré de deux ans et six mois ”"),
        Case(M(1967, 1), M(1967, 12), _minus_30(M(1967, 1)), "D351-1-1", "l'âge prévu à l'article L. 161-17-2 minoré de deux ans et six mois"),
        Case(M(1968, 1), M(1968, 12), _minus_30(M(1968, 1)), "D351-1-1", "l'âge prévu à l'article L. 161-17-2 minoré de deux ans et six mois"),
        Case(M(1969, 1), M(1969, 12), _minus_30(M(1969, 1)), "D351-1-1", "l'âge prévu à l'article L. 161-17-2 minoré de deux ans et six mois"),
        Case(M(1970, 1), M(1970, 12), years(61, 9), "D351-1-1",
             "5° Pour les assurés nés en 1970, les mots : “ soixante-deux ans ” sont remplacés par les mots : "
             "“ soixante-et-un ans et neuf mois ”"),
        Case(M(1971, 1), None, years(62), "D351-1-1",
             "3° A soixante-deux pour les assurés qui ont débuté leur activité avant l'âge de vingt ans"),
    ],
)

RULES = [legal_age, full_rate_quarters, long_career_16, long_career_18, long_career_20, long_career_21]
