# `fr-law-formal`: Auditing All 76 Active French Codes with Z3 and Lean 4 (L0–L3)

[![Lean 4.36.0](https://img.shields.io/badge/Lean-4.36.0-blue)](lean/lean-toolchain)
[![Code: MIT](https://img.shields.io/badge/code-MIT-green)](LICENSE)
[![Data: Licence Ouverte v2.0](https://img.shields.io/badge/data-Licence%20Ouverte%20v2.0-lightgrey)](https://echanges.dila.gouv.fr/OPENDATA/LEGI/)

An empirical experiment in auditing **French codified law**—indexing **all 76 active French Codes** (`165,362` articles in force in DILA's 8 Nov 2026 `LEGI` dump, including `5,343` already scheduled for repeal) and checking the numeric boundaries the extractors can read—structured explicitly around Michael Bommarito's **L0–L4 ladder** (*[What It Would Mean to Compile the Law](https://michaelbommarito.com/blog/compiling-the-law/)*).

Every finding here is:
1. **Grounded at L0** (exact `LEGIARTI` ID, `date_debut`, `JORFTEXT` provenance, live Légifrance verification),
2. **Extracted at L2** by a hybrid **Deterministic Legal Lexer + HTML Table Parser + Hugging Face CamemBERT (`fr_dep_news_trf`)** pipeline,
3. **Checked** by **Z3** and stated as **Lean 4 (`v4.36.0`)** theorems with zero errors and zero `sorry`. The proofs certify the extracted bounds, not the reading of the text: that part was checked by hand against each article, and
4. **Extended to L3** via ten simplified, executable Lean 4 baseline models of statutory systems, with universal invariant proofs.

---

## Summary by Level (Bommarito's Ladder)

| Level | What We Built | Scope | Verified Output |
|---|---|---|---|
| **L0** | Official source ingestion & provenance | All **76** active French Codes (`509,622` XMLs → `165,362` articles in force: `160,019` `ETAT = VIGUEUR` + `5,343` `ABROGE_DIFF`, in force with a repeal scheduled) | SQLite index with `LEGIARTI` + `JORFTEXT` IDs; top hits verified on Légifrance |
| **L2 (Single-Article)** | List Lexer + HTML Table Parser + Hybrid **CamemBERT** (`fr_dep_news_trf`) + Z3 → Lean 4 | `165,362` in-force articles + `2,426` table articles | **22 curated Lean 4 (`omega`) proofs** ([`VerifiedFindings.lean`](lean/FrLaw/VerifiedFindings.lean)), ranging from a **999-habitant hole** in `CGCT R. 5215-2-1` and a **6-month** hospital notice gap (`R. 6152-942`) to minor drafting omissions |
| **L2 (Cross-Article)** | `L.` (Statute) vs. `R.`/`D.` (Decree) implementation graph + CamemBERT cosine similarity + Z3 | All **67,278** `(L., R./D.)` pairs | **Honest negative result:** **0** true statute-vs-decree contradictions survived full-text L0 review (3 threshold asymmetries documented in [`CrossArticleFindings.lean`](lean/FrLaw/CrossArticleFindings.lean) govern distinct regimes/subpopulations) |
| **L3 (Executable)** | Simplified baseline executable Lean 4 statutory models + universal invariant proofs | **10 French statutory systems** | [`PermisAPoints.lean`](lean/FrLaw/PermisAPoints.lean) (*Code de la route*), [`Licenciement.lean`](lean/FrLaw/Licenciement.lean) (*Code du travail*), [`Nationalite.lean`](lean/FrLaw/Nationalite.lean) & [`Succession.lean`](lean/FrLaw/Succession.lean) (*Code civil*), [`Recidive.lean`](lean/FrLaw/Recidive.lean) (*Code pénal*), [`ProcedurePenale.lean`](lean/FrLaw/ProcedurePenale.lean) (*CPP*), [`ScrutinMunicipal.lean`](lean/FrLaw/ScrutinMunicipal.lean) (*Code électoral*), [`TailleEntreprise.lean`](lean/FrLaw/TailleEntreprise.lean) (*Code de commerce*), [`Retractation.lean`](lean/FrLaw/Retractation.lean) (*Code de la consommation*), [`DroitAuteur.lean`](lean/FrLaw/DroitAuteur.lean) (*CPI*) |
| **L4** | Judicial interpretation & legal weight | Out of scope for compilers | Explicitly separated; see [REPORT.md](REPORT.md) |

---

## Checks Across Articles

French codes refer to each other and edit each other. These checks look for places where one article changed and another did not follow.

| Check | Result | How far to trust it |
|---|---|---|
| **Find-and-replace clauses** ("à l'article X, les mots « A » sont remplacés par les mots « B »"): are the words still there? | At least **61** clauses quote words their target does not contain | All 61 were read by hand. They cover only territories where national amendments apply automatically, and only clauses that name their target. The codes hold 6,084 such clauses in all |
| **The same clauses, where an overseas territory keeps an older version** | **7** clauses do not match the version that applies there | Checked by hand against that version |
| **References to repealed articles** | **1,902** references, from 1,560 articles in force | 49 of 50 sampled at random were right |
| **Retirement age** ([`Retraite.lean`](lean/FrLaw/Retraite.lean)) | 11 theorems, mostly about every birth month from September 1961 on | Each number is stored with the sentence it comes from |
| **Family benefits** ([`AllocationsFamiliales.lean`](lean/FrLaw/AllocationsFamiliales.lean)) | 7 theorems. Total resources never drop as income rises, as long as the two phase-out bands do not overlap | The model was written by hand. Shared custody and the one-year flat allowance are left out |
| **Decrees against the limits set by their statute** | Not yet tested | Only 4 of 12,964 pairs reach a comparison, because number words are not read yet. The one alarm it raises is false: it compares a fee with the minimum set for a different fee |

**Which version applies matters.** In New Caledonia, French Polynesia, Wallis-et-Futuna and the southern territories, an amendment generally applies only if it says so. A clause that fails against today's text can be correct there. `patch_history.py` reads which version each territory uses and keeps the undecided cases apart.

The other classes in `results/patch_history.json` still contain false alarms, so their totals are not counts of errors. [EXPLORATION.md](EXPLORATION.md) has the method, the corrections made along the way and the open questions.

To rerun these checks, build the two databases from the DILA archive (see [REPORT.md](REPORT.md)), then:

```bash
.venv/bin/python src/ingest_legi.py        # data/legi_codes.sqlite
.venv/bin/python src/build_graph.py        # data/legi_graph.sqlite, about ten minutes
.venv/bin/python src/graph_checks.py       # references to repealed articles
.venv/bin/python src/patch_checks.py       # find-and-replace clauses against today's text
.venv/bin/python src/patch_history.py      # the same clauses against past and overseas versions
.venv/bin/python src/delegation_checks.py  # decrees against statutes
.venv/bin/python src/check_retraite.py     # retirement rules, then the Lean file
```

---

## Quick Verification (5 seconds)

If you have Lean 4 (`elan`) installed, you can verify every theorem right away:

```bash
cd lean
lake build
```

To reproduce the full Python + CamemBERT + Z3 pipeline from DILA's open-data dump, see [REPORT.md](REPORT.md).

## Repository Layout

```text
├── REPORT.md                     # Full technical report, benchmarks, and complete findings catalog
├── EXPLORATION.md                # Working notes on the checks across articles: method, corrections, open questions
├── src/
│   ├── ingest_legi.py            # Streams DILA LEGI global tar.gz into SQLite (76 Codes, 165,362 articles in force)
│   ├── lexer_l2.py               # Stage 1 deterministic French date/comparator/unit lexer + Z3 checks
│   ├── run_audit.py              # Runs list lexer across all 76 Codes + emits Lean 4 theorems
│   ├── table_parser.py           # HTML <table> bracket parser + Z3 solver
│   ├── hybrid_camembert.py       # Hybrid CamemBERT (fr_dep_news_trf) dependency parser + word-number lexer + Z3
│   ├── check_extra_l2.py         # Impossible slash dates & same-clause numeric unsat checks
│   ├── cross_article_lr_v2.py    # Cross-article L. vs R./D. miner (67,278 pairs + CamemBERT embeddings + Z3)
│   ├── history_check.py          # Regression test: reruns the table check on every past version of every table
│   ├── build_graph.py            # Reference graph of all LEGI articles, codes and uncodified texts (data/legi_graph.sqlite)
│   ├── graph_checks.py           # Dangling references: citations to article numbers with nothing in force
│   ├── patch_checks.py           # Find-and-replace clauses: finds each target and looks for the quoted words
│   ├── patch_history.py          # The same clauses against past versions and overseas version tables
│   ├── delegation_checks.py      # Decrees against the limits in their statute (not yet tested)
│   ├── rulebook.py               # Rules extracted from prose: piecewise cases, each with a verbatim quote checked against the text
│   ├── clusters/retraite.py      # Retirement age (CSS L. 161-17-2, L. 161-17-3, D. 351-1-1) in that format
│   └── check_retraite.py         # Z3 checks on the retirement cluster; writes lean/FrLaw/Retraite.lean
├── lean/
│   ├── FrLaw.lean                # Top-level target importing all verified modules
│   └── FrLaw/
│       ├── Model.lean            # Calendar & date predicates
│       ├── VerifiedFindings.lean # 22 L0-verified single-article L2 proofs (omega)
│       ├── CrossArticleFindings.lean # 3 L0-verified L. vs R./D. L2 proofs (omega)
│       ├── PermisAPoints.lean    # L3: Code de la route (L. 223-1..L. 223-6, R. 223-1..R. 223-8)
│       ├── Licenciement.lean     # L3: Code du travail (L. 1234-1, L. 1234-9, R. 1234-2, L. 1235-3)
│       ├── Nationalite.lean      # L3: Code civil (Art. 18, 19-1, 19-3, 21-2..21-18)
│       ├── Recidive.lean         # L3: Code pénal (Art. 132-8..132-11)
│       ├── ScrutinMunicipal.lean # L3: Code électoral (L. 260, L. 262, L. 264)
│       ├── TailleEntreprise.lean # L3: Code de commerce (D. 123-200, D. 221-5)
│       ├── Retractation.lean     # L3: Code de la consommation (L. 221-18..L. 221-24, L. 217-3, L. 217-7)
│       ├── Succession.lean       # L3: Code civil (Art. 913, 914-1)
│       ├── ProcedurePenale.lean  # L3: Code de procédure pénale (Art. 7..9, 63, 706-88)
│       ├── DroitAuteur.lean      # L3: Code de la propriété intellectuelle (L. 123-1..L. 123-4)
│       ├── Retraite.lean         # Retirement age across L. 161-17-2, L. 161-17-3, D. 351-1-1 (generated, 11 theorems)
│       └── AllocationsFamiliales.lean # Family benefits across L. 521-1, L. 521-3, R. 521-1, D. 521-1, D. 521-3 (7 theorems)
└── results/                      # JSON outputs from each extractor, plus the hand checks
```
