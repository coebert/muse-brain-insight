# General scalp EEG · development protocol 03

27 December 2026 · Offline research · No clinical use

## Scope and separation

Expand the learning objectives to background rhythms and reactivity, sleep organisation, seizure and interictal morphology, asymmetry and slowing, rhythmic and periodic patterns, continuity, suppression, artefact and quality. Treat paediatric, neonatal, adult, ICU, sleep, wearable, anaesthetic and intracranial signals as distinct validation domains. Never collapse these into a universal consciousness score. Only the three named scalp tasks below enter this fit. Other tasks require their own reference standards. Preserve the original awake-paralysis challenge, anaesthesia and brain-age work. No cross-use of labels, weights or subjects for scoring. No inference to awareness, absence of disease, dose or treatment.

## Cohorts fixed before windowing

Use PhysioNet 1.0.0 source SHA-256 manifests, no unverified mirrors. Keep the exercise internal. No prior MindGuard waveform tests qualify as independent testing.

- EEGMMIDB baselines 1 and 2. All 109 keys. Fit/choice/calibration/test assignments 65/12/12/20 by fixed hash. Eyes open versus eyes closed is a recording instruction with fixed order. Use only O1, O2, P3 and P4 at 160 Hz. Six non-overlapping eight-second crops starting six seconds in, subject to coverage and signal checks. Primary comparison by run with within-person order. No compliance or awareness claim.
- Sleep-EDF Expanded. Earliest available night from each of 78 SC participants, 48/8/8/14 by fixed hash. Two channels Fpz–Cz and Pz–Oz at 100 Hz. Non-overlapping 30-second epochs across the full recording, including daytime wake where scored. Expert Rechtschaffen–Kales W, 1, 2, combined 3+4 and REM. Exclude movement, unknown, ambiguous and truncated windows. No test-label-based sleep crop. Separate transfer on the first night of 12 ST participants after freezing, with placebo and temazepam reported separately. Leave both nights of the remaining ten untouched.
- CHB-MIT. Cases 01–12 fit, 13–15 choice, 16–18 calibration, 19/20/22/23/24 test. Exclude 21, the second visit from 01. Earlier project experiments used subsets of 01–12 and 14–16. Two earliest listed seizure files plus the first explicitly documented background file per case. Exclude the undocumented negative from 24. Whole files, no stitching. Cross-check source event files and clinical summaries. Ten uniquely named bipolar leads at 256 Hz. Four-second non-overlapping windows. Positive if at least half the window is annotated. Use complete windows only, exclude mixed boundaries during fitting. Preserve invalid windows as gaps for the event analysis. No patient diagnosis.

## Evaluation contract

Compute the same per-lead two-second spectral and temporal descriptors from calibrated samples. Preserve montage, check the repository harmonisation gate and reject unsupported data. No identifiers, EMG, event markers, age, medication, file timing or other metadata as predictors. Compare task-specific regularised logistic regression with a compact PyTorch shared channel encoder and separate task heads. Fit scales on the fitting participants only. Choose by selection AUROC for eye condition, macro F1 for sleep and average precision for seizure windows. Prefer the simpler model within 0.01. No test-dependent tuning. Calibrate on the designated group only. Freeze the model and code before held-out scoring. Scores are experimental.

Report confusion matrices, average precision and AUROC where defined, calibration, participant-level resampling, exclusions and coverage. Summarise performance at maximum probability and for descriptive abstention below 0.65 or with marked feature shift. Report seizure events detected by a new episode starting inside a labelled event after two consecutive positive windows at 0.5. Also evaluate a threshold chosen on calibration files alone for at most 0.5 false starts per background hour and 5% background time, retaining failed or silent results. Do not bridge rejected samples, abstentions or file boundaries. No claims about unselected ward monitoring.

This is a development protocol recorded before fitting, without prospective registration. The app remains unchanged.
