# Final audit and implementation changelog — 3 December 2026

**Strict repository scope:** All edits in this audit were made only on the fork
`camille-tanguy/eu-cars-co2-pathways`, branch `audit-corrections-2026-12-03`.
Neither the fork's `main` nor the upstream group repository was changed.
No pull request was created.

## Changes implemented

- `src/data_processing.py`: give fuel mode `H` precedence over a mixed
  petrol/electric label (two 2025 Slovak registrations in the snapshot).
- `src/model.py` / `src/scenarios.py`: validate model names, input
  finiteness, minimum regression sample size, unique years, horizon and
  probability parameters; reject impossible triangle distributions and
  invalid S-curve end shares.
- `config.yaml` / `src/scenarios.py`: preserve original baseline and the
  illustrative blanket PHEV-emissions sensitivity. Add 50% / 100% illustrative
  eligibility variants for the **draft** late-November 2026 PHEV exemption,
  explicitly ending the illustrative effect in 2029.
- `main.py`: include 2028 and 2029 in sensitivity exports because the
  proposed freeze does not directly affect 2030.
- `tests/test_audit_regressions.py`: add EEA classification, input validation,
  scenario deterministic reproducibility and proposed exemption expiry tests.
- `requirements.txt`: pin a Matplotlib-compatible Pyparsing version
  (no warning filters) and the PowerPoint generator dependency.
- `paper/main.tex`: replace calibrated-probability language with conditional
  simulation frequencies; explicitly separate legal utility factors from
  approximate inferred blanket emissions multipliers; explain the draft status.
  Set font/geometry to respect the professor's five-page limit under CI LaTeX.
- `presentation/build_slides.py`: create exactly eight business slides,
  embedding model figures and reading numerical conclusions from
  `results/tables/*.csv`, failing loudly when a required result is missing.
- `.github/workflows/ci.yml`: install dependencies, run full tests, regenerate
  analysis, build and parse the eight-slide deck, compile the paper from
  LaTeX, enforce <=5 pages, and publish verified deliverables to this
  **working branch only**. Never force-push. Serialize branch jobs; a build
  marked `[skip ci]` avoids recursive builds. Artifacts remain downloadable
  from each successful GitHub Actions run.
- `README.md`: clarify conditional findings and how to generate the deck.
- `results/`, `paper/main.pdf`, `presentation/eu_cars_business.pptx`:
  regenerated/published by successful GitHub Actions jobs.

## Statistical and interpretative boundaries

The identity C=s*f*c_PHEV+(1-s)*c_comb and its Shapley decomposition
are accounting relationships, **not causal policy identification**.
The STEPS 2030 result of about 48 g/km and approximately 61% of model
draws below target are conditional on assumed input distributions.
The approximate blanket PHEV case gives about 55.7 g/km and 9% of
draws below target; the multipliers are not directly specified by law.
The proposed 80 km exemption is a draft and no eligible registration
fraction is observable in the provided aggregated EEA data.
The 2028–2029 freeze scenarios are explicitly hypothetical; the
exemption ceases to have a direct 2030 effect in this implementation.
The regression history has five annual points and the held-out back-test
only two. The 2035 trajectory extrapolates 2030 input assumptions;
the IEA 2035 PHEV fractions refer to broader Europe.
Market-wide euro figures are simplified indicators, not forecasts of
manufacturer fines.

## Verification method

The authoritative CI workflow runs a fresh installation with Python 3.13,
the full tests, `python main.py`, model figure checks, PowerPoint parsing,
LaTeX compilation and PDF page/text parsing. Review its final green
run and published commit before using the binary deliverables.
The 14 earlier `PyparsingDeprecationWarning` messages came from
Matplotlib 3.10.3 interfacing with Pyparsing 3.3; pinning
Pyparsing 3.2.5 resolved them without suppressing warnings. GitHub-hosted
Node deprecation notices were distinct from these Python warnings.

## Requirement mapping (professor's slides 11 and 13)

| Requirement | Location | Finding |
|---|---|---|
| Climate Data Scientist role and emissions scenarios | `paper/main.tex`, `config.yaml` | Met |
| End-to-end ingestion, cleaning, modelling, results | `main.py`, `src/`, `data/` | Met; live refresh depends on third-party services |
| Modular separate Python scripts | `src/*.py` | Met |
| Version control and public/shared GitHub | This repository | Met |
| Single executable entry point | `main.py` | Met |
| README: dependencies, input data, execution | `README.md`, `data/README.md` | Met |
| Tracked, reusable model inputs and results | `data/`, `results/`, `config.yaml` | Met |
| Methods section, architecture diagram and sources | `paper/main.tex` | Met |
| Scientific paper in Overleaf, maximum 5 pages | `paper/main.tex`, `paper/main.pdf` | Five-page PDF verified by CI; actual Overleaf workspace cannot be verified |
| Business presentation 7–10 slides | `presentation/build_slides.py`, `presentation/eu_cars_business.pptx` | Eight-slide PPTX created and parsed |
| Role-specific value proposition in slides | Slides 1, 4 and 8 | Met in presentation content |
| Fully reproduce results | CI workflow | Verified for tracked inputs when full workflow passes |
| Submit by 6 December 2026 | Outside repository | Not verifiable; the user must submit |

The prior `Projects Resources(1).pdf` is a menu of proposed topics,
not a mandatory requirement to analyse agriculture, buildings or
asset-level Climate VaR. No such added work is needed for this approved
Climate Data Scientist topic.

## Remaining non-automatable verification

- Visual/manual editorial review of the rendered presentation and PDF
  (no automatic text/shape test guarantees good visual design).
- Confirmation that `paper/main.tex` is present in the required
  Overleaf workspace, if the professor requires actual Overleaf hosting.
- Actual submission before the deadline.
- Follow-up on enacted legal text and future EEA data revisions.
