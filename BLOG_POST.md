# Auditing 76 French Codes with CamemBERT, Z3, and Lean 4 (And What "Compiling the Law" Actually Means)

Over the last few weeks, my timeline has been full of repos formalizing national legal systems in Lean 4—starting with [Lexifina's `lean-us-law`](https://github.com/lexifina/lean-us-law) and followed by projects like Italy's [`dvns-law`](https://github.com/dg996/dvns-law).

The pitch is irresistible: take a country's statute book, load it into a proof assistant, hit `lake build`, and watch bugs in the law pop out like compiler errors.

Then I read Michael Bommarito's reality check, *[What It Would Mean to Compile the Law](https://michaelbommarito.com/blog/compiling-the-law/)*, which examines `lean-us-law` through a **five-level ladder** for putting law into a computer:

- **L0 — Official source text & provenance:** Is this bug actually in the promulgated law, or is it an OCR/consolidation glitch?
- **L1 — Outline & cross-reference graph:** Checking that every cited section exists and isn't repealed. (The legal equivalent of a linker—where Bommarito places `lean-us-law`'s proved Lean core.)
- **L2 — Typed quantities, dates & comparators:** Extracting real numbers, units, and `<` / `<=` / `>` / `>=` operators so a solver can check whether a rule is empty (`unsat`), leaves a boundary gap, or conflicts with another rule.
- **L3 — Executable rules & solver/proof checks:** Actually *running* a statute on facts and proving universal properties over all inputs. (France already leads the world here with DGFiP's income tax compiler, Inria's **Catala**, and **OpenFisca**.)
- **L4 — Disputed facts, judgment & legal weight:** What courts, agencies, and juries do. No compiler touches this.

I wanted to test this ladder honestly on **French law**:
1. Build an **L2** hybrid pipeline—combining deterministic legal lexers, HTML table parsing, Hugging Face's **CamemBERT**, **Z3**, and **Lean 4**—and run it across all **76 active French Codes**.
2. See what actually breaks (and, just as importantly, what *doesn't* break).
3. Cross over to **L3** by hand-compiling **10 core French statutory systems** into executable Lean 4, to feel the real gap between automated L2 auditing and manual L3 formalization.

Everything is open-sourced in [`dtsbourg/fr-law-formal`](https://github.com/dtsbourg/fr-law-formal). Here is the honest story of what worked, what failed, and what we found.

---

## France's Head Start: Open Legal XML

DILA (the French government's legal publisher) publishes the entire consolidated French legal corpus (`LEGI`) as a free XML archive under *Licence Ouverte v2.0*. I downloaded the November 8, 2026 global dump (`1.26 GB`) and streamed it through `gzip -dc` and `lxml` (`106s`) into SQLite:

- **509,622** XML files scanned across **76 active French Codes**
- **160,019** articles marked `ETAT = VIGUEUR` indexed *(note: filtering strictly on `ETAT = VIGUEUR` skipped 5,382 additional articles currently in force that carry a scheduled future repeal/modification date—2,601 of them in the recodified Code de procédure pénale; checking those separately didn't surface new single-article hits)*
- **2,249** articles containing HTML `<table>` schedules
- **64,805** `(L., R./D.)` statute-to-implementing-decree pairs

Now came the actual hard part: **parsing legal French into typed constraints without drowning in false positives.**

---

## Why Naive Regex Fails—And What Our Hybrid Pipeline Actually Did

Our very first 8-second regex pass (`v0.1`) immediately exposed two classic legal-parsing traps:

1. **French legal word order breaks naive regexes.**
   French statutes write both *"supérieure ou égale à 90 000 euros"* **and** *"égale ou supérieure à 90 000 euros"*. Our first regex missed `"égale ou"` in the reversed form, turned `>=` into `>`, and invented a fake gap at `90 000 €` in the *Code de la commande publique*.
2. **Variable binding is invisible to regex.**
   Our first date-window check flagged `Code de l'environnement Art. R. 543-21`:
   > *"il est interdit de détenir des appareils dont le fluide contient des PCB :*
   > *- à partir du 1er janvier 2017 si l'appareil a été fabriqué avant le 1er janvier 1976 ;*
   > *- à partir du 1er janvier 2020 si l'appareil a été fabriqué après le 1er janvier 1976 et avant le 1er janvier 1981 ;*
   > *- à partir du 1er janvier 2023 si l'appareil a été fabriqué après le 1er janvier 1981."*

   Our naive regex saw `>= 2017-01-01` and `< 1976-01-01` in the same sentence and cried `unsat!`—wrong, because 2017 is the *prohibition* date and 1976 is the *manufacturing* date.
   **Yet buried inside that false positive was a real boundary omission:** `avant le 1er janvier 1976` (`<`), `après le 1er janvier 1976 et avant le 1er janvier 1981` (`> ... ∧ < ...`), `après le 1er janvier 1981` (`>`). Both exact dates (`1976-01-01` and `1981-01-01`) are omitted.

### The Hybrid Pipeline

Rather than letting a generative model normalize `<` vs. `<=` (which we didn't want to risk without building a full LLM benchmark), we split the work across three specialized extractors (~60–70 seconds total runtime after the one-time 106s XML ingestion):

1. **Deterministic Legal Lexer (`src/lexer_l2.py`):** Owns exact numbers (digits *and* spelled-out French words like *seize ans*, *six mois*, *trois jours*), dates, units, and strict `<` / `<=` / `>` / `>=` normalization.
2. **HTML `<table>` Bracket Parser (`src/table_parser.py`) + Z3:** Parses the `2,249` table-bearing articles directly from `<BLOC_TEXTUEL>` XML and uses Z3 to find multi-value holes, inverted rows, and conflicting overlaps across arbitrary row intervals. This is where Z3 did genuinely nontrivial solver work.
3. **Hugging Face CamemBERT (`fr_dep_news_trf`) (`src/hybrid_camembert.py`):** Runs on the `94` Stage 1 free-prose candidates (`10.6s` on Apple Silicon). Walking the CamemBERT dependency tree from each bound to its governing noun/verb lemma (`fabriquer`, `travailleur`, `commune`, `enfant`) filtered out **38 of 94 candidates (40%)** whose bounds attached to different syntactic heads *(note: we did not manually label all 38 rejected candidates, so this is a filter rate, not a measured false-positive rate—and the Z3 step on the remaining single-variable `< v` / `> v` prose pairs is a formal witness check rather than a nontrivial search)*.

---

## What We Found (And What We *Didn't* Find)

The **negative results** are just as telling as the hits:
- **Impossible calendar dates** (`"31 avril"`, `"29 février 2023"`, `"31/06/2021"`): **0 hits**.
- **Reversed date ranges** (`"du 1er janvier 2025 au 31 décembre 2023"`): **0 hits**.
- **Stale *Loi PACTE* `20 → 50 salariés` decree drifts** across all `64,805` `(L., R./D.)` pairs: **0 hits**.
- **True cross-article `L.` vs. `R.`/`D.` contradictions:** **0 hits** (more on this below!).

French legislative review (*Conseil d'État*, *SGG*, DILA) is good at catching obvious calendar typos and sweeping headcount reforms. What slips through are **boundary omissions and table gaps**.

Across the 76 Codes, we curated **22 verified single-article boundary omissions and table gaps** in [`VerifiedFindings.lean`](https://github.com/dtsbourg/fr-law-formal/blob/main/lean/FrLaw/VerifiedFindings.lean). They are *not* all equally severe—they range from genuinely substantive multi-value holes to minor drafting quirks:

### The Substantive Ones
1. **A 999-habitant hole in a 2026 decree (`CGCT Art. R. 5215-2-1` & `R. 5216-1`):** In the Nov 8, 2026 DILA dump ([LEGIARTI000054112152](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000054112152), *Décret n° 2026-380*), the indemnity tables for presidents and vice-presidents of *communautés urbaines* and *communautés d'agglomération* jump directly from **`De 20 000 à 49 000`** to **`De 50 000 à 99 999`** (and `Plus de 100 000`). Someone typed `49 000` instead of `49 999`—leaving **999 consecutive population values (`49,001..49,999`)** uncovered. *(We haven't verified whether a later *rectificatif* has since patched it.)*
2. **Hospital contract notice & severance (`Code de la santé publique Art. R. 6152-942` & `R. 6152-82`):**
   - `R. 6152-942` sets a 1-month notice period for contracts `< 6 mois` and 2 months for contracts `> 6 mois`—leaving an exact **6-month contract** with no defined notice period.
   - `R. 6152-82` is a single 20-word sentence: *"Toute durée de service **supérieure à six mois** est comptée pour un an et toute durée de service **inférieure à six mois** n'est pas prise en compte."* Exact **6 months** is undefined.
3. **Conflicting judicial-administrator fees (`Code de commerce Art. A. 663-21`):** The fee table charges **`28,22 €`** for `De 40 à 150` and **`47,03 €`** for `Supérieur ou égal à 150`. At exact `150 €`, two conflicting rows match.
4. **The 10,000 € FPIC gap (`CGCT Art. R. 2336-3` & `R. 2336-6`, since 2013):** `1°` *inférieur à 10 000 euros* (lump sum) vs. `2°` *supérieur à 10 000 euros* (monthly). Exact `10 000 €` is omitted.
5. **A 2D fishing-vessel bug (`Code des transports Art. R. 5521-8`):** Section III extends the certificate differently for boats `≥ 24 m` **or** `> 3 jours en mer` and for boats `< 24 m` **and** `< 3 jours en mer`. The drafter remembered *"égale ou supérieure à"* for 24 meters and forgot it for 3 days in the same sentence.

### The Minor / Drafting-Quirk Ones
Honesty matters here too: several of our 22 verified omissions have little or no practical impact in real life, even though the literal text has a mathematical gap:
- **TV tax bracket (`CIBS Art. L. 453-20`):** The table closes every boundary (`≤ 250` / `> 250`, `≤ 500` / `> 500`, `≤ 750` / `> 750`) except `10 M€` (`Inférieure à 10` vs. `Supérieure à 10`). Because it's a continuous marginal-fraction schedule, a single omitted point has measure zero and changes no tax bill—it's a clean drafting inconsistency, not a tax loophole.
- **Single-day age boundaries (`Code du travail Art. L. 3163-1`, `CSP Art. R. 3112-1`, `CGFP Art. L. 515-3`):** Defining night work for minors as `plus de seize ans` vs. `moins de seize ans` technically omits a worker's exact 16th birthday, though official guidance already reads it as "16 to under 18."

---

## Cross-Article `L.` vs. `R.`/`D.`: An Honest Negative Result

French codes encode the hierarchy of norms right in the article numbers: `L.` (Parliamentary statute) vs. `R.`/`D.` (implementing decree). We built the **64,805-pair `(L., R./D.)` graph** and ranked boundary flips and deadline-cap candidates with **CamemBERT sentence embeddings**.

**Result: 0 true statute-vs-decree contradictions survived full-text L0 review.**

Every high-scoring candidate collapsed once we read both articles in full:
- `Code rural L. 242-4` (`≤ 2 mois`) vs. `R. 242-88` (`3 mois`, CamemBERT `sim = 0.978`): turned out to compare the *first-instance* regional council against the *appeal* to the national council.
- `Code des transports L. 3123-1` (`≥ 3 ans`) vs. `R. 3120-6` (`> 3 ans`): different subpopulations (domestic motorcycle-taxi drivers vs. EU-equivalence applicants under `R. 3120-8-1`).
- `Code de l'énergie L. 233-1` (`< 5 ans`) vs. `D. 221-15-2` (`≤ 5 ans`): different regimes (mandatory energy-audit action plan vs. CEE subsidy eligibility).
- `CGCT L. 2223-1` (`≥ 2 000 hab.`) vs. `R. 2223-1` (`> 2 000 hab.`): different paragraphs (*site cinéraire* obligation vs. *"commune urbaine"* definition).

That negative result is a textbook confirmation of Bommarito's point: **sentence-level similarity + SMT cannot substitute for full-context legal reading.**

---

## Crossing the Chasm to Level 3: 10 Simplified Executable Statutory Systems

If you open [`VerifiedFindings.lean`](https://github.com/dtsbourg/fr-law-formal/blob/main/lean/FrLaw/VerifiedFindings.lean), the L2 Lean proofs are intentionally simple (`omega` closes `10000 ∉ (< 10000) ∪ (> 10000)` in a millisecond). At L2, Lean is just a machine-checkable certificate; the parser did the work.

To contrast automated L2 auditing with **L3**, we hand-compiled **10 simplified baseline models** of French statutory systems into executable Lean 4 (`30` build jobs, `0` errors, `0` `sorry`), proving universal invariants by induction over arbitrary traces and inputs:

1. ***Code de la route* — Permis à points (`PermisAPoints.lean`):** Proved universal trace safety (`0 ≤ points ≤ ceiling ≤ 12` for any `List Event`), absorbing invalidation, and a subtle edge case where a single *délit* on a new probationary driver simultaneously invalidates the license and triggers a mandatory awareness course (`R. 223-4`) that cannot restore an invalidated license.
2. ***Code du travail* — Licenciement & Barème Macron (`Licenciement.lean`):** Proved `min ≤ max` and monotonicity across all seniorities/headcounts, and surfaced the Macron ceiling's year 7–8 plateau, year 14→15 `+1.0`-month jump, and `< 11 salariés` table ending at year 10 *(note: legal severance is modeled on whole years, omitting proportional incomplete-year credit under `R. 1234-1`/`R. 1234-2`)*.
3. ***Code civil* — Nationalité (`Nationalite.lean`) & Succession (`Succession.lean`):** Proved the `Art. 19-1` anti-statelessness guarantee, seamless age coverage from age 13 onward, and exact `12/12` estate conservation (`réserve + quotité = 100%`).
4. ***Code pénal* — Récidive légale (`Recidive.lean`):** Proved that strict `1 < y < 10` in `Art. 132-9` al. 2 excludes 1-year *délits* from general post-crime recidivism.
5. ***Code de commerce* — Taille d'entreprise & Commissaire aux comptes (`TailleEntreprise.lean`):** Proved that under the March 2024 thresholds (`D. 123-200` vs. `D. 221-5`), a firm with `6M €` balance sheet, `12M €` turnover, and `30` employees is legally a *"petite entreprise"* yet still required to appoint a statutory auditor.
6. ***Code de la consommation* — Rétractation (`Retractation.lean`):** Proved that supplying omitted pre-contractual info on day `375` of the 12-month extension (`L. 221-20` al. 2) yields `375 + 14 = 389` days, extending the withdrawal deadline past the `379`-day cap.
7. ***Code électoral* (`ScrutinMunicipal.lean`)**, ***Code de procédure pénale* (`ProcedurePenale.lean`)** *(baseline limitation rules, excluding interruption/suspension and the `Art. 7` al. 3 rolling extension / prescription glissante)*, and ***Code de la propriété intellectuelle* (`DroitAuteur.lean`)** (list-induction proof that collaborative works never expire before the last co-author's 70-year term, plus the 25-year posthumous copyright revival).

---

## Honest Takeaways

This project is **not** an exhaustive census of bugs in French law, and our 10 L3 modules are clean baseline models—not production legal compilers like DGFiP's tax engine or Catala.

Running L0 → L2 → L3 end-to-end made one thing crystal clear:
- **L2 scales today** (~60–70s across 160,019 `VIGUEUR` articles) and reliably surfaces real boundary omissions and table holes—though every hit still requires full-text L0 review to separate real defects from distinct regimes and measure-zero drafting quirks.
- **L3 is still a manual craft.** Proving universal properties over statutory state machines is where Lean 4 truly shines—and where human legal reading remains indispensable.

Everything is MIT-licensed at **[github.com/dtsbourg/fr-law-formal](https://github.com/dtsbourg/fr-law-formal)** (`cd lean && lake build` verifies all 30 jobs in a few seconds).
