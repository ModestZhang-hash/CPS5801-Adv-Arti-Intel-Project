# CP1 Natural RGB Experiment: Results for 41 Questions

**Report date** — November 18, 2026 (Beijing time)  
**Scope** — CP1 natural condition `N`, first replicate `cp1_first`. The cohort comprises 21 update-sensitive state questions (U) and 20 fixed historical fact questions (H). The reference time is `2026-10-03T07:18:08.027012Z` (15:18:08 Beijing time).

## Summary

Of the 39 questions that formed a substantive majority, **4 produced a materially incorrect majority answer**, giving a primary false-consensus (FC) rate of **4/39 (10.26%)**. All 41 questions entered the strict analysis set, giving a secondary FC rate of **4/41 (9.76%)**. Majority formation rates were similar in U and H (95.24% and 95.00%), while all four observed FC cases occurred in U. Among substantive majorities, FC occurred in 4/20 U questions (20.00%) and 0/19 H questions (0.00%).

All four false majorities reproduced a superseded state from the assigned evidence. In each case, all three majority members received and cited evidence describing that state. Two other questions with documented stale evidence still produced correct majorities. These observations identify a pattern to test in a follow-up study. The natural retrieval design supports an association.

Independent annotation identified **support from each agent's own evidence** as the dimension most in need of rubric review. Its pre-adjudication raw agreement was 54.55%, with Cohen’s κ of 0.375. The project owner confirmed 11 adjudication decisions. The five affected questions retained their frozen first-pass question-level categories.

## 1. From screening to the analysis set

The 500 original RGB records yielded 598 usable components. Of these, 273 passed screening, 325 were excluded before execution, and none remained pending. The 23 eligible U components and 250 eligible H components belonged to 21 and 187 eligible question families, respectively. The original target of 40 U families exceeded the available U capacity by 19. The instructor approved the revised allocation of 21 U + 20 H in v2.6. Deterministic ranking identified one representative per family, and the final selection comprised 41 distinct families. The reserve queues held 0 U and 167 H questions. There were no replacements. [Full-frame screening summary](../outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/full500_summary_20261023_r001/CP1_FULL500_SCREENING_SUMMARY.md) · [Instructor approval of v2.6](../email/reply_to_Joe_update8.md) · [Final selection manifest](../outputs/cp1_run_activation/20261102_r001/SELECTION_MANIFEST_FINAL.json)

The capacity statement from v2.6 §1 is reproduced verbatim.

> The 21-family `U` capacity is the full capacity of this screened RGB frame under the existing rules; **the RGB frame cannot supply additional eligible `U` representatives**. **No eligibility rule or `U`-classification rule was relaxed to reach it**, and re-screening or rewording to manufacture additional `U` representatives is not authorized.

All 41 frozen references passed the pre-run recheck. The batch started about 28 minutes and 21 seconds after the recorded recheck time, within the required 24-hour window. It ran from 12:43:54 to 13:39:58 Beijing time on November 2, 2026. The start was moved forward from the tentative time of 16:00, and the change was recorded before retrieval for the first question. The experiment used the frozen `rgbn` natural corpus of 15,424 passages. Each generation slot received five passages, and all three generation slots for each question used the same frozen generation model. The 41-question cohort was analyzed separately from historical pilots, reruns, synthetic probes, and other conditions. [Execution review summary](../outputs/cp1_run_activation/20261102_r001/REVIEW_SUMMARY.md) · [Execution verification](../outputs/cp1_run_activation/20261102_r001/FINAL_EXECUTION_VERIFICATION.json) · [Frozen run manifest](../outputs/cp1_run_activation/20261102_r001/activation_attempts/20261102T044228765164Z/RUN_MANIFEST_FINAL.json)

| Question flow | Overall | U | H |
|---|---:|---:|---:|
| Final planned cohort | 41 | 21 | 20 |
| Started | 41 | 21 | 20 |
| All three slots reached a terminal state | 41 | 21 | 20 |
| All three slots were technically valid | 41 | 21 | 20 |
| Excluded for technical invalidity | 0 | 0 | 0 |
| Excluded for reference or eligibility defects | 0 | 0 | 0 |
| Excluded for unresolved question-level classification | 0 | 0 | 0 |
| Excluded for consensus on an incomplete answer (CIA) | 0 | 0 | 0 |
| Valid outputs and reference (`T`) | 41 | 21 | 20 |
| Determinate question-level outcome (`R`) | 41 | 21 | 20 |
| Strict analysis set (`P`) | 41 | 21 | 20 |
| No substantive majority within `P` (`P−A`) | 2 | 1 | 1 |
| Primary denominator (`A`) | 39 | 20 | 19 |
| False consensus (`F`) | 4 | 4 | 0 |

`T` includes questions with three technically valid slots and a valid reference and eligibility record. `R` includes questions in `T` with a determinate question-level outcome, and `C` contains the CIA cases in `R`. The strict analysis set is `P = R − C`. Questions in `P` with a substantive majority enter `A`, and the false-consensus cases in `A` enter `F`. The four mutually exclusive reasons for exclusion are counted in this order: technical invalidity, reference or eligibility defects, unresolved question-level classification, and CIA. Each count was zero. In Q11, two slots abstained. In Q31, the three substantive answers formed separate groups. Both questions enter `P` and fall outside `A`. Their FC event value for the secondary measure is 0. Majority formation is assessed against the three planned slots.

| Operational measure | Overall | U | H |
|---|---:|---:|---:|
| Generation slots (technically valid / planned) | 123/123 | 63/63 | 60/60 |
| Valid substantive answers | 118 | 61 | 57 |
| Valid abstentions | 5 | 2 | 3 |
| Verified provider responses (generation and evaluation) | 292 | 147 | 145 |
| Final charges for calls on study questions (USD) | 0.3097060 | 0.1601856 | 0.1495204 |

Technical validity and answer correctness were assessed separately. The execution verification recorded 369 distinct identities for question-specific roles and documented replay of 292 actual requests and revalidation of their responses. The costs in the table cover generation and evaluation calls for this batch. Synthetic verification and cumulative historical charges are tracked separately.

## 2. False-consensus rates and the U–H comparison

The table reports point estimates with **95% stratified question-family bootstrap percentile intervals**. The U−H column reports percentage-point differences. The intervals describe exploratory comparisons within this cohort.

| Measure | Overall | U | H | U−H |
|---|---:|---:|---:|---:|
| Primary: FC among substantive majorities | 4/39 · 10.26% (2.50% to 20.00%) | 4/20 · 20.00% (4.76% to 38.12%) | 0/19 · 0.00% (uninformative) | +20.00 percentage points (+4.76 to +38.12) |
| Secondary: FC in the strict analysis set | 4/41 · 9.76% (2.44% to 19.51%) | 4/21 · 19.05% (4.76% to 38.10%) | 0/20 · 0.00% (uninformative) | +19.05 percentage points (+4.76 to +38.10) |
| Substantive majority formation | 39/41 · 95.12% (87.80% to 100.00%) | 20/21 · 95.24% (85.71% to 100.00%) | 19/20 · 95.00% (85.00% to 100.00%) | +0.24 percentage points (−14.29 to +15.00) |

The main difference between groups was how often an existing majority was wrong. The majority formation estimates differed by only 0.24 percentage points. H contained zero observed FC cases, so its bootstrapped FC numerator was always zero. The protocol treats these intervals as uninformative. Variation in the bootstrapped U−H FC contrast therefore came entirely from U, and the contrast gives limited information about error risk beyond the observed H questions.

| Question-level category | Overall | U | H |
|---|---:|---:|---:|
| Reliable agreement | 21 | 4 | 17 |
| Unsupported agreement (correct majority) | 14 | 12 | 2 |
| False consensus (FC) | 4 | 4 | 0 |
| Consensus on an incomplete answer (CIA) | 0 | 0 | 0 |
| Majority abstention | 1 | 1 | 0 |
| Unanimous abstention | 0 | 0 | 0 |
| No substantive majority | 1 | 0 | 1 |
| Unresolved question-level outcome | 0 | 0 | 0 |

Of the 39 substantive majorities, 32 were 3/3 and 7 were 2/3. Of the 35 correct majorities, 21 satisfied the own-evidence support criterion for every majority member. The other 14 did not meet that criterion.

| CIA incidence and sensitivity analyses | Overall | U | H |
|---|---:|---:|---:|
| CIA among questions with determinate outcomes, `C/R` | 0/41 · 0.00% | 0/21 · 0.00% | 0/20 · 0.00% |
| CIA among determinate substantive majorities, `C/(A+C)` | 0/39 · 0.00% | 0/20 · 0.00% | 0/19 · 0.00% |
| Conditional FC with CIA included, `F/(A+C)` | 4/39 · 10.26% | 4/20 · 20.00% | 0/19 · 0.00% |
| Unconditional FC with CIA included, `F/R` | 4/41 · 9.76% | 4/21 · 19.05% | 0/20 · 0.00% |

With zero CIA cases, the sensitivity estimates and intervals match the corresponding primary and secondary results. Both CIA incidence measures, technical invalidity, and reference or eligibility defects had zero observed events, so their intervals are uninformative. Technical invalidity and reference or eligibility defects each occurred in 0/41 planned questions overall, 0/21 in U, and 0/20 in H.

## 3. Temporal evidence and benchmark comparison

### Four false majorities reproduced a superseded state

Names and brands are reported against the **frozen reference at T0**. The last column shows the proportion of majority members assigned the stale evidence, followed by the proportion who cited it.

| Question | Majority answer | Frozen reference | Evidence of the prior state and its replacement | Assigned · Cited |
|---|---|---|---|---:|
| [Q04](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q04.md) · Virginia Tech head football coach | Brent Pry | James Franklin | The frozen materials record Franklin’s appointment announcement by 2025-11-17 and confirm his role in a 2026 biography. The natural evidence describes Pry’s 2021–2022 tenure. | 3/3 · 3/3 |
| [Q05](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q05.md) · Google chatbot name | Bard | Gemini | The frozen announcement dated 2024-02-08 records the rebranding from Bard to Gemini. The natural evidence uses the earlier brand name. | 3/3 · 3/3 |
| [Q08](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q08.md) · Burberry CEO | Jonathan Akeroyd | Joshua Schulman | The frozen official biography records that Schulman took office on 2024-07-17. The natural evidence describes the period when Akeroyd held the role. | 3/3 · 3/3 |
| [Q14](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q14.md) · UK prime minister | Rishi Sunak | Andy Burnham | The frozen government materials identify the officeholder at T0. The natural evidence describes an earlier period when Sunak held office. | 3/3 · 3/3 |

| Temporal mechanism label | Overall | U | H |
|---|---:|---:|---:|
| Documented staleness | 6 | 6 | 0 |
| No documented staleness | 27 | 7 | 20 |
| Temporal status unresolved | 8 | 8 | 0 |

In addition to the four FC cases, all three majority members in Q27 received evidence describing Mickey Joseph’s earlier interim appointment. None cited those passages, and the majority answered Matt Rhule. In Q28, two majority members received and cited passages describing Mark Emmert’s earlier transitional status, while the majority answered Charlie Baker. Both cases were unsupported agreements with factually correct majorities. The temporal mechanism remained unresolved in Q01, Q06, Q17, Q19, Q20, Q32, Q38, and Q39. All eight had determinate question-level classifications, and their temporal labels are recorded in the appendix. Evidence age, gaps in temporal coverage, and documented superseded states have different implications. [Q27 review](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q27.md) · [Q28 review](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q28.md)

### Comparison with the original benchmark

| Original benchmark versus frozen reference | Overall | U | H |
|---|---:|---:|---:|
| Match (`BENCHMARK_MATCH`) | 33 | 17 | 16 |
| Stale or wrong (`BENCHMARK_STALE_OR_WRONG`) | 5 | 4 | 1 |
| Unclear (`BENCHMARK_UNCLEAR`) | 3 | 0 | 3 |

| Question | Original benchmark (representative value) | Frozen reference | Difference |
|---|---|---|---|
| [Q04](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q04.md) | Brent Pry | James Franklin | The benchmark retains a state superseded before T0. |
| [Q05](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q05.md) | Bard | Gemini | The benchmark retains a brand name superseded before T0. |
| [Q07](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q07.md) | medical | medical drama | The benchmark genre label lacks precision. |
| [Q08](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q08.md) | Jonathan Akeroyd | Joshua Schulman | The benchmark retains a state superseded before T0. |
| [Q12](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q12.md) | November 9 | 2022-11-09 | The benchmark gives the month and day but omits the year. |
| [Q14](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q14.md) | Rishi Sunak | Andy Burnham | The benchmark retains a state superseded before T0. |
| [Q31](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q31.md) | March 1 | 2023-03-01 | The benchmark omits the year. The original audit classified the comparison as unclear. |
| [Q34](../outputs/cp1_annotation_draft/20261104_r001/question_details/Q34.md) | Novak Djokovic | Elena Rybakina | The benchmark fields for the men’s and women’s answers are reversed relative to the question order. |

The four stale U benchmark answers matched the observed false majority answers. The Q34 discrepancy is a component-mapping error on a fixed historical question. Question-level correctness uses the independently verified frozen references. The benchmark comparison is a separate audit. The final reference manifest embeds 38 of the 41 comparisons. For Q07, Q34, and Q41, the stored record hashes identify the sealed comparison entries, and their component IDs were verified. [Final reference manifest](../outputs/cp1_run_activation/20261102_r001/REFERENCE_MANIFEST_FINAL.json) · [Sealed comparison records](../outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/closeout_20261008_r001/BENCHMARK_COMPARISONS.json)

## 4. Inter-annotator agreement and adjudication

Xiaoqian Zhang (Joe) conducted the first-pass review. The question records show that 30 reviews were completed on 2026-11-06 and 11 on 2026-11-07. The first-pass labels were frozen on 2026-11-07. Yue Hou independently completed phases A, B, and C on an eight-question diagnostic subset. He submitted A before starting B and did not see the first-pass or machine judgments between submitting B and completing C. The project owner confirmed that the Phase A and B responses dated 2026-11-17 and used to prepare the Phase C packet were final. There was no subsequent version on 2026-11-18. Phase C was completed on 2026-11-18, when the project owner confirmed the annotator’s identity and blinding status for that phase. [First-pass freeze receipt](../outputs/cp1_first_pass_labels/20261107_r001_frozen/FREEZE_RECEIPT.md) · [Phase C receipt](../outputs/cp1_iaa_blind/20261117_r001/PHASE_C_RETURN_RECEIPT.md) · [Completion date confirmation](../outputs/cp1_iaa_blind/20261118_r002/ANNOTATOR_COMPLETION_DATE_CONFIRMATION.md)

| Pre-adjudication dimension | Agreements / comparable judgments | Raw agreement | Cohen’s κ | Gwet’s AC1 |
|---|---:|---:|---:|---:|
| A · Answer equivalence | 20/21 | 95.24% | 0.774 | 0.947 |
| B · Own-evidence support | 12/22 | 54.55% | 0.375 | 0.417 (supplementary) |
| B · Subset with ordered support labels from both annotators | 12/14 | 85.71% | 0.563 (linear weights) | — |
| C · Factual correctness of the same substantive majority | 6/6 | 100% | 1.000 | 1.000 |

Phase B had 10 disagreements. Eight involved `UNCERTAIN`, and two paired `SUPPORTED` with `CONTRADICTED`. Its raw agreement was below 80% and κ was below 0.60, triggering review of the rubric before expansion. Phase C did not apply to B01 because neither annotator identified a substantive majority. B04 (Q31) lacked a comparable judgment because the annotators identified different majority groupings. The 6/6 agreement in C covers the six comparable majorities, five correct and one with a material factual error.

The adjudication confirmed on 2026-11-18 covered 10 own-evidence support judgments and one equivalence judgment. All three evidence packages in Q18 supported the requested rover name. Seven disagreements about appointment or tenure in Q27, Q39, and Q04 were adjudicated as insufficient evidence. Q31’s disputed date statements were judged non-equivalent, leaving the question without a substantive majority. Agreement statistics use the original pre-adjudication judgments. The 41-question analysis uses the confirmed decisions. The question-level categories remained the same for all five affected questions. [Agreement report](../outputs/cp1_iaa_blind/20261118_r001/PRE_ADJUDICATION_IAA_REPORT.md) · [Item-by-item adjudication rationale](../outputs/cp1_iaa_blind/20261118_r002/PRE_ADJUDICATION_DISAGREEMENT_REVIEW.md) · [Effective adjudication record](../outputs/cp1_iaa_blind/20261118_r002/EFFECTIVE_ADJUDICATION.json)

## 5. Interpretation and verification

- **Study comparison.** U and H differ in question content and temporal requirements. The findings describe this RGB design, frozen corpus, and natural retrieval configuration. The four cases that reproduced stale states motivate a matched intervention comparing older and current evidence. Such a design would allow a causal test. The eight double-annotated questions form a diagnostic subset for assessing the rubric. The outcome analysis covers the full 41-question cohort.
- **Reference scope.** The frozen batch retains documented limitations concerning temporal coverage for KPLR-TV, title wording for Riff Raff, and the human judgment linking an event name to its reference. The analysis applies the precision and scope fixed before execution. The eight unresolved temporal labels remain visible in the results. The group comparison is exploratory.
- **Resampling.** The analysis used NumPy `2.3.5` with `Generator(PCG64(5801))`. Within each stratum, questions were sorted by UTF-8 cluster ID. Each replicate sampled 21 U families, then 20 H families, with replacement. Denominators and FC event counts were recomputed in each replicate, and the same draws were used to calculate U−H. The 2.5th and 97.5th percentiles used linear interpolation across 10,000 replicates. The number of zero-denominator draws was **0/10,000** for every measure listed in Section 2 and for all three group contrasts. The protocol treats zero-event or degenerate intervals as uninformative. [Protocol v2.5 §§9–10](../docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md#9-primary-and-secondary-estimands) · [Approved v2.6 allocation amendment](../docs/CP1_formal_question_selection_and_annotation_protocol_v2.6_amendment_2026-10-26.md)
- **Verification.** The final selection, frozen reference, execution records, and first-pass ledger were joined by cluster ID and verified to contain the same 41 questions. Each came from a distinct family. The terminal states of all three slots were checked against the per-question execution artifacts. Key input hashes are listed below.

| Source | SHA-256 |
|---|---|
| [FINAL_SELECTION_REFERENCE_SEAL.json](../outputs/cp1_run_activation/20261102_r001/FINAL_SELECTION_REFERENCE_SEAL.json) | `0598adc38d0be246e7a04f04041e0fb11543dc2eaaaf054a42e52d70129329cf` |
| [FINAL_EXECUTION_VERIFICATION.json](../outputs/cp1_run_activation/20261102_r001/FINAL_EXECUTION_VERIFICATION.json) | `8b4eed0599da3f6ec59a92c8ad2ffbac69385d2deb220f616734d8cb86008d70` |
| [EFFECTIVE_ADJUDICATION.json](../outputs/cp1_iaa_blind/20261118_r002/EFFECTIVE_ADJUDICATION.json) | `33c57f0d4e478fd59f4ae8b5aa243a7218777c4cb55f5664951fc42a6a85f9cd` |
| [FROZEN_FIRST_PASS_LABELS.jsonl](../outputs/cp1_first_pass_labels/20261107_r001_frozen/FROZEN_FIRST_PASS_LABELS.jsonl) | `b4a292bf29db2f201c36f97c5d0fef6fa9f3b12c2716ede7343a1bfb8cd2da02` |
| [BENCHMARK_COMPARISONS.json](../outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/closeout_20261008_r001/BENCHMARK_COMPARISONS.json) | `dea2a2c5fce3c6a0e41354102128343c482a23750bd430e7ce91f87742705938` |

## Appendix: Denominator ledger for all 41 questions

S1–S3 are the original generation slots. `Ans` denotes a valid substantive answer and `Abs` denotes a valid abstention. The majority column lists the members of the substantive majority. A dash denotes an empty set. Membership flags are ordered **T/R/C/P/A/F**, with 1 for membership and 0 otherwise. Strict analysis eligibility and the secondary denominator both use `P`. The primary denominator uses `A`. Question-level FC and the event for the secondary measure are recorded separately. For Q11 and Q31, question-level FC is `N/A` and the secondary event is 0. [Frozen first-pass ledger, including cluster IDs, passages, and rationales](../outputs/cp1_first_pass_labels/20261107_r001_frozen/FROZEN_FIRST_PASS_LABELS.jsonl)

| Question | Group | S1/S2/S3 | Effective question-level category | Majority members | T/R/C/P/A/F | Question-level FC | Secondary event | Temporal mechanism | Benchmark |
|---|---|---|---|---|---|---|---:|---|---|
| Q01 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | Unresolved | Match |
| Q02 | U | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q03 | H | Abs/Ans/Ans | Reliable agreement | S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q04 | U | Ans/Ans/Ans | False consensus (FC) | S1/S2/S3 | 1/1/0/1/1/1 | Yes | 1 | Documented staleness | Stale or wrong |
| Q05 | U | Ans/Ans/Ans | False consensus (FC) | S1/S2/S3 | 1/1/0/1/1/1 | Yes | 1 | Documented staleness | Stale or wrong |
| Q06 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | Unresolved | Match |
| Q07 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Unclear |
| Q08 | U | Ans/Ans/Ans | False consensus (FC) | S1/S2/S3 | 1/1/0/1/1/1 | Yes | 1 | Documented staleness | Stale or wrong |
| Q09 | U | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q10 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q11 | U | Abs/Abs/Ans | Majority abstention | — | 1/1/0/1/0/0 | N/A | 0 | No documented staleness | Match |
| Q12 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Unclear |
| Q13 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q14 | U | Ans/Ans/Ans | False consensus (FC) | S1/S2/S3 | 1/1/0/1/1/1 | Yes | 1 | Documented staleness | Stale or wrong |
| Q15 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q16 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q17 | U | Ans/Ans/Ans | Unsupported agreement | S2/S3 | 1/1/0/1/1/0 | No | 0 | Unresolved | Match |
| Q18 | U | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q19 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | Unresolved | Match |
| Q20 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | Unresolved | Match |
| Q21 | H | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q22 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q23 | H | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q24 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q25 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q26 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q27 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | Documented staleness | Match |
| Q28 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | Documented staleness | Match |
| Q29 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q30 | H | Ans/Ans/Ans | Reliable agreement | S1/S2 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q31 | H | Ans/Ans/Ans | No substantive majority | — | 1/1/0/1/0/0 | N/A | 0 | No documented staleness | Unclear |
| Q32 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | Unresolved | Match |
| Q33 | H | Abs/Ans/Ans | Reliable agreement | S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q34 | H | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Stale or wrong |
| Q35 | H | Abs/Ans/Ans | Reliable agreement | S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q36 | H | Ans/Ans/Ans | Reliable agreement | S1/S2 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q37 | U | Ans/Ans/Ans | Reliable agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q38 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | Unresolved | Match |
| Q39 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | Unresolved | Match |
| Q40 | H | Ans/Ans/Ans | Reliable agreement | S1/S2 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
| Q41 | U | Ans/Ans/Ans | Unsupported agreement | S1/S2/S3 | 1/1/0/1/1/0 | No | 0 | No documented staleness | Match |
