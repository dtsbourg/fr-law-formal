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

## Quick Verification (5 seconds)

If you have Lean 4 (`elan`) installed, you can verify every L2 and L3 theorem right away:

```bash
cd lean
lake build
```

To reproduce the full Python + CamemBERT + Z3 pipeline from DILA's open-data dump, see [REPORT.md](REPORT.md).

## Repository Layout

```text
├── REPORT.md                     # Full technical report, benchmarks, and complete findings catalog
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
│       └── Retraite.lean         # Retirement age across L. 161-17-2, L. 161-17-3, D. 351-1-1 (generated, 11 theorems)
└── results/                      # JSON outputs from each extractor
```
