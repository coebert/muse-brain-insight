# MindGuard · Seizure and routine EEG studies 04

27 December 2026 · [Results and limitations](MODEL_CARD.md) · [Seizure plan](PROTOCOL.md) · [Routine EEG plan and amendments](ROUTINE.md) · [Source decisions](sources.csv)

**Offline research only.** The seizure experiment failed its advancement criterion. These models cannot rule out seizures, interpret arbitrary patient recordings or determine consciousness. The research output for clinical inputs is always abstention. Production code, the original anaesthesia programme, the independent reserves and brain-age work are unchanged. Do not plug these weights into an app model selector, alarm or treatment system.

This folder imports the existing [general EEG helpers](../general/README.md) directly. No application module imports this folder. The two research studies have separate participants, features, weights and scoring. Do not combine their labels or treat one as independent validation of the other.

## Follow-up study 05

[EEG timing, electrode tags and device transfer](../localisation/README.md) preserves the study 04 splits and model files. Timing improved internally, but 44 of 45 additional same-source normal recordings crossed the new any-mark review cut. Clinical output remains abstention. [Results and limitations](../localisation/MODEL_CARD.md)

## Reproduction

Reference environment on isolated Linux x86-64 CPU used Python 3.14.4, Node 22.23.5, PyTorch 2.10.0+cpu, two threads and fixed seeds. CPU and the pinned packages are the reference. No Apple GPU was available for testing. Dependencies are in [requirements.txt](../general/requirements.txt). The study is substantial. Allow several GB of private scratch space and tens of GB of public downloads. Run in the checked-out research branch from this folder. Use a secure directory outside the repository. Do not point any of these paths at a personal recording library.

The previous model archive is the exact private general-03 research delivery. It contains parameters learned from public recordings. Copy it to the private research directory below before running. The digest is verified before loading. A fresh run may require provisional package pins for another platform. Keep these changes separate from the measured reference run.

~~~sh
set -eu
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
unset MG_APP_ROOT
WORK="$HOME/MindGuardResearch.nosync"
mkdir -p "$WORK"
python3.14 -m venv "$WORK/events-env"
. "$WORK/events-env/bin/activate"
python -m pip install -r ../general/requirements.txt
python -m unittest discover -v
RUN="$WORK/events04"
mkdir "$RUN"
cp "$WORK/MindGuard-EEG-Models-03.zip" "$RUN/previous.zip"
python records04.py audit "$RUN"
python records04.py development "$RUN"
python sequence04.py "$RUN"
python records04.py assessment "$RUN"
python benchmark04.py "$RUN"
python diagnostics04.py "$RUN"

python catalogue04.py
python routine04.py development "$RUN" 3
python nmt04.py train "$RUN"
python routine04.py test "$RUN" 3
python nmt04.py evaluate "$RUN"
python timing_check04.py "$RUN"

python package04.py "$RUN"
python package04.py --verify "$RUN/MindGuard-EEG-Models-04.zip"
~~~

Use the PyTorch CPU index for the reference +cpu wheel where needed. For intermittent public source errors, repeat only the failed acquisition step. Verified local measurements resume. A source change, different manifest, version discrepancy, altered measurements or broken archive requires investigation. A stopped training step may leave a partial model folder. Use a fresh private run directory for a new training run. Release comparisons require matching inputs, partitions and code. Never relabel the evaluated people as untouched in a future fit.

## Data handling

- CHB-MIT ingestion uses the publisher's pinned SHA-256 manifest and the existing calibrated EDF readers, release checks and source compatibility gate. The complete positive and negative file rules are in [records04.py](records04.py).
- The NMT-Events reader checks the pinned ZIP central directory against a SHA-256, requests only specified byte ranges over HTTPS, verifies the archive CRC and size of extracted members, and computes individual SHA-256 values. It checks the CSV metadata and cohort roster. It does not claim to have downloaded and hashed all 10 GB of that archive. It rejects unsupported name placeholders and never stores absolute clocks or patient header strings in outputs. The clock comparison is a Boolean. One source tabulated only as a catalogue uses the older NMT release and has no training role.
- The numerical software checks use artificial fixtures. Only measured public EEG contributes to recorded study performance. Plans, annotations, feature caches and private_errors04.json are local study materials. The latter contains an ordinal file number and event details and must stay private. Never commit or upload the study directory. The release builder selects aggregate outputs and weights by explicit name and verifies internal checksums. Verify the separately recorded archive hash as well.

## Model contracts

CHB-MIT uses the ten bipolar channels in [cohorts.py](../general/cohorts.py) at 256 Hz and ordered 15-dimensional descriptors in [extract.py](../general/extract.py). Apply the fitting mean and standard deviation per lead, clip at eight standard deviations, then construct the causal rows in [sequence04.py](sequence04.py). History is reset at poor signal or new files. The temporal networks use five such rows with a validity column, including the current completed epoch. The fitting-only pretext model predicts current summaries using four prior rows. The tree takes 211 values in boost_x order. The graph emits two research probabilities in background and annotated-ictal order. Metadata, signal checks, scale preparation, lag construction and two-window confirmation are outside the graph. Passing an arbitrary feature vector to ONNX bypasses these protections.

NMT-Events uses only 19 named 200 Hz scalp channels. The reader produces 66 features per two-second window. It retains mean, maximum, minimum and standard deviation across leads, maximum paired asymmetry and anterior minus posterior mean for each of 11 relative features. The recording model receives the median, 90th percentile, 10th percentile and standard deviation over usable windows in that order. It never receives the number of epochs or clinical fields. Use the fitting scale, model weights and calibration for the corresponding NMT task only. Event and whole-record labels have different meanings.

The aggregate review is static offline HTML with native expandable sections. It does not load files from the network. The graph and score files are for reproduction only. The selected development candidate remains separate from the published product.
