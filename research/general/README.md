# MindGuard · General scalp EEG research 03

27 December 2026 · Research only · [Results and failures](MODEL_CARD.md) · [Sources](sources.csv) · [Primary plan](PROTOCOL.md) · [Development amendment](ADDITION.md)

The programme now studies the organisation of the EEG across settings, including the background rhythm, sleep, paroxysmal activity, artefact and continuity. Each learning task requires a defined reference label, montage and validation population. The recording protocol determines which experiments are eligible. There is no classifier that can interpret every EEG or certify a normal result.

**No clinical use.** The published app, anaesthesia checkpoints, awake-paralysis protocol, original independent reserves, neonatal work and brain-age research are unchanged. This code has no app import, background service or treatment interface. It makes no consciousness or diagnostic inference. Silence from a detector cannot rule out a seizure. A moving or motionless person, a closed eye, a sleep stage, a sedative exposure or muscle attenuation cannot establish awareness.

## Follow-up study 04

[Longer seizure recordings and routine EEG research](../events/README.md) · [Held-out outcomes and failed comparisons](../events/MODEL_CARD.md). The follow-up used a separate recording-level cohort and reused the seizure test participants. It does not replace these frozen results.

## Learning objectives and limits

| Question | Implemented now | Evidence required for wider interpretation |
| --- | --- | --- |
| Background rhythms, spectral organisation and quality | Independent lead descriptors, peak and edge frequency, entropy, band composition and signal rejection. Posterior eye-condition classification on public baselines. | Matched eye-opening commands with verified compliance, regional and age-specific norms, device studies, expert artefact labels. |
| Sleep organisation and transitions | Five-category sleep staging, chronological context, home versus telemetry study and chin EMG strata. | More clinical sleep cohorts and separate evaluation of stage transitions, arousals, spindles and K complexes. |
| Seizures and paroxysmal events | CHB-MIT annotated event evaluation. The original neonatal model retains its own scope. | Independent long continuous recordings including seizure-free people, adult and paediatric sites, montage diversity, event subtypes and adjudicated mimics. |
| Interictal discharges, focal and generalised slowing, asymmetry | Quantitative lead descriptions only. Sharp transients withheld from training without event-level reference labels. | Expert event, laterality and morphology labels, agreement between readers, documented acquisition references. A disease label cannot label every epoch. |
| ICU continuity, suppression, periodic and rhythmic patterns | Earlier selected-epoch [suppression study](../nmb/RESULTS_02.md). No new ICU classifications. | Continuous expert EEG annotations including indeterminate intervals and sedation, age, artefact and device context. |
| Anaesthesia and paralysis | Existing [response work](../nmb/README.md) remains isolated. No new awake-block data, outcomes or replacement estimates. | Synchronous native voltages with confirmed effective block, assessable response channel, positive command response and independent blinded adjudication. |
| Neonates, wearables, intracranial EEG and rare disorders | No automatic mapping to new task heads. No generic diagnosis, prognostication or brain-age estimates. | Population-specific acquisitions and labels, calibrated inputs and locked whole-person external comparisons per domain. |

## Reproduction

From research/general in this branch, use an access-controlled folder outside version control. These scripts retrieve public data only from fixed PhysioNet releases. Do not add your own patients' recordings to the training folder. Use a fresh output directory on each run. Complete source files are checked against pinned SHA-256 manifests. They are processed in memory. Features, metadata, weights and individual errors remain private. Internet access is needed for acquisition. Training and reporting can use the completed cache without further acquisition.

The measured run used x86-64 Linux, Python 3.14.4, Node 22.23.5, torch 2.10.0+cpu, two CPU threads for training and seed 2703. Python dependencies are pinned below. The Mac and optional MPS path have not been tested. Use CPU for the reference comparison. The mandatory Node process imports the project's own harmonisation check from this checkout. Do not set MG_APP_ROOT unless explicitly testing against a separate checkout. The reference harmonisation source SHA-256 was `a5ce7032c23bab966837287cabedddcd9d403f145f7d1ee1b4b64c0b6410068f`.

~~~sh
set -eu
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
PRIVATE="$HOME/MindGuardResearch.nosync"
mkdir -p "$PRIVATE"
python3.14 -m venv "$PRIVATE/general-env"
. "$PRIVATE/general-env/bin/activate"
python -m pip install -r requirements.txt
python -m unittest discover -v
RUN="$PRIVATE/general03"
mkdir "$RUN"
python extract.py check "$RUN"
python extract.py develop "$RUN"
python learn.py "$RUN"
python history_model.py train "$RUN"
python extract.py evaluate "$RUN"
python report.py "$RUN"
python history_model.py evaluate "$RUN"
python transfer_check.py "$RUN"
python review.py "$RUN"
python review.py "$RUN" --local-errors
python bundle.py "$RUN"
python bundle.py --verify "$RUN/MindGuard-EEG-Models-03.zip"
~~~

The source fetch processes several GB across recordings. Use `--threads 1` with extract.py on low-memory systems. Verified measurements can be resumed. Legacy or mismatched inputs, malformed EDFs, duplicate waveform fingerprints, incompatible montages and broken checksums stop processing or enter the rejection log. The fixed train and test partitions cannot be reused for claims of new independent validation.

### Reviewing saved models

The separate model bundle contains the six original calibrated PyTorch task projections, three ONNX graphs for the frozen primary choices, two additional JSON tree ensembles, manifests and aggregate reports. Verify the archive with bundle.py. Check its SHA-256 against the recorded delivery digest separately. Integrity checks do not establish authenticity. Use only trusted states with weights_only enabled. No binary weights, EEG or participant results are committed.

- The primary models take the ordered feature arrays in [extract.py](extract.py), never a raw EDF or a display spectrum as model input. Spectral peak and edge are stored divided by 30. The matching .io.json defines order, shape, rate and interpretation. Missing inputs require abstention. Do not impute absent leads, invent calibration gains or infer a reference from REF.
- The shared PyTorch encoder is fitted jointly using all three development tasks. Each task gets a separate output layer. At evaluation the shared layer is copied into an isolated projection so deployment of the other heads is unnecessary. Scales, 8-SD clipping and calibration are in the model. The EEG preprocessing, recording checks, chronological context, descriptive abstention and episode rule remain outside ONNX.
- The additional history models use exactly the scale arrays in the respective frozen linear states and the calculation in [history_model.py](history_model.py). Tree nodes are stored as numbers. No pickled tree implementation or patient examples are included. These models remain exploratory and were not promoted or exported to a clinical system.
- The aggregate HTML uses no network requests, tracking, external fonts or JavaScript. The private review adds selected errors and feature occlusions. A displayed change is the effect of replacing one feature with its fitting mean across the leads, holding other features fixed. Correlations can make that replacement unrealistic. It is not a physiological explanation. Keep the individual version off shared storage.

### Describing a new recording locally

[describe.py](describe.py) is a separate offline viewer for an explicitly verified eight-second segment of a plain, continuous scalp EDF. It prints no diagnostic labels. The preview shows native lead amplitude envelopes and relative band power, peak frequency, SEF95, entropy, RMS and quality warnings. Verify units, passband, actual continuity, reference and selected native scalp leads independently. Replace the example values below with the recording's documented metadata. Use a separate private directory. The resulting excerpt.html contains the selected signal and must stay local.

~~~sh
python describe.py "$PRIVATE/example.edf" "$PRIVATE/preview" \
  --channels FP1-F7 FP2-F8 --reference "native bipolar" --low 0.5 --high 30 \
  --start 60 --verified-continuous
~~~

No electrode pairing is inferred. Records with gaps, EDF+ annotations in this preview, unsupported sample rates, ambiguous leads or missing calibration are rejected or return no measurements. The preview loads the whole EDF into memory. It does not run any fitted model on arbitrary clinical inputs.
