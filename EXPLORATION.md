# Exploration after the first audit: hand-over notes

Written 10 December 2026 for the next agent picking this up (Gemini). It covers
what was tried after the published article, what was found, what is and is not
verified, and where to go for full coverage. Nothing here is published yet: the
owner wants to finish the exploration and have results end to end first.

## Why look further

The first audit (REPORT.md, the dtsbourg.me article) found boundary typos: a
table goes "20,000 to 49,000" then "50,000 to 99,999", and a solver finds 49,001.
That is all it could find, because the only property it checked was "a table
covers every value of one number". The solver finds what the property describes.
The Lean theorems for those findings are single evaluations (`omega` on one
inequality), so Lean added little.

To find less trivial facts, the checks need richer properties, and the law does
not come with a specification. The working idea: **take the specification from
redundancy**, places where the law (or something else) says the same thing twice,
so the two can disagree:

- an article and the article it cites (does the target still exist?);
- a rule and its exception (does the exception ever apply, does it ever help?);
- a value defined "by reference" to another article (does it match?);
- a delegation in a law and the decree that fills it (does the decree stay within it?);
- a replacement instruction and the text it edits (is the text to replace there?);
- one cohort and the next (does someone born later ever get treated better/earlier?).

And Lean earns its place when a theorem is **universal** (every birth month,
every income), **spans several articles**, and needs case analysis, rather than
when it proves one existential witness (a gap, a cliff), which Z3 already gives.

## What was done (all on `main`, not pushed)

| Commit | What |
|---|---|
| `c20d8bd` | Index also keeps `ABROGE_DIFF` articles (in force, repeal scheduled): 165,362 articles, 67,278 L./R. pairs. Pushed earlier. |
| `3450c47` | `src/build_graph.py`, `src/graph_checks.py`: the reference graph and the dangling-reference check. |
| `e98ac4b` | `src/rulebook.py`, `src/clusters/retraite.py`, `src/check_retraite.py`, `lean/FrLaw/Retraite.lean`: first cluster extracted from prose, with Z3 checks and universal Lean theorems. |

### Commands

```bash
.venv/bin/python src/build_graph.py      # ~3 min, writes data/legi_graph.sqlite (2 GB, git-ignored)
.venv/bin/python src/graph_checks.py     # ~10 s, writes results/graph_findings.json (11 MB, git-ignored)
.venv/bin/python src/check_retraite.py   # quote check + Z3, regenerates lean/FrLaw/Retraite.lean
cd lean && lake build                    # Retraite.lean takes ~85 s
```

### Facts about LEGI that were measured, not assumed

- **Links live in each article version's `<LIENS>`**, about six citations per article.
  The archive also holds the uncodified laws and decrees (`TNC_en_vigueur`, 530,623
  articles in force), not only the codes.
- **`CITATION` direction:** on an article A, `sens="source"` means "A cites the target".
  The cited number appears in A's text in 1,915 of 2,000 samples, against 332 of
  2,000 for `sens="cible"`. (`graph_checks.citing_sens` re-measures this on every run.)
- **A `LEGIARTI` id is one version, not one article.** Citations often point at an old
  version whose status is `MODIFIE`. Whether the cited article still exists is decided
  by the `<VERSIONS>` list (any version in force → `nodes.alive`), and then by number:
  legally "article L. 2325-5" means whatever L. 2325-5 is today, so a reference is
  dangling only if no article with that number in that text is in force.
- **Descent:** on an article Y, `CONCORDE sens="cible"` points at the article Y comes
  from. So the successors of a repealed X are the live Y whose `CONCORDE`/`TRANSFERE`
  links point at a version of X.
- **What repealed an article:** its `ABROGE sens="cible"` link names the repealing text
  and article.
- **Recodification ordonnances often carry a blanket clause** ("les références à des
  dispositions abrogées … sont remplacées par les références aux dispositions
  correspondantes …"): ordonnance 2021-1574 art. 4 (code général de la fonction
  publique), ordonnance 2026-265 art. 3 (code des douanes). Ordonnance 2017-1386 (CSE
  reform) has none in its text.
- **Amending articles are not stored in full in LEGI.** Décret 2026-345 art. 2 reads
  only "A modifié les dispositions suivantes : …". To see what an amendment said, you
  need the JORF text, which is not in this archive.

## Results

### 1. Dangling references (`graph_checks.py`)

- **Total:** 29,912 references whose text names an article number with nothing in force behind it.
- **Flagged deliberate:** 4,404 of them say so in their own wording ("dans sa rédaction antérieure", "demeure applicable").
- **From code articles:** 3,315, sorted by what became of the cited article:
  - 552 were renumbered: an article in force descends from the cited one;
  - 555 are redirected by a blanket clause in the repealing text;
  - 2,208 were repealed outright.
- **After also dropping range ends** ("articles L. 1 à L. 9" with L. 9 gone): **1,938**.
- **Recent repeals keep adding more:** 166 of them from repeals in 2026.
- **The texts that left the most behind:**
  - ordonnance 2017-1386 (67);
  - ordonnance 2015-1781 (34), which recodified the Code des pensions militaires d'invalidité. Its cited articles sit
    under two code titles ("… victimes de guerre." and "… victimes de la guerre."), and matching is by title and
    number. So these 34 are probably renumberings the check misses, not real holes. Check before counting them;
    matching by code id instead of title would fix this class;
  - loi 2026-554 (31).
- **Hand check:** 15 random items, repealed from 2015 on with a known repealing text. All 15 point at nothing. Examples:
  - **Code du travail L. 2352-15:** a secrecy duty that rests on L. 2325-5, repealed in 2018.
  - **CMF D. 214-80-4:** cites the wealth-tax article CGI 885-0 V bis, repealed in 2018.
  - **CGI annexe II 371 M and others:** all rest on CGI 1649 quater F, repealed in February 2025.
  - **CSS R. 135-15-1:** a calculation that uses L. 135-2 5°, repealed on 1 January 2026.
- **Not verified:**
  - **No precision figure.** 15 samples only show the list is not noise.
  - **The blanket-clause search only reads the repealing text itself**, so 1,938 is an upper bound.
  - **Renumberings without a `CONCORDE` link** are counted as repealed.
  - **The "regulation whose basis is gone" list (209) is noisier.** Much of it comes from the almost entirely repealed Code des communes.

### 2. Retirement age, extracted from prose (`clusters/retraite.py`)

**Articles in the cluster:**
- CSS L. 161-17-2: legal age by birth date, as rewritten by the LFSS 2026 suspension;
- CSS L. 161-17-3: quarters needed for the full rate;
- CSS L. 351-1-1 and D. 351-1-1: long careers, four start ages, with cohort-by-cohort replacements for 1961–1970.

**Extraction:** 29 cases. Each quotes its article word for word, and `rulebook.check_quotes` verifies the quotes against the text in force. Inputs are birth months (12·year + month − 1); ages are in months.

**Lean theorems** (`Retraite.lean`, all universal, all built):
- the legal age and the required quarters never decrease for later cohorts;
- the ages D. 351-1-1 defines "par référence à L. 161-17-2" equal that age minus 30 months;
- starting before 20 always gives an age strictly below the legal age;
- the four categories are ordered;
- the pension start date (birth month + age) never moves earlier, from September 1961 on.

**Findings:**
1. **"Start before 21" helps nobody in five cohorts.** That category gives 63 years, which since the LFSS 2026 is never below the legal age for people born September 1961 to December 1965. It is useful again from 1966. Two reforms interact: the suspension lowered the legal age and left the category in place. It harms nobody. The proof covers these articles only; an advantage of the long-career route elsewhere in the law is not ruled out.
2. **The age is not monotone, but the start date is.** The age for "start before 20" drops from 60 years 9 months (born November 1965) to 60 years 8 months (born December 1965); both start in August 2026. So the drafters aligned start dates, not ages, and the theorem that holds is about start dates. Z3 found the one jump backwards (born August vs September 1961). Both dates are in the past, which the Lean file also proves.
3. **A replacement with nothing to replace.** D. 351-1-1 I 3° reads "A soixante-deux pour les assurés…", without "ans". Section II then replaces, for most cohorts, "les mots : “soixante-deux ans”", which do not occur in that clause. Where the wording comes from:
   - **The Journal officiel text:** the same wording is in décret n° 2023-436 du 3 juin 2023, art. 3 (NOR MTRS2311551D). It was read in a copy of the JO page hosted by the CFDT; Légifrance's Cloudflare check blocks agents.
   - **It survived later amendments.** It is identical in the LEGI versions of 2023-09, 2026-01 and 2026-09, including the décret 2026-345 amendment, which added more replacements of the same words.
   - **The same text has it once more:** the décret also has "A soixante-deux pour ceux d'entre eux" in the provision it writes for civil servants (code des pensions civiles et militaires, under L. 25 bis). That provision was not followed up.
   - **Effect:** the intent (62 years) is not in doubt. The finding is that a literal patch does not apply.

**Open questions on findings 1–3:**
- The owner should confirm finding 3 on Légifrance before it is quoted.
- An independent reading of findings 1 and 2 by you would help: re-derive them from the article text, not from our extraction.

## Where to pick up for full coverage

In order of value for effort. Each item says what "done" looks like.

### A. Patch-applies check, over all codes (cheap, new class, likely real findings)

Finding 3 generalises. Articles in force that contain in-text replacement
instructions ("le nombre : « X » est remplacé par", "les mots : « X » sont
remplacés par", "la référence : « X » est remplacée par") must name an X that
occurs in the text they modify: usually the same article, the paragraph named
("du 3° du I"), or a cited article.

- **Step 1:** scan the 165,362 articles in force. Parse each instruction (target paragraph, old words, new words) and check the old words exist in the target. Normalise whitespace and quotes. Do not normalise case or accents: that strictness is the point, the way the quote check caught "Pour" vs "pour".
- **Step 2:** the same over amending texts. That needs the JORF dataset from DILA (not in `legi_global`), so ask the owner before downloading it.
- **Done when:** there is a list with a hand-checked precision on 30+ items. Each confirmed item is checked against the JO text and traced to the text that introduced it.

### B. Finish the dangling-reference check

- **Precision:** hand-check 50 random items from the 1,938 and report precision with the method.
- **Better successor detection:** look for blanket substitution clauses in any text in force, not only the repealing one. Codifying ordinances also publish correspondence tables in annexes, which are not in LEGI; note that limit.
- **Regression mode:** like `history_check.py`, rerun on each archive and report references that a new text just left dangling. 166 came from 2026 repeals, so the regression version is where the "law needs regression tests" thesis bites.
- **Not yet:** a cross-check against Légifrance for the top items. Ask the owner to open a few pages, since we cannot get past the bot check.

### C. Idea 5 at scale: prose → rules → Z3 → Lean

The retirement cluster is the template. To scale it:

1. **Pick candidates with the graph.** Take an article whose text has a case list over a number or a date ("pour les assurés nés", "lorsque … est supérieur à", "à compter du", "au-delà de"). Add the articles it cites and that cite it in the same code, and keep clusters of 3–8 articles.
2. **Extract automatically.** An LLM fills `rulebook.Rule` cases, every case with a verbatim quote. `check_quotes` is mandatory and rejects any case whose quote is not in the text. Ask the owner before adding an API dependency or package. For testing, the cheapest model is fine.
3. **Grow the format.** Today it handles one integer input, total piecewise cases, and values that are numbers. Needed:
   - several inputs (start age, quarters, income, household size);
   - conditions that are booleans or enums;
   - an explicit "outside the scope of this wording" instead of a meaningless default;
   - values defined by reference ("l'âge prévu à l'article X minoré de …") as expressions, not precomputed numbers.
4. **Templates for properties,** generated per cluster:
   - **partition:** every input is covered, by exactly one case;
   - **monotonicity:** in the input, and of derived quantities such as start dates;
   - **the exception beats the rule:** an exception never gives a worse result than the rule it departs from;
   - **dead branch:** an exception that can never apply or never changes the result;
   - **categories in order;**
   - **values by reference:** a value defined by reference equals the referenced value transformed as the text says;
   - **delegation bounds:** see D.
5. **Generalise the Lean generator.** It works today, but the theorem statements are hand-written in the template string in `check_retraite.py`. Generate theorem statements from the property templates and emit Z3 counterexamples as `decide` lemmas.
   - The Lean project has no Mathlib: core tactics only (`omega`, `split`, `decide`, `simp`).
   - Two inputs of 12 cases each needed `maxHeartbeats 4000000`. Keep case counts small or split the proofs.
6. **Human review stays:** every Z3 finding gets read against the text before it is called a finding, as in the retirement cluster, where one "broken" property turned out to be intended.
7. **Done when:**
   - about 20 clusters are extracted, with a measured extraction accuracy from a hand-checked sample;
   - every property is either proved or has a reviewed counterexample;
   - each finding is classed as wording defect, unintended interaction, or intended.

**Good next clusters:**
- **Allocations familiales (CSS L. 521-1 and D. 521-1 to D. 521-3):** income ceilings by number of children, with a "complément dégressif" meant to smooth the ceiling. That is exactly a no-cliff property: total income (wage plus benefit) never drops when the wage rises, except inside a proved band. It is universal, multi-article, and has real stakes.
- **Income tax (CGI 197, décote, plafonnement du quotient familial):** prove net tax is monotone in income for every household shape, or find where it is not.
- **Contract and procedure deadlines** that chain across articles: "within 15 days of the decision" vs "the decision is issued within 30 days". The graph gives the candidate pairs.

### D. Delegation compliance (law → decree)

A law says "un décret fixe … dans la limite de X" or "ne peut excéder X"; the
decree that applies it sets a value. Check value ≤ X for every case. L. 351-1-1
(highest start age at most 21, duration at most the full-rate duration) is a
worked example, and D. 351-1-1 complies. Use the graph to pair the decree
articles with the law articles they cite. The theorems are universal and
cross-article, and a violation would be a real legality question.

### E. Lower priority

- **Dead text:** 362 articles in force still mention francs; 157 set a deadline "avant le 1er janvier" of 2025 or earlier; some still require sign-off from abolished bodies (ANPE, TGI, conseils généraux). Watch for the blanket substitution clauses ("les références à l'ANPE s'entendent de …"), which make many of these fine.
- **LEGI vs JORF consolidation errors:** for articles created whole by one text and never modified, compare the LEGI text with the JORF text word for word. Needs the JORF dataset (ask first).
- **Delegation loops:** probably close to zero. A cycle in citations is normal; it only matters for definitions.

## Working rules on this project

- **Every number and quote in a public claim is checked against its source.** Say what could not be checked.
- **Hand-check findings before calling them findings,** and report precision with how it was measured.
- **Do not get round Légifrance's bot check.** Use the archive, or ask the owner to open pages.
- **Do not commit, push or open PRs unless the owner asks.** Do not install packages or download new datasets without asking.
- **Plain language in anything public:** readers don't know the L0–L4 labels.

## Update, 10 December 2026 (evening): second pass on Track A *(SUPERSEDED — see v2.3 below)*

> **Superseded:** The counts and reliability claim below ("19 of 19 confirmed", "the reliable core is about 107") did not check which historical version applies in each overseas territory (missing blank table rows inheriting a default version and *spécialité législative* territories where metropolitan amendments do not apply automatically). Use the v2.3 update below instead.

Gemini's `patch_checks.py` counted 874 replacement instructions ("les mots : « X »
sont remplacés …") whose words are not in their target's *current* text. Claude's
`src/patch_history.py` (uncommitted) re-checks each of them:

- it collects every past version of each target from the archive (1,955 versions of 522 articles,
  cached in `data/patch_target_versions.json`);
- it flags any wording that freezes a version, in the source article or in any article of the code
  naming the target ("dans sa rédaction résultant de", "rédaction indiquée dans la colonne de droite"
  tables), since those instructions edit an old text on purpose;
- it checks whether the clause itself names its target ("A l'article X, les mots : …"), because the
  inferred targets (nearest earlier reference, opening of the article) are often wrong.

Result on all 919 failing instructions (874 + 45 case-only), in `results/patch_history.json`:

| class | target named in the clause | target inferred |
|---|---|---|
| trivial (a space around "/", a leading comma) | 42 | 2 |
| frozen version, not checkable without parsing the tables | 274 | 132 |
| words were in an earlier version of the target, gone now | 107 | 12 |
| words in no version of the target | 191 | 159 |

The hand check is in `results/patch_handcheck.json`. It covered 30 drawn at random from the 450 instructions with no freeze wording anywhere, plus 12 more from the 107:

- **Words gone from the target, target named in the clause:** 19 of 19 confirmed. These are adaptations, mostly overseas, that still edit wording their target lost when it was amended. The words left the target between 1992 and 2026, 36 of them since 2020 and 9 in 2026. *(Correction, later same evening: this class was **not** reliable — the 19 of 19 check did not check which version applies in each territory, missing blank rows in overseas version tables that inherit an opening-sentence default version and territories under spécialité législative where metropolitan amendments do not apply automatically. See Track A v2.2 below.)*
- **Words in no version, target named in the clause:** 5 of 12 real. Examples:
  - CRPA R. 572-6 replaces "chambres des métiers" in R. 134-24, which says "chambres de métiers";
  - Code des transports L. 4631-2 deletes "par dérogation" from L. 4462-5, which says "par délégation";
  - CESEDA R. 595-3 replaces "qui disposent d'une semaine" in R. 532-71, which says "d'un délai d'une semaine";
  - Code pénitentiaire L. 774-3 deletes "dans le respect des conditions prévues …" from L. 322-3, which says "dans les conditions prévues …".
  The other 7 have the wrong target: the clause names an article inside quoted text or in a scope phrase ("dans le périmètre défini à l'article …").
- **Target inferred:** 0 of 9 real. Treat this class as noise until target resolution improves.

So the reliable core is about 107 adaptations broken by later amendments, plus perhaps 80 instructions
that never matched (191 × 5/12, a small sample). Gemini's 874 is not a count of defects.

**Next on this track:**
- Resolve targets properly. The target is the article named by the clause's heading preposition ("A l'article X", "Au … de l'article X", "L'article X est ainsi modifié"), never a reference inside quotes.
- Parse the version tables (`html_raw` for the overseas articles) to check the 406 frozen cases against the right version.
- Hand-check 30 more of each class before quoting a number.

## Update, 10 December 2026 (late evening): Track A v2.3 and Tracks B–D after Claude's second pass

### Track A v2.3: strict headings + Lifou cell splitting + sentence-scoped freezes + section-path territories (`src/patch_checks.py`, `src/patch_history.py`)

All items from Claude's first and second review passes were implemented at root cause (zero article-specific special cases) and verified:

1. **Strict target resolution (`src/patch_checks.py`):**
   - Strips quoted spans (`«…»`, `“…”`, `"…"`) before scanning for target articles; binds only to legislative heading prepositions (`A l'article X`, `Au … de l'article X`, `L'article X est [ainsi] modifié`, `Pour l'application … de l'article X`); handles `II. –` en-dashes and trailing letter suffixes (`R. 421-24 A`); separates purely typographical diffs (`œ`/`oe`, hyphens, inner quotes, edge/slash punctuation) into `trivial`.
   - On all 165,362 active code articles: 6,084 replacement/deletion instructions → 3,761 direct clause headings, 1,382 inherited sub-bullet headings, 124 self-article, 816 unresolved → 869 non-case mismatches (+ 39 case-only = 908).

2. **Lifou tables, sentence-scoped freezes, and section-path territories (`src/patch_history.py`):**
   - Parses **20,624 rows across 1,331 overseas version-table articles** (`html_raw` in `data/legi_codes.sqlite`, 20 codes): blank right-hand cells inherit the table's opening default version (`"…sauf mention contraire dans le tableau"`), and multi-territory cells (e.g. `Ordonnance … en Polynésie française / Loi … en Nouvelle-Calédonie`) are split into separate per-territory entries.
   - Inline freeze dates are attached only when the **same sentence** declares a freeze for the target article (or generally without naming specific articles, after stripping `à l'exception/exclusion` clauses), and when a clause's own numbered part (`I`, `II`, `III`…) declares a version in its opening sentence, that date wins over other parts (preserving `Code électoral R. 204 → R. 1` as `frozen_ok` at `2013-10-18`); `has_any_freeze_wording` enforces the same scoping; non-table title-level freeze sentences (e.g. `CSI L. 346-1`) are parsed.
   - Territory resolution follows `clause (quote-stripped) → article opening (quote-stripped) → innermost matching segment of the full LEGI <CONTEXTE> section path (cached in data/patch_src_sections.json, git-ignored) → full article (quote-stripped)`.
   - Adds a `regime` field (`identite`, `specialite`, `mixed`, `unnamed`, per Senate *Règles légistiques* VI.A / CE Ass. 9 Feb 1990, n° 107400) and routes `past_only` in *spécialité législative* territories (NC, PF, WF, TAAF) with no declared version to `past_only_speciality`.
   - **All verification checks pass:** `CSP L. 1541-4 → L. 1122-2` (`2004-08-09`, NC) and `Code électoral R. 204 → R. 1` (`2013-10-18`, part II) are `frozen_ok`; `CASF L. 571-1 → L. 147-4` and `CSP L. 1521-1 → L. 1110-11` are `past_only_speciality`; `CMF R. 773-10/774-10/775-9 → R. 519-8`, `CGCT L. 5843-2 → L. 5721-6-3`, and `L. 5842-4 → L. 5211-7` remain `frozen_rot`; all 8 unnamed Code de commerce (`L. 936-6`, `L. 942-14`, `L. 946-7`, `L. 952-9`, `L. 956-2`, `L. 957-2`) and Code rural (`R. 582-5`, `R. 582-24`) clauses moved to `past_only_speciality`; and `CESEDA R. 591-4/7/11/14` remain `past_only` (while `R. 442-3`, `R. 443-3`, `R. 592-3`, `R. 594-3`, `R. 595-3`, `R. 596-3` are `frozen_ok`).
   - **`frozen_ok` diff from sentence-scoping & cell-splitting (vs. pre-v2.3):** 2 clauses **left** `frozen_ok` (`CSP L. 1521-1 → L. 1110-4`, now `frozen_rot` at `2021-08-02` after wording left `2017-01-14`; `CGCT L. 2573-38 → L. 2311-5`, now `past_only_speciality`, since the 2021 date applies only to `L. 2311-1-1`), and 2 clauses **joined** `frozen_ok` (`CSP L. 1541-4 → L. 1122-2`, `2004-08-09`, NC; `CSP L. 1541-2 → L. 1110-4-1`, `2016-01-26`, PF).

Non-case `direct_heading` breakdown (`results/patch_history.json`), showing both total clauses and distinct `(target, old_text)` pairs:

| class | direct heading (total) | distinct `(target, old_text)` | regime split & verified notes |
|---|---:|---:|---|
| `frozen_ok` | 65 | 38 | 62 spécialité, 3 identité (incl. CESEDA `R. 442-3`/`R. 443-3`/`R. 592-3`, `CSP L. 1541-4 → L. 1122-2`, `CSP L. 1541-2 → L. 1110-4-1`, and `Code électoral R. 204 → R. 1`) |
| `frozen_rot` | 10 | 6 | all 10 spécialité: **7 / 10 (5 distinct)** confirmed pinned-version failures (`CMF R. 773-10/774-10/775-9 → R. 519-8`, `CGCT L. 5843-2 → L. 5721-6-3`, `CGCT L. 5842-4 → L. 5211-7`, `CSP L. 1521-1 → L. 1110-4`, `CSI L. 346-2 → L. 313-4`); 3 are DILA XML `l' article` spaces (`D. 633-13`) |
| `past_only` | 62 | 53 | all 62 identité, **all 62 hand-checked**: **61** clauses quoting words the target does not contain (plus 1 symbol-only change, `Code rural R. 571-24 → R. 511-43`, `"1 et 3"` → `"1° et 3°"`). Includes the 10 freed from `frozen_unparsed` (`Code de commerce L. 922-4`; `CGPPP L. 5432-2`; `CGCT R. 5832-1`; `CCH R. 861-5`; `CASF R. 543-1`; `Code de l'éducation R. 162-2`, `R. 163-2`, `R. 164-2`; `Commande publique R. 2623-1`, `R. 2643-1`). Three (`CCH R. 861-5`, `Commande publique R. 2623-1` and `R. 2643-1`) quote a version of the target that never came into force, so describe the group as *"words the target does not contain"*, not *"no longer contains"*. |
| `past_only_speciality` | 38 | 34 | all spécialité with no declared version; undetermined (incl. the 8 Commerce/Rural section-path clauses, `CASF L. 571-1 → L. 147-4`, `CSP L. 1521-1 → L. 1110-11`, `CSP D. 3844-3 → R. 3222-6`, `CGCT L. 2573-38 → L. 2311-5`, and `CCP L. 3361-2 → L. 3133-11`, which adapts an article omitted from `L. 3361-1`) |
| `frozen_never` | 131 | 75 | 126 spécialité, 2 identité, 3 mixed; in the 30-item sample (`patch_handcheck_v2.json`): 11 substance slips, 11 typography/grammar, 3 absent clauses, 5 wrong targets |
| `never` | 138 | 96 | 66 identité, 63 spécialité, 9 unnamed; in the 30-item sample: 15 substance slips, 8 typography/grammar, 3 absent clauses, 4 comma/accent diffs, 0 wrong targets |
| `frozen_unparsed` | 9 | 9 | all spécialité; freeze wording applies to target, no date parsed |

3. **Hand-check of the 7 previously unread `past_only` cases from item 2:**
   - **6 confirmed real mismatches (identité):** `Code rural D. 373-6 → D. 343-4` (Saint-Martin; target rewritten 2016-08-24; note `D. 373-6` is scoped to the 2014 programming period); `Code de l'environnement R. 651-5 → R. 123-3` and `R. 651-5 → R. 123-13` (Mayotte; both rewritten 2012-06-01); `R. 651-9 → R. 141-9` (Mayotte; DIREN → DREAL 2011-07-14); `R. 652-12-1 → R. 212-6` (Mayotte; rewritten 2018-10-07; note `R. 652-12-1` is a spent transitional clause for the first SDAGE); `L. 653-1 → L. 322-6-2` (Mayotte; `L. 5112-9` dropped 2010-07-14).
   - **1 moved to `past_only_speciality`:** `CSP D. 3844-3 → R. 3222-6` (section path `Titre IV : Nouvelle-Calédonie et Polynésie française`; no declared freeze version).

4. **Verified 2026 standalone examples:**
   - **Customs code (enacted 8 April 2026, in force 1 May 2026): 2 distinct bugs across 3 clauses** — `L. 724-5` (Saint-Barthélemy) and `L. 784-6` (TAAF) both replace `"L. 423-25"` in `L. 443-5`, which does not contain `"L. 423-25"`; `L. 782-2` (TAAF) replaces `"par le règlement"` in `L. 222-6`, which says `"du règlement"`.
   - **5 live June–July 2026 *identité législative* breaks:** 4 in CESEDA (`R. 591-4`, `R. 591-7`, `R. 591-11 → R. 531-11`; `R. 591-14 → R. 521-9`, broke 8 June 2026) + 1 in CCH (`L. 861-5 → L. 822-2`, broke 1 July 2026; `L. 861-5` expires 1 January 2028).
   - **1 live 2026 title-freeze desync (`frozen_rot`):** `CSI L. 346-2 → L. 313-4` (frozen at 3 August 2026 via `L. 346-1` after `"articles L. 762-1 et L. 762-2"` left `L. 313-4` in Aug 2018).

### Track B, C, and D updates (all uncommitted)

- **Track B (`src/graph_checks.py`):** Keyed by `(text_cid, norm_num)`, added word/number boundaries to `mentions()`, scoped `is_deliberate()` to ±180 chars, dropped empty-`etat` LEGI placeholders (16 refs), and treated any article number with a non-`MORT_NE` version covering the archive date `2026-11-08` (3 refs) or returning via `VIGUEUR_DIFF` (9 refs) as live. Strict verified counts (matching Claude's independent check): **3,314** dangling references from codes; **1,902** code references to repealed articles not closing a range (from **1,560** unique code articles); **171** from 2026 repeals; **214** `basis_gone`. The 50-item random hand-check (`results/dangling_sample50.json`, seed `20261210`) covers the **1,902** group only and confirmed **49 / 50** (sole exception: `Code des pensions civiles L. 63`, a bad DILA XML link). Do not extrapolate 49/50 to the other totals.
- **Track C (`lean/FrLaw/AllocationsFamiliales.lean`):** Formalized the standard monthly *allocations familiales* + *complément dégressif* (`CSS L. 521-1`, `L. 521-3`, `R. 521-1`, `D. 521-1`, `D. 521-3`; excluding shared custody `R. 521-3`, `R. 521-4` and the one-year flat allowance `D. 521-2`). Proved 7 multi-article theorems (`bracket1_rate_is_4x`, `bracket2_rate_is_2x`, `total_resources_no_cliff`, `emtr_100pct_plateau_above_P1`, `emtr_100pct_plateau_above_P2`, `band_collision_creates_cliff`, `continuous_at_P1`). Under `R. 532-3` (via `D. 521-4`), `R` is taxable income from two years before payment (`N-2`), so the monotonicity theorem compares steady-state annual levels. With the ceilings in `D. 521-3`, `P1 + 2·B3 > P2` occurs roughly around 15–24+ children depending on age bonuses and BMAF. `cd lean && lake build` passes (34 jobs, 0 errors, 0 `sorry`).
- **Track D (`src/delegation_checks.py`):** **Not yet tested.** Printed funnel: `12,964` active `R./D. → delegating L.` pairs → `801` decrees with a readable value → `822` statutes with a readable bound → `42` both → `15` same unit → **`4`** reach a comparison. Because compound French number words (`"vingt et un"`) are not parsed and the decree sentence must repeat the statute's article number, even `CSS L. 351-1-1 / D. 351-1-1` is missed. Do not report this as "0 breaches".
