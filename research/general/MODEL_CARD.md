# General EEG research 03 · Model card

27 December 2026 · [Reproduction](README.md) · [Sources and reuse](sources.csv) · [Plan](PROTOCOL.md) · [Amendment](ADDITION.md)

**Retrospective research only.** The primary seizure classifier missed 14 of 14 annotated events. Even the exploratory follow-up missed half. No model here can exclude a seizure, confirm normality, detect awareness or guide care. No eligible new recording paired awake command following with independently confirmed neuromuscular blockade. The awake-paralysis error rate is unknown. No output from this work enters the published app or changes its safeguards.

## What was measured

We processed 376 public EEG recordings from three PhysioNet releases, with 222 study-specific participant keys, including 51 in the test and transfer groups. These counts do not establish unique identities across studies. We assigned participant keys before windowing, removed CHB-MIT's known repeat admission and kept one sleep night per participant. Distinct identifiers and waveform comparisons cannot rule out undisclosed overlap. Earlier project work included CHB-MIT subsets. All results here are internal research comparisons. These test sets are now used.

| Data | Fit | Model selection | Calibration | Test or transfer | Reference |
| --- | ---: | ---: | ---: | ---: | --- |
| EEGMMIDB | 65 | 12 | 12 | 20 | Assigned eyes open or closed at rest |
| Sleep-EDF SC | 48 | 8 | 8 | 14 | Technician sleep stages |
| Sleep-EDF ST | 0 | 0 | 0 | 12 | Technician sleep stages on another system |
| CHB-MIT | 12 | 3 | 3 | 5 | Annotated seizure intervals |

Inputs are 15 descriptors per specified lead calculated from calibrated EEG. Neither patient metadata, EMG channels nor processed depth indices are targets or predictors. EEG itself can still contain muscle activity, eye movements and equipment artefacts. Fitting used regularised logistic regression and one shared PyTorch encoder with distinct outputs. Model choice used a separate selection set. Probability calibration used separate participants. Low sensitivity on development data motivated a second experiment with boosted trees and trailing context, frozen before held-out scoring. Model family and temporal features changed together, so the effect of context alone is unresolved.

The figures below cover usable observations before the optional uncertainty screen. Intervals are 95% whole-participant bootstrap intervals conditional on these fitted models and selected files. Resampling five people offers limited information. Zero width for a silent detector does not establish safety. Window accuracy overweights long records.

### Seizure events

CHB-MIT testing covered 14 selected full files in five people, 16.67 hours including 16.48 hours of background. Of 15,000 four-second windows, 499 failed quality checks and 116 of the remaining 14,501 had at least half their duration annotated. Two consecutive positive windows were required. Credit depends on a new confirmed start inside an annotated event, timed at the window end. Rejected windows break detection runs. The full annotated events and elapsed background remain in the denominators.

| Model | Cut | Hits / 14 | False starts | Median delay for hits only |
| --- | ---: | ---: | ---: | ---: |
| Selected logistic | 0.50 | 0 | 0 | Undefined |
| Shared network | 0.50 | 0 | 0 | Undefined |
| Shared network, calibration cut | 0.12 | 2 | 3 | 21 s |
| Exploratory history | 0.50 | 6 | 2 | 21.5 s |
| Exploratory history, calibration cut | 0.46 | 7 | 2 | 21 s |

The selected model achieved 99.2% window accuracy by missing all positives, with AUROC 0.850 and average precision 0.153. No calibration threshold yielded a detection within both burden limits. For the history model at 0.46, event sensitivity was 50% (22.2–81.9%) and the false start rate was 0.121 per background hour (0–0.404). Files were enriched for seizures. Neither number estimates performance in unselected monitoring. At 0.50 the history model had window sensitivity 21.6%, specificity 99.90%, AUROC 0.946 (0.861–0.987), average precision 0.459, Brier score 0.00569 and 10-bin calibration error 0.00615. Background prevalence dominates the last two scores.

### Sleep stages

Sleep-EDF SC had 37,007 usable epochs out of 37,990. Eleven had no eligible stage and 972 labelled epochs failed quality checks. Long wake periods inflate accuracy. Macro F1 weights all five stages equally. Stage 1 is Rechtschaffen–Kales stage 1. Stages 3 and 4 were combined.

| Cohort and model | Accuracy | Macro F1 (95% interval) | Stage 1 recall | REM recall |
| --- | ---: | ---: | ---: | ---: |
| Home, selected network | 86.1% | 0.612 (0.551–0.653) | 3.2% | 45.3% |
| Home, exploratory history | 89.1% | 0.725 (0.659–0.775) | 32.3% | 59.8% |
| Telemetry, supplementary network | 68.2% | 0.524 (0.463–0.576) | 3.9% | 25.2% |
| Telemetry, supplementary history | 74.0% | 0.651 (0.584–0.709) | 21.5% | 48.0% |

The original complete-hypnogram rule rejected 11 telemetry files with incomplete coverage. The network scored 70.2% and macro F1 0.444 on 1,075 epochs from the single remaining person. **After that result** a supplementary analysis retained only complete aligned epochs from the 12 planned people, without refitting. It excluded 740 unlabelled and 280 poor labelled epochs, including 43 with telemetry error markers, leaving 11,427 of 12,447. No unscored tails were assigned to wake. This data-dependent repair limits interpretation.

Ten other telemetry participants were excluded from all modelling and evaluation. Before allocation a format check read the first 20 KiB of one of their files, including incidental bytes after its header. No epochs were decoded or labels inspected for this check. Only nine can be described as completely unopened at waveform level.

The home history model recovered 778 of 2,408 stage 1 epochs compared with 77 for the network. Its home macro F1 was 0.717 in four people below 65 and 0.722 in ten aged 65 or older. Splitting epochs by the fitting cohort's median chin EMG gave 0.661 at higher EMG and 0.737 at lower EMG. Telemetry macro F1 was 0.679 with placebo (five) and 0.634 with temazepam (seven). These descriptive contrasts mix stage distribution, recording conditions and case mix. They cannot isolate a drug effect or demonstrate resistance to paralysis.

### Resting activity

Across 20 held-out EEGMMIDB participants the selected logistic classifier correctly labelled 18/20 eyes-open and 16/20 eyes-closed runs. Accuracy was 85% (75–95%), AUROC 0.8925 (0.820–0.978), average precision 0.908, Brier 0.125 and 10-bin calibration error 0.148. Mean posterior alpha alone gave AUROC 0.833. The closed run scored higher in every pair. The instructions always followed the same order and compliance was unverified. Time, drowsiness and artefacts could all contribute.

## Use boundaries and traceability

The descriptive screen withheld 20.0% of resting runs, 19.7% of home sleep epochs and 3.8% of seizure windows after quality filtering. A score below 0.65 or an extreme feature value is a warning heuristic. It does not establish coverage of an unfamiliar population. Arbitrary clinical inputs remain outside model scope. The offline EDF tool gives descriptive measurements only. All tasks require new external testing before broader interpretation. Priorities include unselected long recordings with mimics, stage-transition annotations, independently labelled spikes and focal slowing, and the separate awake-paralysis protocol.

Reference CPU training repeated from the same verified features reproduced both model locks and aggregate scores. The three primary ONNX graphs matched PyTorch class choices on all tested inputs (40 runs, 37,007 sleep epochs and 14,501 seizure windows). Maximum absolute probability difference was below 0.000000564. Parity measures computation only. Secondary tree models remain research JSON. The [reproduction guide](README.md) describes the required preprocessing and release contents.

- Primary lock SHA-256 `e7015acaf18ef60c3b0de2e61d0c3bbd6d350662f83ce3a5b0f5ce257df6f9e3`
- Additional lock SHA-256 `f8a4be85d135d0720f33ce6789cf7a5e013ce8b937afd15e069afe22e0adb000`
- MindGuard-EEG-Models-03.zip SHA-256 `f344b225bca8b626a681cdfdac0773c576142d28cb96b7c0b159651488983845`

Contains aggregate information derived from Schalk, EEG Motor Movement/Imagery Dataset (10.13026/C28G6P), Kemp, Sleep-EDF Database Expanded, and Guttag, CHB-MIT Scalp EEG Database (10.13026/C2K01R). [PhysioNet sources](sources.csv) under [Open Data Commons Attribution 1.0](https://opendatacommons.org/licenses/by/1-0/). Analyses and any errors are our own.
