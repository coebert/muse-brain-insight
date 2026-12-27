# MindGuard 09 · EEG and confirmed task responses

27 December 2026 · [Results and limitations](MODEL_CARD.md) · [Source register](sources.csv) · [Earlier study](../specificity/README.md)

**Withhold clinical output.** The dedicated EEG model missed 208 of 772 recorded responses on the primary assessment. The number of qualifying awake-paralysis recordings in this study is zero. Omission of a keypress does not establish unresponsiveness to clinical stimulation, loss of consciousness or absence of awareness.

The offline MindGuard-EEG-Review-09.html lets you change the interval, decision threshold and displayed electrode. Open the sections to inspect calibration, task difficulty, input perturbations, age groups and training losses. All figures and traces are group summaries. It makes no network requests and has no clinical data input. The separate MindGuard-EEG-Models-09.zip contains versioned research weights, graph specifications, aggregate results, checksums, environment and protocols. It carries no permission to deploy a model.

[Study 10](../evoked/README.md) checks what time-locked EEG after an auditory target adds to this work. It also measures the effect of stimulus history on a separate attention task.

## What changed

We trained a dedicated behavioural model from continuous EEG in a visual memory task. We evaluated transfer to a different laboratory and trained separate models for auditory responses during drowsiness. We checked the association with high-frequency activity independently. No outputs feed the Base44 app. There is no change to the earlier response, sleep, brain-age or anaesthetic models. DOSE-I files and fitted parameters were not used.

The [primary plan](PLAN.md), [duplicate investigation](DUPLICATES.md) and [drowsiness protocol](GRANADA.md) were recorded before their respective fits. The [later timing exploration](DELAY.md) and influence and age summaries were added after the initial assessment. These are internal notes, without prospective registration. The duplicate amendment supersedes the planned split sizes. Do not count these cohorts as unused in later studies.

## Reproduce the experiment

Use the complete research branch. Work from research/response on a non-synced private volume, separate from any clinical information. Tested with Python 3.14.4 and Node 22.23.5 on a Linux CPU. This study uses deterministic CPU operations. Apple Silicon acceleration was unavailable and remains unverified for this experiment. Allow several GB of transfer for the public sources and ample memory for in-memory MATLAB and event readers. No previous MindGuard weights or credentials are needed.

~~~sh
set -eu
umask 077
unset MG_APP_ROOT
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
WORK="$HOME/MindGuardResearch.nosync"
mkdir -p "$WORK"
python3.14 -m venv "$WORK/env09"
. "$WORK/env09/bin/activate"
python -m pip install -r ../general/requirements.txt h5py==3.16.0
RUN="$WORK/study09"
mkdir -m 700 "$RUN"
python run09.py "$RUN" --check
python run09.py "$RUN"
~~~

The first command with --check runs offline. The second requires network access to approved public releases. The driver calls the readers and checks the existing harmonisation gate, fits models, locks parameters, ingests the final group, scores the comparators, checks transfer, fits the separate drowsiness models and performs the exploratory assessment. It then exports graphs, audits the results, creates the dashboard and builds the archive. For a standalone step also set PYTHONPATH to include ../nmb using an absolute path. Use an empty run directory for a fresh study. Do not change source digests to ignore failures.

The temporary run directory contains coded research data. Do not sync, publish or commit it. The participant token salt varies on new downloads. Source and model digests, participant assignments, software versions and numeric results should be checked separately. A new salt changes provenance digests even when fitted values match. Different math libraries can affect low order bits.

## Verify

Check SHA256SUMS inside the extracted archive and compare the separate HTML with the dashboard SHA-256 in study.json. Source scripts are versioned here. Executing package09.py requires the complete private run directory. The graph-only files do not screen or harmonise incoming data. Use weights_only=True for trusted PyTorch state dictionaries and verify their hashes first.

The optional Linux browser regression script takes the directory containing the generated HTML as its only argument. Run a copy in a separate temporary Node project with puppeteer-core 26.3.0, @sparticuz/chromium 158.0.1 and the Chromium shared libraries installed. It checks desktop and two narrow display widths, both windows, both thresholds, all eight electrodes, visible counts, graph rendering and network isolation. No browser dependency is needed to read the dashboard.
