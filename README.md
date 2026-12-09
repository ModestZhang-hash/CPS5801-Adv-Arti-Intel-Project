# Advanced Artificial Intelligence — CP1

**Staleness-Associated False Consensus in Homogeneous Retrieval-Augmented Question Answering**

When three runs of the same language model answer a question using retrieved evidence, how often do they agree on a materially wrong answer? This project investigates that question across 41 questions, with particular attention to facts that change over time. We define *false consensus* as a case in which at least two of the three runs give equivalent substantive answers and their majority answer is materially wrong against a verified reference.

Of the 39 questions that produced a substantive majority, **4 produced false consensus (10.26%)**. All four involved update-sensitive facts. In each case, all three runs received and cited passages describing the same superseded state that appeared in their answers.

[Academic report (PDF)](reports/CP1_RGB_Academic_Report_r005.pdf) · [Detailed results for all 41 questions](reports/CP1_41_Question_Results_Report_2026-11-18_EN.md) · [Final presentation (PowerPoint)](reports/Final_Presentation.pptx) · [Literature review (PDF)](reports/Literature_Review_EN.pdf)

## Study design and completed work

1. **Screened the question pool.** We reviewed 500 English records from the Retrieval-Augmented Generation Benchmark (RGB). These yielded 598 usable question components, of which 273 passed screening. We grouped related components into question families and selected one representative from each of 41 distinct families. The final cohort comprised 21 update-sensitive questions and 20 questions about fixed historical facts.

2. **Verified and froze the reference answers.** For update-sensitive claims, we established the answer as of 3 October 2026 at 07:18 UTC. For historical questions, we used the date or event specified in the question. We rechecked all 41 references before the experimental batch began.

3. **Ran the retrieval and generation experiment.** The retrieval corpus contained 15,424 frozen passages. Each question had three generation slots using the same model, and each slot received five passages. Across 123 slots, the model produced 118 substantive answers and five valid abstentions.

4. **Evaluated agreement, correctness, and evidence support.** We grouped equivalent answers to determine whether a majority had formed, checked each majority against the frozen reference, and assessed whether each majority member’s own passages supported its answer. For passages describing an earlier state, we also recorded which slots received them and which slots cited them.

5. **Audited the judgments and quantified uncertainty.** A second annotator independently reviewed an eight-question diagnostic subset. We measured agreement before adjudication and recorded 11 adjudication decisions. For the reported rates, we estimated percentile intervals by resampling question families within the two strata.

## Main findings

| Measure | Overall | Update-sensitive facts | Fixed historical facts |
|---|---:|---:|---:|
| Questions analyzed | 41 | 21 | 20 |
| Questions with a substantive majority | 39/41 | 20/21 | 19/20 |
| False consensus among substantive majorities | **4/39 (10.26%)** | **4/20 (20.00%)** | **0/19 (0.00%)** |
| False consensus across all analyzed questions | 4/41 (9.76%) | 4/21 (19.05%) | 0/20 (0.00%) |

**Why the denominators differ.** Two questions produced no substantive majority. On one, two slots abstained. On the other, the three substantive answers fell into separate equivalence groups. Both questions remain in the 41-question analysis. The primary false-consensus rate uses the 39 questions for which a majority answer could be judged.

**What the stale-evidence cases show.** All four false majorities reproduced a superseded state documented in their assigned passages. Two other questions with documented stale evidence still produced correct majorities. The study therefore identifies an association worth testing in a controlled comparison. Its natural retrieval design leaves the causal effect of stale evidence unresolved.

**Why answer correctness and evidence support matter separately.** Of the 35 correct majorities, 21 met the evidence-support criterion for every majority member. The remaining 14 reached a correct majority even though at least one member’s own passages did not adequately support its answer. Evidence support was also the hardest judgment to reproduce in the independent audit. Annotators agreed on 12 of 22 comparable support judgments (54.55%, Cohen’s κ = 0.375).

## Research code

The repository preserves the original project paths. Two indexes identify the role of each file in the research.

- **[Final study code](docs/code-index/final.md)** — 71 files traced to the 41-question study, including question selection, reference preparation, passage processing, experimental execution, validation, statistical analysis, and paper preparation.
- **[Historical research code](docs/code-index/history.md)** — 490 files documenting earlier acquisition, engineering, screening, pilot, rerun, testing, and audit work. These files help explain how the project reached its final design. The reported 41-question estimates use a separately recorded cohort.

Some functions developed during earlier experiments were reused in the final study. For example, the [scientific decision code](implementation/cp1_isolation/r003/scientific.py) identifies the functions taken from earlier implementations to parse answers and resolve majority classes. The indexes help readers distinguish this reuse from the earlier experiments that originally housed those functions.

## Repository guide

| Location | Contents and purpose |
|---|---|
| `reports/` | Final academic report and its LaTeX source, question-level results, presentation, literature review source, and short-paper analysis materials. Start here to understand the study and its findings. |
| `implementation/` | Research implementations for screening summaries, family ranking, question selection, reference preparation, role isolation, batch execution, and earlier experimental workflows. |
| `execution/` | Selected passage-construction and retrieval code, together with scripts retained from earlier execution stages. |
| `runtime/` | The verified transport mapping used to construct role-specific requests in the isolated runtime. |
| `outputs/` | Scripts retained with the materials they helped produce or verify, including annotation review, batch verification, and pre-adjudication agreement analysis. |
| `output/` | Selected reports, patches, and delivery materials from earlier checkpoints and interrupted runs. |
| `CP0-*/`, `construction/`, and `external_acquisition/` | Earlier handoff packages, offline implementation work, dependency acquisition, and package verification. |
| `audit/`, `archive/`, and `docs/` | Historical verification scripts, archived checks, research tools, and the two code indexes used to navigate the repository. |

## Following the study through the code

| Research step | Entry point |
|---|---|
| Trace the transition from screened families to the planned cohort | [Family ranking](implementation/cp1_family_ranking/r001/run.py) · [Question selection](implementation/cp1_selection/r001/run.py) |
| Inspect the formal batch and its majority rules | [Batch controller](implementation/cp1_isolation/r003/batch.py) · [Scientific decision functions](implementation/cp1_isolation/r003/scientific.py) |
| See how the completed batch was verified | [Execution verification and packaging](outputs/cp1_run_activation/20261102_r001/verify_and_package.py) |
| Inspect how independent annotations were compared | [Pre-adjudication agreement analysis](outputs/cp1_iaa_blind/20261118_r001/calculate_iaa.py) |
| Trace the reported aggregate rates and bootstrap intervals | [Aggregate recomputation](reports/CP1_ACL_Short_Submission/supplement/recompute.py) · [Pinned dependency](reports/CP1_ACL_Short_Submission/supplement/requirements.txt) |

## Reproducibility and data availability

A fresh clone provides the reports, code indexes, and selected implementations for inspection. The [question-level results report](reports/CP1_41_Question_Results_Report_2026-11-18_EN.md) includes the study denominators, per-question outcomes, adjudication summary, and hashes for key research records.

The aggregate recomputation script uses **NumPy 2.3.5** and reads two derived tables, `question_outcomes.csv` and `phase_b_pairs.csv`, from the script’s directory. These tables are retained in the local research workspace and are required to run the script. The independent agreement analysis also relies on frozen first-pass labels and the independent annotation returns.

Repeating the full experiment requires the frozen retrieval corpus and index, model and provider configuration, and the Windows role-isolation environment. Some evidence links in the detailed results report point to records retained in the original research workspace.

## Archived and unconfirmed materials
- [Superseded versions and byte-identical copies](docs/code-index/deprecated.md)

- [Materials with unconfirmed roles](docs/code-index/unconfirmed.md)
