# MindGuard · EEG localisation research 05

27 December 2026 · [Model card and measured results](MODEL_CARD.md) · [Initial plan](PLAN.md) · [Sources](sources.csv) · [Previous experiment](../events/README.md)

Offline public-data experiments on time, lead location, movement and eye condition. Clinical output is always abstention. No public app, alarm, dose calculation, anaesthesia model, brain-age component or model registry entry changed. A high or low review score cannot establish awareness, a diagnosis or a negative clinical result.

## Follow-up study 06

[Review burden and muscle activity](../burden/README.md) tests the cost of filtering recordings, temporal ranking, measured chin activity during scored wake and device transfer. No change to the study 05 weights or conclusions.

## Reproduce

Reference run on an isolated Linux x86-64 CPU using Python 3.14.4, Node 22.23.5 and two CPU threads. No Apple GPU was available. Training uses scikit-learn. PyTorch supplies the numeric export and parity check. No paid inference service. Use a fresh, access-controlled directory outside Git, backups and cloud sync. Allow several GB of space and multiple GB of public downloads. Run from this folder in the isolated research branch. The two earlier private archives contain public-data models only. Obtain the exact study 03 and 04 files or reproduce their releases first. SHA-256 pins are checked before use. Never substitute patient data.

~~~sh
set -eu
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
unset MG_APP_ROOT
WORK="$HOME/MindGuardResearch.nosync"
mkdir -p "$WORK"
python3.14 -m venv "$WORK/env05"
. "$WORK/env05/bin/activate"
python -m pip install -r ../general/requirements.txt
python -m unittest discover -v
RUN="$WORK/study05"
mkdir "$RUN"
cp "$WORK/MindGuard-EEG-Models-04.zip" "$RUN/previous.zip"
cp "$WORK/MindGuard-EEG-Models-03.zip" "$RUN/earlier.zip"
python acquire05.py development "$RUN"
python features05.py development "$RUN"
python fit05.py "$RUN"
python acquire05.py assessment "$RUN"
python features05.py assessment "$RUN"
python results05.py "$RUN"
python rate05.py "$RUN"
python external05.py "$RUN" nm001677
python external05.py "$RUN" nm000179
python stress05.py fit "$RUN"
python assess05.py "$RUN"
python transfer05.py "$RUN"
python diagnose05.py "$RUN"
python export05.py "$RUN"
python review05.py "$RUN"
python package05.py "$RUN"
python cases05.py "$RUN" --number 1 --task any
~~~

The aggregate HTML is readable offline with no scripts. The optional local private_review directory contains a separate interactive waveform file. It embeds actual public EEG and stays outside the package. Select an ordinal from 1 through 20 for a contributing recording, and any, sharp or delta for the comparison. The viewer offers window-level errors, original time-domain samples centred and scaled per epoch, CSV tags, relative time-frequency spectra, the older generic score, a margin warning and the largest score changes after centring each descriptor family. These correlated effects are descriptive. There is no live stream. No third-party services are loaded.

Keep all raw, partial, derived, per-person, annotation and case files private. Review the applicable source terms. Do not share the work directory. The package builder allow-lists study outputs only. Its checksums detect accidental changes. There is no digital signature. Running a fresh study may change hash values if any imported source, dependency, numeric precision or archive encoding changes. Retain the original release if comparing later runs.

## Methods and recorded decisions

- Preserve the 04 NMT subject allocation before creating windows. NMT annotations, roster and central directory are pinned. Source members are verified by archive size and CRC, then digested. Check for duplicate identifiers, file digests and stored signal digests across the NMT subsets. Undeclared participant aliases across studies cannot be ruled out. No training pool merges different studies. Exclusions are retained. The 24 abnormal assessment subjects have known 04 outcomes.
- The assessment waveform downloader requires a lock. The readers verify the roster, source, gate and hashes before scoring. The package builder rechecks locks. Rerun an interrupted download with the identical command. Use a fresh root for a new fit. The older fit does not depend on the new assessment.
- NEMAR BIDS manifests are pinned to v1.0.0. Validate whole-file digests including Git object hashes where present. For the very large BrainVision binaries verify status, offsets, total file size and exact returned length, then retain study SHA-256 per requested 40 s range. No full-file digest claim. The separate 03 transfer reader verifies each assessment segment against its first download. Study 05 keeps only relative shapes from those files. A separate transfer pass requires the source header's explicit 0.1 µV resolution and sidecar unit for all four study 03 inputs, with no inferred scaling.
- All fits use the existing harmonisation gate on recorded metadata. Unknown front-end filters or references remain limitations. No re-referencing. No amplitude feature derived from the NMT or movement signals. Unsupported inputs stay unavailable. There is no suppression estimate or substitute zero. See [AGENTS.md](../../AGENTS.md).
- NMT uses native FP1, FP2, F3, F4, C3, C4, P3, P4, O1, O2, F7, F8, T3, T4, T5, T6, FZ, PZ and CZ. Apply study 04 clipping, crest, flat-line and duplicate checks. At least 30 accepted 2 s epochs are required. The 11 prior shape features are augmented by four local slope-change measures, smoothed relative variation and absolute synchrony. Six summaries of 17 features plus six summaries of robust within-file deviations yield 204 fields. Robust centring uses the entire clean file with no labels. Feature order is in the lock and graph sidecars. Use no patient fields, doses, timestamps, processed indices or metadata as predictors.
- For electrode tags admit only the literal 19 scalp names ignoring case. Reject missing, repeated, aliased or reference-qualified tokens. Require one consistent intersecting tag set and a certain target overlap. Rank leads by a within-window logistic contrast using 68 relative features. All-lead versus sparse extent is a separate conditional logistic contrast. Sparse-versus-all windows may come from different patients. The two sparse spike test windows were insufficient to establish direction or extent.
- For timing, weight participants and their two classes equally during fitting. Exclude single-class training subjects. Fit regularised logistic and small boosted trees with a fixed seed and no random window validation. Selection compares participant-average AP. Prefer logistic within 0.01. Calibrate one monotone slope and intercept by ordinary window-level likelihood on separate people. Fit the review cut from the unmarked calibration distribution. In the extent contrast balance only observed classes inside each person. Calibration samples are small. The delta selection contrast had only three mixed people. The electrode ranker produces ranks only.
- EEG task checks used explicit event samples and per-epoch polyphase resampling. DSI 300 Hz uses FP1/FP2 for the movement task and all 19 channels for a separate stress test. Muse 2 at 256 Hz uses AF7/AF8 only for the movement task. The models see 2 s cues or matched pre/post rest epochs at each of 20 trial positions. Reject a whole matched set if a component fails. Clenching is the model target. EB is a control paradigm. No EMG amplitude or neuromuscular blockade inference. LEMON uses FCz-referenced data at 2,500 or 1,000 Hz, with T7, T8, P7, P8 corresponding to T3, T4, T5, T6 only for the external stress experiment. Cue codes S200 and S210 denote open and closed. The new separate eye model averages current relative features in posterior and central leads. A subset of 12 fit and four calibration participants per age band comes from the 16 reference people. No age prediction.
- Amendments before testing included support for two 1,000 Hz BrainVision records after verifying their native headers and marker spacing. The unmodified study 03 eye graph transfer was added before inspecting eye outcomes. The original stress05 assessment path stopped on insufficient clean epochs before emitting scores. Use assess05.py for evaluation. It accounts for those whole-file rejections with the original gate and frozen weights. The 100 Hz NMT sensitivity pass, matched-device band-removal comparison, margin-warning diagnostic and leave-one-person-out lead audit are explicitly exploratory follow-ups. Their outcomes did not inform any fitted model, threshold or split.
- The measured graphs cover **only** the three timing contrasts. Each accepts finite float64 [N,204] offline descriptors from verified quality-passing 200 Hz NMT recordings and outputs [N,2] unmarked and target study scores. Training scaling, clipping to ±8, the learner and calibration are in the graph. Acquisition checks, contextual features, unsupported-input refusal, warnings, thresholding and annotation eligibility live outside it. Direct execution bypasses those checks. The numeric projection must never be wired into patient care. No timing model can be evaluated on a four-lead Muse montage.
- The named CPU test environment matched native, PyTorch and ONNX over 42,635 quality-passing epochs per graph. Maximum pairwise absolute error was below 2 × 10⁻¹⁵. No threshold crossing changed at 0.5 or the preset review cut. See the sidecars for exact values. A match between implementations supplies no clinical validation.

## Quality checks

Run the Python suites separately from this folder and the sibling events, general and nmb folders. Also run node viewer.test.mjs and node portable.test.mjs from nmb. The 05 tests cover changed clocks, label conflicts, missing channels, scale invariance, saturation, participant grouping, calibration eligibility, explanation and clinical abstention. They use fixtures only. The recorded assessment uses public EEG only.
