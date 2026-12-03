# Submission handoff — Climate Data Scientist

Deadline: **6 December 2026**. Work only from the fork's
`audit-corrections-2026-12-03` branch. Do **not** merge or submit the
original group's repository by mistake.

## Files to submit

1. **Scientific paper:** [`paper/main.pdf`](../paper/main.pdf).
   Compiled in CI from [`paper/main.tex`](../paper/main.tex), **5 A4 pages**.
2. **Business presentation:** [`presentation/eu_cars_business.pptx`](../presentation/eu_cars_business.pptx).
   **8 slides**; editable PowerPoint, with numerical values derived from model CSVs.
3. **Code repository:** https://github.com/camille-tanguy/eu-cars-co2-pathways/tree/audit-corrections-2026-12-03
   (the professor accepts a public/shared Git repository as the deployment).
4. **For Overleaf:** [`submission/overleaf_source.zip`](overleaf_source.zip)
   contains `main.tex` and all figures under `figures/`. It was compiled
   independently in CI, without requiring the rest of the repository.

## Overleaf upload (requires a member's Overleaf access)

1. Log into Overleaf. Select **New Project → Upload Project**.
2. Select `submission/overleaf_source.zip` from the audit branch.
3. Set `main.tex` as the main document and choose pdfLaTeX if prompted.
4. Compile and verify **5 pages**. Check title, authors, figures, tables and references.
5. Keep the existing group project if the team has already been working there:
   use **Upload → From Computer** for the files rather than creating duplicate projects.
   Check any existing collaborative edits before overwriting content.

Do not claim the Overleaf upload is complete until it is visible in the
group's account. A successful local/CI compilation is not proof of uploading.

## Verification snapshot (3 December 2026)

- 39 automated tests passed; the prior 14 Matplotlib/Pyparsing warnings were
  resolved by a compatible dependency version, not hidden.
- Full pipeline executed with 3 scenarios × 5,000 draws; 23 result files generated.
- PowerPoint opened in LibreOffice during manual visual inspection; exported to
  eight PDF pages. Slides 6–7 were redesigned for presentation-size legibility.
- LaTeX rebuilt in CI; the compiled PDF has exactly 5 pages.
- Standalone Overleaf project ZIP compiled in CI.
- The IEA live API probe succeeded with **217 records**, but the EEA SQL
  endpoint returned **HTTP 403** from the CI runner. Live EEA refresh was therefore
  **not** verified. Tracked EEA data remain unchanged and reproduce the analysis.
  Do not overwrite or replace the data with partial refreshes before submission.
- The original `main` branch and upstream group repository were not modified.

## Remaining scientific limitations to disclose

- The Monte Carlo target-meeting percentages are conditional on scenario
  distributions, not empirically calibrated real-world probabilities.
- The PHEV blanket multipliers are illustrative rather than statutory emissions
  multipliers. The November 2026 80-km eligibility exemption is still a proposal;
  no eligible share can be estimated from the aggregated EEA data. Hypothetical
  2028–2029 freeze scenarios converge again in 2030.
- The short historical series and two held-out years do not validate the full
  2035 extrapolation. Economic exposure is a stylized indicator, not penalties
  that manufacturers will necessarily pay.

## Final human actions

- In Overleaf, upload and check the paper.
- Open the PowerPoint in the software used to present and confirm fonts/
  embedded plots render properly.
- Share the GitHub **audit-branch** link and submit the two files through the
  professor's required channel by the deadline.
- Verify author names and group agreement before final submission.
