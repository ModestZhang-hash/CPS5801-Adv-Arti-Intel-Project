# CP1 ACL short-paper review package

The anonymous review PDF uses the official ACL review style. The source is paper.tex, appendix.tex, ledger.tex, references.bib, acl.sty, and acl_natbib.bst. The two style files are from https://github.com/acl-org/acl-style-files at commit d5adc823ff0f80f98c80405ca0ab66c68e684409.

To compile from this folder with TeX Live:

    pdflatex -interaction=nonstopmode -halt-on-error paper.tex
    bibtex paper
    pdflatex -interaction=nonstopmode -halt-on-error paper.tex
    pdflatex -interaction=nonstopmode -halt-on-error paper.tex

The anonymous paper PDF and optional analysis ZIP are the reviewer-facing uploads. OpenReview_Submission_Draft.md is an author-side preparation document.

The source is based on the completed 41-question natural RGB study documented in the r004 academic report. Aggregate recomputation uses the original outcome ledger and author-confirmed adjudication, along with the original independent judgment pairs. The package is intended for the ACL Rolling Review short-paper route.
