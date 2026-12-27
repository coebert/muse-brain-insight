# Model card · MindGuard research 04

27 December 2026 · [Reproduction and model contracts](README.md) · [Source register](sources.csv)

**No clinical use. No candidate advanced.** The primary seizure comparison gained one detection at the cost of eleven more false starts. The new routine EEG experiments expose important weaknesses in interval scoring. Neither study tests consciousness, muscle blockade, brain age or dose. None can establish that a seizure is absent, that an EEG is normal or that an individual is safe. No new patient-care inference path exists.

## Seizures in longer recordings

The [study plan](PROTOCOL.md) fixed selection and confirmation rules before fitting. The addressable endpoint was a new confirmed episode inside an annotated seizure. A prediction is timestamped at the end of the second consecutive positive four-second window. A start exactly at offset is late. Earlier triggers that continue across onset earn no new hit. Discarded windows and file boundaries break confirmation. Time lost to signal rejection remains in the event denominator. These are study-specific scoring rules. Comparisons against papers using grace intervals or other definitions would be misleading.

Public CHB-MIT 1.0.0 contains 686 EDF entries in the pinned inventory. Exclusions were 33 repeat-admission files, 300 additional development negatives, ten unverified background files, one index conflict and one disagreement over seizure times. In case 07 the positive index listed 18, whereas the timed annotation and clinical summary agreed on 19. Only 19 was included. In case 24 the conflicting timing was never resolved from the signals. The 341 remaining files represent 23 case keys after removing repeat admission 21. Three fitting files with 13 seizures lacked a unique required montage and one calibration background file had a byte-count mismatch. **337 files entered the study.**

| Group | People | Accepted files | Annotated seizures | Usable labelled windows |
| --- | ---: | ---: | ---: | ---: |
| Fitting | 12 | 111 | 85 | 174,659 |
| Selection | 3 | 41 | 40 | 35,807 |
| Calibration | 3 | 75 | 19 | 65,116 |
| Internal test | 5 | 110 | 36 | 110,629 |

In fitting, partial boundary windows were excluded as targets. Selection average precision was 0.0748 for the booster, 0.0499 for the temporal PyTorch model, 0.0491 after self-supervised pretraining and 0.0562 for a simple blend. The booster won under the original rule. Pretraining to predict the next feature summary offered no clear advantage here. No comparison establishes the relative value of self-supervision in general.

### Paired testing

All rows below use the same five people and 126.09 hours with 125.64 hours of background. The original subset had already been seen during study 03. The additional 96 files belong to the same people. These are now used internal comparisons. No confirmatory external claim is justified.

| Frozen option | Cut | Detected / 36 | False starts | False starts per background hour | Median delay among hits |
| --- | ---: | ---: | ---: | ---: | ---: |
| 03 history, original | 0.46 | 12 | 9 | 0.072 | 23 s |
| 03 history, cut reselected on expanded calibration | 0.78 | 6 | 1 | 0.008 | 23.5 s |
| 04 selected booster | 0.08 | 13 | 20 | 0.159 | 20 s |
| 04 stricter booster | 0.24 | 9 | 2 | 0.016 | 25 s |
| 04 booster at 0.5 | 0.50 | 5 | 0 | 0 | 22 s |

The previous model reproduced 7/14 detections and two false starts on its original 14 files. The selected booster had 6/14 and nine false starts. On additional files the corresponding counts were 5/22 with seven false starts versus 7/22 with eleven. Two people gained detections and two lost detections. Participant bootstrap intervals are conditional on fixed models and these few cases. The sensitivity difference of +2.8 percentage points had a paired 95% interval of −12.0 to +21.7 points. The difference in false starts per hour was +0.088 (−0.042 to +0.289). The selected model's sensitivity was 36.1% (16.1–73.9%). Neither sparse hours with zero errors nor the enriched source support an alarm burden estimate for routine monitoring.

The 04 and 03 window AUROCs were 0.932 and 0.908, average precision 0.410 and 0.271, Brier scores 0.00197 and 0.00237. Only 277 of 110,629 windows were labelled positive. At a 0.5 cut, 04 window sensitivity was 27/277 and specificity 110,351/110,352. These metrics differ from the event-level operating point. High specificity on predominantly background data can hide a failed detector. In particular, 03 linear found no events at 0.5.

### Failure review

- Of 113,477 test windows, quality checks excluded 2,848. Removing rejected background time from the denominator gave 0.163 false starts per usable hour for 04 and 0.073 for 03. The optional additional uncertainty and feature-shift screen withheld 9.49% overall including poor signal, with just 9/36 events detected and 17 false starts.
- The selected rule missed 23 events. Seventeen had no qualifying score at an eligible decision time. Six had an isolated crossing without a confirmed start. One event was wholly covered by unusable windows, 19 missed events partly overlapped rejected windows and three had complete coverage. This does not show that changing the quality gate would restore detections. A decision timestamp can coincide with onset even if the preceding samples are outside the annotated span.
- Exploratory replacement of amplitude and waveform-shape features with their fitting means reduced hits from 13 to 1 with 19 false starts. Replacing higher-band fractions produced 14 hits and 21 false starts. Replacing alpha and delta summaries produced 13 hits and 10 false starts. These counterfactuals break correlations between predictors. No rule was changed as a result. They do not reproduce the effects of paralysis, removal of EMG or a real intervention.

## General scalp EEG · NMT-Events

The new [routine study](ROUTINE.md) sampled 113 abnormal and 113 normal records from the public NMT-Events release. Only the 200 Hz, 19-lead protocol was eligible. No model was trained with the separate original NMT release. Its 2,417 catalogue rows matched file names but 30 training labels disagreed with directory placement. Related releases cannot be used to claim external independence.

NMT-Events supplied anonymised name fields and coded recordings. The reader never outputs EDF identity fields. It rejects records without the expected placeholder. Unknown amplitude scale precluded physical voltage interpretation. Development preflight preceded the documented change to relative features. The source describes distinct participants, with one coded record per person. The nine format or quality exclusions were all in the normal comparison group. Six failed unit or sample-rate checks, including a 100 Hz file. Three had insufficient clean signal. A single acquisition site, complete-record duration, recording conditions and this asymmetric attrition warrant particular caution.

| Group | Normal | Abnormal | EEG windows after quality checks |
| --- | ---: | ---: | ---: |
| Fitting | 60 | 65 | 81,455 |
| Selection | 12 | 12 | 14,901 |
| Calibration | 10 | 12 | 11,916 |
| Internal test | 22 | 24 | 29,253 |

The logistic classifier matched 34/46 reference reports. The other two planned test files were rejected before classification. Accuracy was 73.9% (60.9–87.0%), sensitivity 18/24 (75.0%), specificity 16/22 (72.7%), AUROC 0.756 (0.600–0.892) and average precision 0.786. The Brier score was 0.205 and ten-bin calibration error 0.196. With a secondary screen for low confidence or distribution shift, 15/46 more records were withheld, leaving 24 correct of 31 retained. Neither scores nor predictive values transfer directly to an unselected population. File duration alone gave AUROC 0.488 and the fraction of clean windows 0.464. This does not rule out other shortcuts.

### Can the model locate an abnormal interval?

No CSV start clock matched the corresponding EDF header clock across the 113 abnormal records. We used elapsed time from the CSV origin per the public analysis notebook, with no inferred shift from the signal. Relative timing has not been independently confirmed. These results are exploratory hypotheses about recorded markings. Absence of a mark cannot establish absence of disease.

| Analysis | Test sample | Selected model result at 0.5 |
| --- | --- | --- |
| Strict time, mark versus unmarked | 5,517 windows from 7 people | 0/46 marked windows detected, AUROC 0.818 and average precision 0.042 |
| Strict time, spike/sharp versus delta | Insufficient participant representation in development | Withheld |
| Supplementary bounded time, mark versus unmarked | 13,710 windows from 20 people | 72/1,473 marked windows detected (4.9%), 65 false positives, AUROC 0.859, average precision 0.350 |
| Supplementary bounded time, spike/sharp versus delta given an eligible annotation | 1,473 windows from 16 people | 825/912 spike/sharp and 285/561 delta windows classified correctly, AUROC 0.767 (0.548–0.936) |

Classification **given** an annotated interval is different from finding that interval. The strict analysis excluded entire files containing ambiguous fractional seconds. The supplementary analysis bounded both time interpretations, retained only unambiguous overlaps and excluded possible conflicting types. Subjects and class mixtures differ between analyses.

**Negative control.** Rotating the marks halfway within each eligible sequence still gave pooled AUROC 0.759 in the bounded analysis. In a subsequent diagnostic, 500 random within-record circular shifts gave median pooled AUROC 0.771 and median within-record AUROC 0.500. Without shifts the corresponding values were 0.859 and 0.762 across 16 mixed records for the latter. For spike/sharp versus delta, the pooled AUROC of 0.767 sat within the middle 95% of shifted pooled scores (0.714–0.781). Only five records contained both classes. Their mean within-record AUROC was 0.699, compared with a shifted median of 0.499. These checks suggest pooled metrics exploit between-record differences. Shifts of eligible rows can preserve autocorrelation and are descriptive controls only. The dashboard includes the original half-rotation and the additional script reproduces this later diagnostic.

## Remaining priorities

1. Audit acquisition differences and the timing of each label on a new independent source. Make within-person event discrimination and false detections on uninterrupted background primary outcomes.
2. Address quality dropouts and short events without silently relaxing signal requirements. A new comparison needs a genuinely unseen test cohort. The 849 unsampled normal NMT-Events files cannot establish seizure sensitivity.
3. Continue to reserve the awake-paralysis endpoint for simultaneous command following, a verifiable response channel, measured effective blockade and precisely linked native signals. No qualifying new public release was identified. Earlier isolated-forearm results and monitor replays provide no new denominator. The awake-paralysis error rate remains unknown.

## Traceability

Both fits repeated from verified features with byte-identical parameter locks and aggregate outcomes on the reference CPU. The PyTorch projection of the selected tree and ONNX Runtime agreed at the primary cut on all 110,629 valid test inputs. Maximum absolute discrepancy was below 7 × 10⁻¹⁶, including comparison with numeric tree traversal. Agreement verifies arithmetic only. The competing networks and routine models remain numeric research checkpoints.

- CHB-MIT lock SHA-256 `c6d9264ec0141927f0fbb37121d49f619a748747d842798192572409a73b485e`
- NMT-Events lock SHA-256 `5b6313e1687b917f3b8a5028c2fa14a18db90e32e30578478bfda0ef7f45d159`
- MindGuard-EEG-Models-04.zip SHA-256 `92fda75c2cbc1afe277e370249995a2e5632e437bfe641bc5dc185977a70b96d`

Derived from J. Guttag, [CHB-MIT Scalp EEG Database 1.0.0](https://doi.org/10.13026/C2K01R), PhysioNet under [ODC-By 1.0](https://opendatacommons.org/licenses/by/1-0/), and M. A. Alqarni, H. Masood, H. A. Khan, A. M. Kamboh, S. Shafait and F. Shafait, [NMT-Events](https://doi.org/10.5281/zenodo.21630052) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We extracted features, applied eligibility rules and produced these models and reports. No endorsement implied.
