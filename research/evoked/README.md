# MindGuard 10 · Auditory responses and instructed attention

27 December 2026 · [Model card](MODEL_CARD.md) · [Data sources](sources.csv) · [Previous experiment](../response/README.md)

**Do not deploy.** An EEG classifier predicted a keypress for every eligible auditory target at 0.50. An event-only control identified the requested attention modality better than the separate attention classifier. No awake-paralysis cohort qualified. Clinical requests always abstain. Neither the published application nor previous research models consume these outputs.

Open MindGuard-EEG-Review-10.html locally to inspect the two sites, decision rules, later analysis, event controls, age groups, aggregate time courses, training losses and numerical checks. No uploads or patient input. MindGuard-EEG-Models-10.zip contains frozen state dictionaries, ONNX projections, environment, protocols and aggregate results for private research. No raw data, individual scores or personal roster are included.

[Study 11](../covert/README.md) tests which hand was cued during overt movement and imagery, with time-aligned forearm EMG and a separate transfer cohort. The awake-paralysis question remains open.

## Replication

Use a private, non-synced location outside the repository and apart from clinical data. From research/evoked in the full branch, allow about 13 GB of network transfer and several GB of working space and memory. Use a fresh run folder for each attempt. These steps were tested with Python 3.14.4, Linux x86-64 CPU and Node 22.23.5. Computation on the user's Mac or Apple Silicon was unavailable.

~~~sh
set -eu
umask 077
unset MG_APP_ROOT
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
WORK="$HOME/MindGuardResearch.nosync"
mkdir -p "$WORK"
python3.14 -m venv "$WORK/env10"
. "$WORK/env10/bin/activate"
python -m pip install -r ../general/requirements.txt h5py==3.16.0
RUN="$WORK/study10"
mkdir -m 700 "$RUN"
python run10.py "$RUN" --check
python run10.py "$RUN"
~~~

The preflight is offline. The second invocation reads the two pinned public releases and verifies the corrected Indian version. It uses the existing harmonisation adapter, event and software checks, training, model locks, held-out ingestion, release reconciliation, evaluation, auxiliary audits, export and packaging. The external duplicate check requires the completed San Diego assessment manifest. During development the two downloads ran concurrently and the external comparison stopped until that manifest existed. The final driver performs them in order.

Never bypass source hash failures, replace missing leads, train on assessment cases or count repeated study participants as new independent evidence. The private run folder contains coded data, event metadata and derived clips. Do not publish, commit or synchronise this folder. Use the repository's established local data governance and retention procedures.

## Evidence

- [Analysis plan](PLAN.md) and [implementation details](RULES.md) describe the prespecified hypotheses and the sampling-rate check. These internal notes were written before fitting and are not an externally registered protocol.
- [Release amendment](RELEASE.md) documents the excluded Indian run. [Diagnostics](AUDIT.md) were specified during training before assessment scores.
- [Matching](MATCH.md) and [common support](OVERLAP.md) are explicitly exploratory after assessment. No subsequent refitting of the frozen EEG models was performed on these outcomes.
- The optional Linux dashboard regression script takes a folder containing the dashboard as its sole argument. Run a copy from a temporary node project with puppeteer-core 26.3.0, @sparticuz/chromium 158.0.1 and Chromium shared libraries. A browser alone suffices for viewing.
- Check SHA256SUMS after extracting the archive, study.json for code digests and the dashboard hash, model/lock.json for selections and calibration maps, and graphs/spec.json for input and output contracts. Trusted PyTorch states are loaded with weights_only=True. The CPU fits and calibration were reproduced on the same private clips. Different numeric backends can affect low-order digits.

No graph includes clinical eligibility, event verification, signal checks or motor-capacity verification. A button response is a recorded behaviour. Failure to move can never provide a ground-truth label for loss of consciousness.
