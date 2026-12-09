# Aggregate recomputation for the 41-question natural RGB study

Files

- question_outcomes.csv contains the 41 effective question-level outcomes. The majority flag marks inclusion in the primary denominator. The FC event flag is one for a false majority and zero otherwise. Time statuses are S (documented stale), N (no documented staleness), and ? (unresolved). Bootstrap rank preserves the within-stratum ordering used in the published calculation.
- phase_b_pairs.csv contains the 22 comparable pre-adjudication evidence-support pairs. Audit answer letters are labels from the independent audit.
- staleness_assignments.csv lists the slots that received documented old-state passages and whether each slot cited them. Passage IDs are unique within each question and do not identify the original documents.
- recompute.py calculates the group counts, percentages, stratified bootstrap percentile intervals, and nominal Cohen's kappa in the paper.

From this directory, use Python 3 with NumPy 2.3.5:

    python recompute.py

The bootstrap replays the computation from derived outcomes. The archive contains categorical decisions and anonymized order ranks rather than passage text, source response payloads, or participant records.
