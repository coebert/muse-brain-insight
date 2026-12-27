# MindGuard · EEG review and muscle activity study 06

27 December 2026 · [Measured results and limitations](MODEL_CARD.md) · [Primary protocol](PLAN.md) · [Public sources and permissions](sources.csv) · [Study 05](../localisation/README.md)

A recording-level filter sharply reduced the number of normal-designated files sent to review. It also removed 443 of 477 previously detected marked windows. **Reject the filter.** In a separate sleep study, the EEG-only classifier missed substantially more expert-scored wake epochs during lower chin muscle activity. Treat this as a warning about possible confounding. No new recording in this study verifies responsiveness during neuromuscular blockade.

All components are offline and experimental. Clinical output is always abstention, including when blockade information is missing, stale, conflicted, present or apparently absent. No app route, registry, alarm, clinical comparator, brain-age research or anaesthesia checkpoint changes. No patient inputs. No dose, diagnosis or patient monitoring use.

## Follow-up study 07

[EEG wake scoring and muscle activity](../replication/README.md) checks the low-chin finding in two additional cohorts, compares temporal models and reports a separate timing sensitivity analysis. The original pilot models and results are unchanged.

## What to open

MindGuard-EEG-Review-06.html opens locally in a browser. It contains aggregate results only. The selectors change the proportion of each file reviewed, annotation family and model. The data are fixed. No script reads local EEG or requests a network service.

MindGuard-EEG-Models-06.zip contains parameter files, the temporal network state, input specifications, ten numerical ONNX graphs, protocols, six aggregate result files and their checksums. The graphs reproduce research scores on verified feature matrices. They do not include eligibility checks or provide an interface for live signals. See graphs/spec.json for types, dimensions, order, thresholds and parity. The package intentionally omits the private manifests, raw data and individual predictions. Keep the preceding study 05 archive for end-to-end reproduction.

## Reproduce

Use the research branch and run from research/burden. The reference environment was an isolated Linux x86-64 CPU, Python 3.14.4, Node 22.23.5, PyTorch 2.10.0+cpu and pinned packages from ../general/requirements.txt. No Apple hardware was accessible for the reference run. The deterministic CNN uses CPU with two threads, including on macOS. Python wheels and floating-point results may vary across platforms. Use a fresh directory outside Git, backups and synchronised folders. The public downloads require several GB of network transfer. Keep temporary files private.

~~~sh
set -eu
umask 077
unset MG_APP_ROOT
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2 OMP_NUM_THREADS=2
export PYTHONDONTWRITEBYTECODE=1
WORK="$HOME/MindGuardResearch.nosync"
mkdir -p "$WORK"
python3.14 -m venv "$WORK/env06"
. "$WORK/env06/bin/activate"
python -m pip install -r ../general/requirements.txt
RUN="$WORK/study06"
mkdir -m 700 "$RUN"
cp "$WORK/MindGuard-EEG-Models-05.zip" "$RUN/study05.zip"
python run06.py "$RUN" --check
python run06.py "$RUN" --workers 8
~~~

The prior archive SHA-256 must be 6f8c71aac5836dcd38777f449752018652e4c4e2915687c9b5912e50fa288d50. On Linux the CPU build can be installed first from the PyTorch CPU wheel index. The preflight checks the inherited release, source tree, Node and unit tests without downloading data. The driver lists each subprocess in order. It trains on development data and verifies locks before opening the new assessment data. The primary recording filter was locked first in the reference run. Supplementary analyses used the known cases as documented in the protocols. Running these steps again does not create an independent validation cohort.

## Audit and boundaries

- ingest06.py inherits participant assignments, verifies the archive, signal hashes and compatibility checks, and extracts relative features. fit06.py freezes the primary choice. evaluate06.py enforces numerical reproduction of the original 05 counts.
- context06.py trains a temporal CNN. queue06.py describes a post hoc review budget and grouped feature perturbations. [Supplementary comparisons](SUPPLEMENT.md) use the same internal cohorts.
- psg06.py checks the publisher manifest, paired EDF clocks, epoch labels and quality. sleep06.py and dependence06.py examine the [sleep and EMG hypothesis](MUSCLE.md).
- The study 05 public NEMAR reader and movement06.py implement the [device comparison](MOVEMENT.md). Movement cues have no role in fitting the sleep or anaesthesia models.
- export06.py checks the numerical graphs against PyTorch and native scoring. review06.py generates the offline dashboard. package06.py verifies model locks, graph hashes and result provenance and includes only explicitly listed files.
- Review the source terms before repeating the study. Stop on a changed release, unrecognised identifier, invalid clock, overlap, unsupported input or altered model. Never promote a re-run solely because scores changed. The 531 reserved normal-designated NMT recordings remain unopened.
