# MindGuard 11 · Instructions, forearm activity and EEG

27 December 2026 · [Model card](MODEL_CARD.md) · [Sources and rights](sources.csv) · [Study 10](../evoked/README.md)

**Clinical use is blocked.** The laboratory task asks which hand was cued. Only overt trials include a separate check for a corresponding muscle response. No participant in this assessment qualifies for the awake-paralysis endpoint. A negative result or missing movement cannot exclude awareness.

There are two frozen models and controls. The chosen overt spatial model achieved a mean within-person AUROC of 0.552 on EMG-supported movement trials and 0.579 on low-EMG imagery. The imagery network achieved 0.738 on low-EMG imagery and 0.654 in a separate transfer task. The EMG-only result remaining above chance motivated [matched comparisons](MATCH.md). The observed signal is insufficient for clinical interpretation.

Open MindGuard-EEG-Review-11.html in a browser for the offline group-level review. It has no input for recordings, calls no servers and includes no participant roster. The private MindGuard-EEG-Models-11.zip contains the study code, protocols, model card, locked weights, numerical projections and aggregate results. No production or Base44 inference path loads this work. The brain-age, sleep, auditory response and anaesthetic models are separate.

## Reproduce

Run inside the full research branch from research/covert. The earlier research helpers and the original MindGuard harmonisation implementation are required. Use a fresh private directory outside any repository or synced clinical folder. Expect roughly 13 GB of public transfer and several GB of free memory and workspace. The tested system used Linux x86-64 CPU, Python 3.14.4 and Node 22.23.5. No local Mac session was available. Reproduction uses CPU for consistent training.

~~~sh
set -eu
umask 077
unset MG_APP_ROOT
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
WORK="$HOME/MindGuardResearch.nosync"
mkdir -p "$WORK"
python3.14 -m venv "$WORK/env11"
. "$WORK/env11/bin/activate"
python -m pip install -r ../general/requirements.txt h5py==3.16.0
RUN="$WORK/study11"
mkdir -m 700 "$RUN"
python run11.py "$RUN" --check
python run11.py "$RUN"
~~~

The offline preflight checks both source montages with the existing TypeScript gate and runs the fixture tests. The full run verifies source hashes, splits by person before extracting trials, checks duplication, fits controls and EEG candidates, saves a digest lock, then ingests assessment recordings. Finally it evaluates, performs the clearly labelled exploratory match, checks PyTorch against ONNX, builds the viewer and packages the evidence. The original experiment parallelised the development downloads and the two post-lock sources. The driver stages them in order with identical membership. Development was repeated from the same verified private clips, giving identical state tensors, calibration coefficients and model selections.

Preserve the immutable run. Never mix private runs or remove a freeze to tune on a test participant. Review source changes instead of accepting a new digest. The run contains coded derivatives and should remain in an access-controlled scratch directory according to local retention policy. Neither EEG nor individual predictions belong in version control. Release files are allowlisted in package11.py. Verify SHA256SUMS inside the archive. Study metadata pin the parent code and all new Python and JavaScript sources. Load trusted states only with weights_only=True. The numerical graphs omit the clinical gate, eligibility checks and preprocessing.

The optional Linux browser regression uses a separate Node project with puppeteer-core 26.3.0 and @sparticuz/chromium 158.0.1 plus Chromium's shared libraries. Pass the folder containing the viewer to a copy of check11.mjs. It tests both error thresholds, all models, matching controls, channels, network isolation and three viewport widths.

## Inspect a single error privately

After a full run, the optional viewer below fetches the original public file for each chosen assessment trial. It verifies the entire file against the pinned manifest, checks a two-channel trial digest, and reproduces the filtered EEG, baseline, EMG ratios and model score. No EEG is transmitted. A network request to the data host reveals which public file was requested. Each output contains an individual trial and must stay private. It is excluded from both the aggregate viewer and the archive.

~~~sh
python trial11.py "$RUN" overt 1
python trial11.py "$RUN" imagery 1
~~~

Open the two files in the private-review subfolder of your run. The final argument is the one-based ordinal among side errors for the chosen task in fixed assessment order. Add --correct for correct calls. Existing files will never be overwritten. An optional --private-reviews argument to check11.mjs after the run folder tests the two first-error views with network access monitored. The unfiltered traces are independently centred and scaled for display. They cannot be compared in physical units.

## Study chronology

- [Plan](PLAN.md) and [technical rules](RULES.md) were documented before fitting, after a preliminary format and EMG check in one training participant. These plans were internal and unregistered.
- [Specificity check](SPECIFICITY.md) was specified during model development before seeing test results.
- [Matched EMG sensitivity analysis](MATCH.md) and the same-cue imagery-network analysis were added after the initial results. No retraining or operating point changes followed.
- The next decisive study needs time-stamped, independently demonstrated responses during confirmed systemic blockade. A separate laboratory priority is to reverse the instruction-to-action mapping for identical sensory cues, with an independent response channel. That would help distinguish visual discrimination from following a command. Neither a new threshold nor more epochs on the existing split can answer those questions.
