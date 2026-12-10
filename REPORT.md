# Compiling & Auditing French Law (L0–L3): Full Technical Report

**Date:** December 10, 2026  
**Corpus:** DILA `LEGI` Open Data Global Dump (`Freemium_legi_global_20261108-140000.tar.gz`, Nov 8, 2026)  
**Coverage:** **All 76 active French Codes indexed** (`509,622` XML files scanned → **`165,362` articles in force**, `2,426` table-bearing articles, `67,278` `(L., R./D.)` implementation pairs).  
**Toolchain:** Python 3.12 · `lxml` · Hugging Face **CamemBERT** (`spacy` `fr_dep_news_trf`) · **Z3** (`5.5.0`) · **Lean 4** (`v4.36.0`).

---

## 1. Framing: Bommarito's Five-Level Ladder (L0–L4)

Recent viral "law in Lean 4" repositories (`lexifina/lean-us-law`, `dg996/dvns-law`) demonstrated that official legal corpora can be indexed and checked with proof assistants—but as Michael Bommarito pointed out in *[What It Would Mean to Compile the Law](https://michaelbommarito.com/blog/compiling-the-law/)* (Dec 2026), five distinct layers frequently get collapsed under "formalizing the law":

| Level | Description | What a Computer Can Check | Our Coverage in `fr-law-formal` |
|---|---|---|---|
| **L0** | Official source text & provenance | Separates promulgated law (`JORF`) from editorial consolidation glitches | Ingested DILA's official `LEGI` XML for all **76** active Codes with `LEGIARTI` + `JORFTEXT` IDs; verified top findings live on `legifrance.gouv.fr` |
| **L1** | Outline tree & cross-reference graph | "Linker" checks (dangling citations, repealed targets) | Built the `67,278`-edge `(L., R./D.)` implementation graph across all 76 Codes (used as scaffolding for L2, not presented as "compiling the law") |
| **L2** | Typed quantities, dates, comparators & definitions | Linear arithmetic & SMT proofs (`unsat` intervals, boundary gaps, conflicting brackets, `L.` vs `R.`/`D.` drift) | **Full 76-code hybrid audit** (List Lexer + HTML Table Parser + CamemBERT + Z3) → **25 curated Lean 4 (`omega`) proofs** |
| **L3** | Executable statutory rules & solver/proof checks | Runs statutes on facts; proves universal invariants, monotonicity, safety, and edge cases | **10 simplified executable Lean 4 baseline models** (§5), from the *Code de la route* to the *Code de la propriété intellectuelle* |
| **L4** | Disputed facts, judgment & legal weight | Out of scope for compilers (courts, agencies, juries) | Explicitly out of scope; the findings describe the text only, not how administrations or courts apply it |

---

## 2. Corpus Coverage (All 76 Active French Codes)

Streaming `Freemium_legi_global_20261108-140000.tar.gz` via [`src/ingest_legi.py`](src/ingest_legi.py) (`112.5s`) indexed **every article in force on 8 November 2026 across all 76 consolidated French Codes**: those with `ETAT = VIGUEUR`, and those with `ETAT = ABROGE_DIFF` (in force, with a repeal already scheduled) whose `DATE_DEBUT ≤ 2026-11-08 < DATE_FIN`:

- **Total articles in force:** `165,362` (`53,785` `L.` / `LO.` legislative articles; `92,733` `R.` / `D.` regulatory articles; `18,844` unprefixed/annex/arrêté articles such as *Code civil*, *Code pénal*, *CGI*)
- **Of which scheduled for repeal (`ABROGE_DIFF`):** `5,343`, including `2,601` in the *Code de procédure pénale*, whose legislative part is being recodified. An earlier version of the index kept `ETAT = VIGUEUR` only and missed them; rerunning every extractor with them included changed no single-article finding and added one cross-article candidate (`L. 1142-8` vs `D. 1142-2`, two regimes by company size, not a contradiction).
- **Total articles containing HTML `<table>` schedules:** `2,426`
- **Largest codes:** *Code de la santé publique* (`13,668`), *Code du travail* (`11,595`), *Code rural et de la pêche maritime* (`9,826`), *Code des transports* (`9,273`), *Code de la sécurité sociale* (`7,417`), *Code de commerce* (`7,284`), *Code de l'environnement* (`7,276`), *CGCT* (`6,598`), *Code monétaire et financier* (`5,313`), *Code de l'éducation* (`5,054`).

---

## 3. L2 Pipeline Design & Parser Benchmark

Pure regex fails on variable binding in legal prose, and we did not want a generative model normalizing `<` vs `<=` without a benchmark to measure how often it gets them wrong. We built and benchmarked a **3-extractor hybrid pipeline** where deterministic lexers own exact numbers/operators and **Hugging Face CamemBERT (`fr_dep_news_trf`)** owns syntactic attachment and semantic alignment:

| Extractor | Target Surface | Runtime | Stage 1 Candidates | Post-Filter / Z3 | Key Finding / Lesson |
|---|---|---:|---:|---:|---|
| **1. List Lexer** ([`lexer_l2.py`](src/lexer_l2.py)) | `1°/2°`, `a)/b)`, `-` lists | 9.5 s | 15 | 15 | High precision once French comparator word-order (`égale ou supérieure à` vs `supérieure ou égale à`) is normalized |
| **2. HTML Table Parser** ([`table_parser.py`](src/table_parser.py)) | `2,426` table-bearing articles | 2.7 s | 30 | 30 | Uncovered the **999-habitant hole** in a 2026 decree (`R. 5215-2-1`), the **10 M€ TV tax gap** (`L. 453-20`), and **conflicting fees** (`A. 663-21`) |
| **3. Hybrid CamemBERT + Lexer** ([`hybrid_camembert.py`](src/hybrid_camembert.py)) | Free prose + spelled-out French numbers (*seize ans*, *six mois*, *trois jours*) | 17.1 s + 10.6 s CamemBERT (8.7 art/s) | 94 | **47** *(38 candidates with different syntactic heads filtered out; rejects unlabelled)* | Filtered 40% of candidates via syntactic head matching; uncovered free-prose omissions (`L. 3163-1`, `R. 6152-82`, `R. 6152-942`, `R. 5521-8`) |
| **4. Cross-Article `L.` vs `R.`/`D.`** ([`cross_article_lr_v2.py`](src/cross_article_lr_v2.py)) | `67,278` `(L., R./D.)` implementation pairs | 13.7 s + CamemBERT embeddings | 43 | 24 ranked by cosine sim | **Honest negative result:** **0** true statute-vs-decree contradictions survived full-text L0 review (all candidates governed distinct stages, regimes, or subpopulations) |
| **5. Extra Deterministic Checks** ([`check_extra_l2.py`](src/check_extra_l2.py)) | Impossible dates (`31 avril`, `29/02/2023`), same-clause `unsat`, reversed `du D1 au D2` | 4.4 s | 0 | 0 | Human review (*Conseil d'État*, *SGG*, DILA) catches obvious calendar typos, but systematically misses strict-vs-inclusive boundary omissions |

---

## 4. Complete Catalog of 25 Verified L2 Findings (Lean 4 `omega` Proofs)

All 25 findings below compile cleanly in Lean 4 with zero errors and zero `sorry` ([`VerifiedFindings.lean`](lean/FrLaw/VerifiedFindings.lean) + [`CrossArticleFindings.lean`](lean/FrLaw/CrossArticleFindings.lean)).

### A. HTML Table Holes, Tax Brackets & Fee Overlaps (5 Theorems)

| # | Code & Article | Légifrance (L0) | Defect Proved (`Lean 4`) | Verbatim Summary |
|---:|---|---|---|---|
| 1 | **CGCT**, Art. R. 5215-2-1 *(Décret n° 2026-380)* | [LEGIARTI000054112152](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000054112152) | `∀ x ∈ [49001, 49999]` uncovered *(+ exact `100 000`)* | Indemnity tables jump from `De 20 000 à 49 000` to `De 50 000 à 99 999` (`Plus de 100 000`) — **999-habitant hole** |
| 2 | **CGCT**, Art. R. 5216-1 *(Décret n° 2026-380)* | [LEGIARTI000054112145](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000054112145) | `∀ x ∈ [49001, 49999]` uncovered *(+ exact `100 000`)* | Same 999-habitant hole duplicated for *communautés d'agglomération* |
| 3 | **CIBS**, Art. L. 453-20 | [LEGIARTI000048626123](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048626123) | `x = 10` M€ uncovered | TV tax table: `Inférieure à 10` (`0 %`) vs `Supérieure à 10 et inférieure ou égale à 250` (`0,5 %`); every other boundary (`250`, `500`, `750`) is closed |
| 4 | **CGFP**, Art. D. 132-40 | [LEGIARTI000050546621](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000050546621) | `x = 10` % uncovered | Gender equality index (`Indicateur 6`): `Inférieur à 10` (`0 pts`) vs `Supérieur à 10` (`1 pt`) |
| 5 | **Code de commerce**, Art. A. 663-21 | [LEGIARTI000041684942](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000041684942) | `x = 150` € **conflicting overlap** | Judicial administrator fees: `De 40 à 150` (`28,22 €`) vs `Supérieur ou égal à 150` (`47,03 €`) |

### B. Prose & List Numeric Boundary Gaps (13 Theorems)

| # | Code & Article | Légifrance (L0) | Exact Gap | Verbatim Summary |
|---:|---|---|---|---|
| 6 | **Code du travail**, Art. L. 3163-1 | [LEGIARTI000006902789](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006902789) | `age = 16 ans` | Night work for minors: `plus de seize ans et moins de dix-huit ans` (22h–6h) vs `moins de seize ans` (20h–6h) |
| 7 | **Code de la santé publique**, Art. R. 6152-82 | [LEGIARTI000006918345](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006918345) | `m = 6 mois` | *"Toute durée de service supérieure à six mois est comptée pour un an et toute durée de service inférieure à six mois n'est pas prise en compte."* |
| 8 | **Code de la santé publique**, Art. R. 6152-942 | [LEGIARTI000050807531](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000050807531) | `m = 6 mois` | Notice period: 1 month (`inférieure à six mois`) vs 2 months (`supérieure à six mois`) |
| 9 | **Code de la santé publique**, Art. R. 3112-1 | [LEGIARTI000006911737](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006911737) | `age = 6 ans` | `A.- Les enfants de moins de six ans` vs `B.- Les enfants de plus de six ans` |
| 10 | **CGFP**, Art. L. 515-3 | [LEGIARTI000044425612](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000044425612) | `age = 3 ans` | Adoption leave: `enfant âgé de moins de trois ans` (3 yrs) vs `enfant âgé de plus de trois ans` (1 yr) |
| 11 | **Code monétaire et financier**, Art. D. 762-8 *(also D. 763-8, D. 764-8)* | [LEGIARTI000046633190](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000046633190) | `y = 2 ans` | Stock valuation: `plus d'un an, mais moins de deux ans` vs `plus de deux ans` |
| 12 | **CCH**, Art. R. 315-32 | [LEGIARTI000039042305](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000039042305) | `y = 2 ans` | PEL termination: `moins de deux ans` vs `plus de deux ans` |
| 13 | **Code des transports**, Art. R. 5521-8 | [LEGIARTI000051480859](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000051480859) | `len < 24m, days = 3` | **2D gap:** `len < 24 ∧ days < 3` vs `len ≥ 24 ∨ days > 3` (drafter remembered `≥` for 24 m, forgot it for 3 days) |
| 14 | **CGCT**, Art. R. 2336-3 *(since 2013)* | [LEGIARTI000027375982](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000027375982) | `x = 10 000 €` | FPIC collection: `< 10 000 €` vs `> 10 000 €` |
| 15 | **CGCT**, Art. R. 2336-6 *(since 2013)* | [LEGIARTI000027375968](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000027375968) | `x = 10 000 €` | FPIC disbursement: `< 10 000 €` vs `> 10 000 €` |
| 16 | **CGCT**, Art. D. 3142-1 *(since 2000)* | [LEGIARTI000006397296](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006397296) | `x = 2 000 hab.` | Electoral colleges: `moins de 2 000 habitants` vs `plus de 2 000 habitants` |
| 17 | **CGCT**, Art. L. 1111-9-1 & D. 1111-2 *(since 2025)* | [LEGIARTI000045210209](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000045210209) | `x = 30 000 hab.` | EPCI colleges in both statute & decree: `moins de 30 000 habitants` vs `plus de 30 000 habitants` |
| 18 | **Code de commerce**, Art. R. 752-6 *(since 2022)* | [LEGIARTI000046423477](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000046423477) | `x = 300 m²` | Commercial center filings: stores `de plus de 300 m²` vs `de moins de 300 m²` |

### C. Date Partition Boundary Gaps (4 Theorems)

| # | Code & Article | Légifrance (L0) | Uncovered Date(s) | Verbatim Summary |
|---:|---|---|---|---|
| 19 | **Code de l'environnement**, Art. R. 543-21 | [LEGIARTI000027298318](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000027298318) | `1er jan. 1976` & `1er jan. 1981` | PCB equipment ban: `avant le 1er janvier 1976`, `après ... 1976 et avant ... 1981`, `après ... 1981` |
| 20 | **CGCT**, Art. L. 2113-22-1 | [LEGIARTI000048850000](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048850000) | `2 janvier 2023` | New-commune grant: `avant le 2 janvier 2023` vs `après le 2 janvier 2023` |
| 21 | **CCH**, Art. R. 861-20 | [LEGIARTI000047398875](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000047398875) | `1er janvier 2023` | Logements-foyers financing: `avant le 1er janvier 2023` vs `après le 1er janvier 2023` |
| 22 | **Code de l'environnement**, Art. R. 431-8 | [LEGIARTI000006838391](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006838391) | `1er octobre 2006` | Fish farm authorization: `avant le 1er octobre 2006` vs `après le 1er octobre 2006` |

### D. Cross-Article `L.` (Statute) vs. `R.`/`D.` (Decree) — Documented Negative Result (3 Threshold Asymmetries)

Across all `67,278` `(L., R./D.)` pairs, **0 true statute-vs-decree contradictions survived full-text L0 review**. The three pairs below (documented in [`CrossArticleFindings.lean`](lean/FrLaw/CrossArticleFindings.lean)) all govern distinct subpopulations, regimes, or paragraphs:

| # | Code & Articles | Légifrance (L0) | Witness | Discrepancy |
|---:|---|---|---|---|
| 23 | **Code des transports**, `L. 3123-1` vs `R. 3120-6` *(Aug 2026)* | [L. 3123-1](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000039784429) · [R. 3120-6](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000054659832) | `y = 3 ans` | Statute requires license seniority `≥ 3 ans` (*au moins trois ans*); decree cites `L. 3123-1` in the same sentence yet requires `> 3 ans` (*plus de trois ans*) for `R. 3120-8-1` equivalence applicants |
| 24 | **Code de l'énergie**, `L. 233-1` vs `D. 221-15-2` *(Jan 2026)* | [L. 233-1](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000051560819) · [D. 221-15-2](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000053222017) | `roi = 5 ans` | Statute covers efficiency measures with ROI `< 5 ans`; decree citing `L. 233-1` mandates measures with ROI `≤ 5 ans` |
| 25 | **CGCT**, `L. 2223-1` vs `R. 2223-1` *(threshold asymmetry)* | [L. 2223-1](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000019983164) · [R. 2223-1](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000023512831) | `pop = 2 000` | `L. 2223-1` al. 1 imposes a *site cinéraire* at `≥ 2 000 habitants`, while `R. 2223-1` defines *"commune urbaine"* for al. 2 as `> 2 000 habitants` |

---

## 5. Level 3: Ten Simplified Executable French Statutory Models in Lean 4

To show what **L3 compilation** looks like beyond L2 auditing, we hand-compiled ten simplified baseline models of French statutory systems from active `LEGI` text into executable Lean 4 with universal proofs (`0 errors`, `0 warnings`, `0 sorry`). Each model covers the core rules named below and leaves out exceptions, as its docstrings say; a green build checks the models' internal consistency, not their faithfulness to the statute:

1. ***Code de la route* — Le Permis à points** ([`lean/FrLaw/PermisAPoints.lean`](lean/FrLaw/PermisAPoints.lean) · `L. 223-1`–`L. 223-6`, `R. 223-1`–`R. 223-8`)
   - **Universal proofs:** `trace_preserves_bounds` (`0 ≤ points ≤ ceiling ≤ 12` over *any* event trace), `invalidation_is_absorbing`, `simultaneous_cap_protects_full_driver` (12-pt driver always retains `≥ 4` pts after any simultaneous cumul).
   - **Edge cases proved:** `probationary_delit_triggers_useless_mandatory_stage` (a single *délit* on a new probationary driver triggers both `points = 0` invalidation and a mandatory stage that cannot restore an invalidated license); `probation_1pt_offense_freezes_ceiling`.
2. ***Code du travail* — Licenciement & Barème Macron** ([`lean/FrLaw/Licenciement.lean`](lean/FrLaw/Licenciement.lean) · `L. 1234-1`, `L. 1234-9`, `R. 1234-2`, `L. 1235-3`)
   - **Universal proofs:** `macron_floor_le_ceiling`, `macron_max_monotone`, `macron_small_firm_le_large_firm`, `severance_monotone_years`, `notice_defined_from_6_months`.
   - **Quirks proved:** `macron_ceiling_plateau_and_jump` (flat plateau at years 7–8, `+1.0`-month jump at year 14→15, `< 11 salariés` table ending at year 10).
3. ***Code civil* — Droit de la nationalité** ([`lean/FrLaw/Nationalite.lean`](lean/FrLaw/Nationalite.lean) · `Art. 18`, `19-1`, `19-3`, `21-2`, `21-7`, `21-11`, `21-17`, `21-18`)
   - **Universal proofs:** `born_in_france_never_stateless` (`Art. 19-1`), `seamless_age_coverage_from_13` (proving zero birthday-boundary gaps across `Art. 21-11` al. 2 → al. 1 → `Art. 21-7`), `art_21_18_strictly_weakens_stage`, `marriage_5yr_always_suffices`.
4. ***Code pénal* — Récidive légale** ([`lean/FrLaw/Recidive.lean`](lean/FrLaw/Recidive.lean) · `Art. 132-8`–`132-11`)
   - **Universal proofs & edge cases:** `art_132_8_permanent_escalation`, `art_132_9_lookback_cliff_at_year_6`, and `art_132_9_excludes_1yr_delit_after_crime` (strict `1 < y < 10` in `Art. 132-9` al. 2 excludes 1-year *délits* from general post-crime recidivism).
5. ***Code électoral* — Scrutin municipal & Prime majoritaire** ([`lean/FrLaw/ScrutinMunicipal.lean`](lean/FrLaw/ScrutinMunicipal.lean) · `Art. L. 260`, `L. 262`, `L. 264`)
   - **Universal proofs:** `seats_conserved` (`bonus + proportional = total` for all council sizes), `majority_bonus_at_least_half` (`n ≥ 4`), `odd_council_strict_majority` (odd councils `> 4` guarantee strict absolute majority from the bonus alone), `round2_implies_fusion` (`≥ 10 % → ≥ 5 %`), `at_most_one_round1_winner`.
6. ***Code de commerce* — Catégories d'entreprises & Commissaire aux comptes** ([`lean/FrLaw/TailleEntreprise.lean`](lean/FrLaw/TailleEntreprise.lean) · `Art. D. 123-200`, `D. 221-5`, both updated March 2024)
   - **Universal proofs & cross-article quirk:** `micro_implies_small`, `small_implies_medium`, `micro_never_needs_auditor`, AND `small_firm_can_still_need_auditor` — proving that a firm with `6M €` balance sheet, `12M €` turnover, and `30` employees is legally a *"petite entreprise"* (`D. 123-200`), yet still legally required to appoint a statutory auditor (`D. 221-5`)!
7. ***Code de la consommation* — Droit de rétractation & Garantie légale** ([`lean/FrLaw/Retractation.lean`](lean/FrLaw/Retractation.lean) · `Art. L. 221-18`, `L. 221-20`, `L. 221-24`, `L. 217-3`, `L. 217-7`)
   - **Universal proofs & edge case:** `withdrawal_at_least_14_days`, `presumption_le_warranty`, `new_physical_good_full_presumption`, AND `late_info_can_extend_past_12m_cap` — proving that if a seller supplies omitted pre-contractual info on day `375` of the 12-month extension, `L. 221-20` al. 2 (`d + 14 = 389`) actually extends the withdrawal deadline *past* the `379`-day cap!
8. ***Code civil* — Réserve héréditaire & Quotité disponible** ([`lean/FrLaw/Succession.lean`](lean/FrLaw/Succession.lean) · `Art. 913`, `914-1`)
   - **Universal proofs:** `estate_conserved` (`réserve + quotité = 12/12` for all family sizes), `quotite_at_least_quarter`, `reserve_monotone_in_children`, and `children_displace_spouse_reserve`.
9. ***Code de procédure pénale* — Prescription & Garde à vue** ([`lean/FrLaw/ProcedurePenale.lean`](lean/FrLaw/ProcedurePenale.lean) · `Art. 7`–`9`, `63`, `706-88`)
   - **Universal proofs (baseline model, excluding interruption/suspension & `Art. 7` al. 3 rolling extension):** `prescription_strict_hierarchy` (`1 < 6 < 20 < 30` yrs), `minor_victim_baseline_expires_at_48` (baseline clock starts at majority for any minor victim `< 18`), `garde_a_vue_strict_ladder` (`24h < 48h < 96h < 144h`), and `garde_a_vue_bounded_by_144`.
10. ***Code de la propriété intellectuelle* — Durée du droit d'auteur** ([`lean/FrLaw/DroitAuteur.lean`](lean/FrLaw/DroitAuteur.lean) · `Art. L. 123-1`–`L. 123-4`)
    - **Universal proofs & quirk:** `collaborative_ge_any_coauthor` (proven by list induction over co-authors), and `posthumous_late_disclosure_revives_25yr` (disclosing a posthumous work 1 year *after* the 70-year term expires triggers a fresh 25-year monopoly ending at `deathYear + 96` vs `deathYear + 70`).

---

## 6. Reproducing Everything

```bash
# 1. Verify all Lean 4 proofs (L2 single-article + L2 cross-article + 10 L3 models)
cd lean && lake build

# 2. Reproduce full Python + CamemBERT + Z3 pipeline from DILA LEGI open data
curl -L -o data/legi_global.tar.gz https://echanges.dila.gouv.fr/OPENDATA/LEGI/Freemium_legi_global_20261108-140000.tar.gz
.venv/bin/python src/ingest_legi.py
.venv/bin/python src/run_audit.py
.venv/bin/python src/table_parser.py
.venv/bin/python src/hybrid_camembert.py
.venv/bin/python src/cross_article_lr_v2.py

# 3. Regression test over history: rerun the table check on every past version
#    of every table-bearing article and report the alarms each edit introduced
.venv/bin/python src/history_check.py --strict
```

On the 8 November 2026 archive, `history_check.py` reads 9,737 versions of 3,171 articles and 6,566 replacements of one version by the next. The table check raises two new alarms, both from décret n° 2026-380 (`R. 5216-1` and `R. 5215-2-1` of the CGCT); 22 alarms are present from the article's creation and are not introduced by an edit. Only 372 replacements have brackets the parser can read on both sides. With `--strict`, every integer boundary between rows is tested: this also finds the exact-`100 000` hole in the same decree (including `R. 5214-1`), along with 15 false alarms from tables the parser misreads (CGI 777, 1011 bis, 1012 ter; CIBS L421-62, L421-64; CPCMR D16-1).
