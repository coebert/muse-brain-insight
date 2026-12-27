# MindGuard 08 · Wake detection during low chin activity and auditory responses

27 December 2026 · [Model card](MODEL_CARD.md) · [Source register](sources.csv) · [Study 07](../replication/README.md)

**Do not promote these models.** The Boston-calibrated temporal CNN labelled 596 of 1,211 intervals containing a target and recorded keypress as sleep in an unfamiliar laboratory task. No new recording with verified awake systemic neuromuscular blockade was identified. Clinical output always abstains. There are no changes to the clinical app, brain-age, anaesthesia model, dose calculations or published weights.

[Study 09](../response/README.md) trains a dedicated EEG model against documented task responses and tests it on the second Coimbra run. The same participants contributed both runs.

## Read the study

Open MindGuard-EEG-Review-08.html locally. The controls compare earlier Dutch and new Boston calibrations, alternative stage boundaries, age groups and models. The dashboard contains only aggregates and runs offline. The accompanying MindGuard-EEG-Models-08.zip includes numbered scripts' hashes, environment, protocols, four ONNX projections, the prior study weights used here, maps, operating points, checksums and aggregate evidence. Use model/lock.json for study 08. The prior directory is retained for exact reproduction. The diagnostic distance model is stored separately.

The [Boston plan](PLAN.md), [behavioural plan](BEHAVIOUR.md) and [history checks](RELIABILITY.md) document the hypotheses. The [padding amendment](PADDING.md) records a failed processing run and its correction. [Shift analysis](SHIFT.md) is post hoc. These are internal research notes. Publication, clinical use, supervision by an ethics committee and prospective registration are not implied.

## Reproduce

From this folder on the research branch, use Node 22.23.5 and Python 3.14.4. Put the exact previous private research package MindGuard-EEG-Models-07.zip in the work directory first. Its SHA-256 is aeb69fcbe36b9cf0bcb91ad3c3997ea8908f14b88874c60a2f0cb800f9a35af8. Use a non-synced private volume outside Git and clinical files. Allow tens of GB of transfer and several GB of working memory. The preflight checks existing code and the previous package offline.

~~~sh
set -eu
umask 077
unset MG_APP_ROOT
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
WORK="$HOME/MindGuardResearch.nosync"
python3.14 -m venv "$WORK/env08"
. "$WORK/env08/bin/activate"
python -m pip install -r ../general/requirements.txt h5py==3.16.0
RUN="$WORK/study08"
mkdir -m 700 "$RUN"
cp "$WORK/MindGuard-EEG-Models-07.zip" "$RUN/study07.zip"
python run08.py "$RUN" --check
python run08.py "$RUN"
~~~

The reference run used Linux x86-64 CPU, torch 2.10.0+cpu, two inference threads and three or four readers. No Apple Silicon device was accessible. Verify numeric agreement on a new platform. The stages were executed individually, with the same frozen parameters used for Boston and Coimbra. The driver runs these stages in series. An interrupted collection can be resumed via the corresponding individual script with unchanged source and private cache. A repeat run on these releases cannot supply a new independent result.

1. read08.py assigns keys before extracting 30 s EEG features. It checks the source versions, montage, prior allocation, file hashes, signal integrity, app compatibility and cross-split duplication. fit08.py freezes the monotone calibration and cuts before assessment.
2. response08.py verifies the separate auditory study, both event representations, references and sample rates. All participant keys, EEG descriptors and private manifests stay outside the repository. Neither analysis persists raw EEG.
3. evaluate08.py produces the principal comparisons, subgroup results, calibration and latency. reliability08.py tests history and padding. shift08.py fits one separate exploratory warning on calibration data alone.
4. export08.py tests parity. review08.py produces the local dashboard. package08.py verifies the analysis dependencies, hashes and scope of the release. The release excludes individual predictions, descriptors, recordings, diagnostic examples, source rosters and raw participant metadata.

## Next evidence needed

Prioritise a distinct cohort with synchronised EEG, quantitative neuromuscular monitoring, drugs, positive communication during confirmed block and a common clock. Keep the six earlier summary observations separate. Failure to respond alone cannot be a sleep or unconsciousness label. For the general EEG work, secure a public response-marked dataset with simultaneous muscle monitoring or a new device and centre. Freeze the age, timing and shift analyses before access. Use independent confirmation for the secondary combination and test the cost of history at common false-positive rates. Do not optimise on this release. The unused 733 annotated Boston keys remain outside these studies, subject to subsequent eligibility checks.
