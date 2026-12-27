# MindGuard 07 · EEG wake scoring and muscle activity

27 December 2026 · [Research model card](MODEL_CARD.md) · [Prospective analysis plan](PLAN.md) · [Public releases and permissions](sources.csv) · [Previous study](../burden/README.md)

The association between low chin activity and missed technician-scored W replicated in a separate Boston cohort. A temporal classifier caught more low-chin W than a newly trained logistic reference, at a cost in sleep specificity. That cost crossed the study limit in a secondary timing analysis. **Keep all models in offline research.** No eligible EEG recorded during independently confirmed awake systemic blockade was added. Clinical output is always withheld.

[Follow-up study 08](../specificity/README.md) tested fixed thresholds on new Boston recordings and assessed transfer to an auditory keypress task. The temporal classifier frequently called sleep during documented responses. Clinical use remains unsupported.

## Read the results

Open MindGuard-EEG-Review-07.html in a local browser. Choose the site, model and decision rule. The first section always shows the locked pilot model. The later sections distinguish the chosen model from its comparators and the separate timing audit. The report contains aggregate observations only. It works offline and reads no patient files.

MindGuard-EEG-Models-07.zip contains the model card, source register, protocols, aggregate assessments, fitted weights, calibration and decision rules, seven numerical ONNX graphs, environment details and SHA256SUMS. The archived study.json pins the accompanying dashboard and the research scripts. Never connect a graph directly to a clinical interface.

## Reproduce on private research storage

Start from this folder in the study 07 research branch, with Node 22.23.5 and Python 3.14.4. Place the original public-data study 06 archive in the private working folder first. The expected SHA-256 is 35ebce7016714043989bac94b7ceb4dfc3d77cce4fa11305ddec55d005382bc6. Only public recordings are fetched. Budget for tens of GB of streaming transfers. Keep the working directory outside Git, cloud sync, patient records and shared drives. The driver stops on an invalid source or model lock.

~~~sh
set -eu
umask 077
unset MG_APP_ROOT
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
WORK="$HOME/MindGuardResearch.nosync"
python3.14 -m venv "$WORK/env07"
. "$WORK/env07/bin/activate"
python -m pip install -r ../general/requirements.txt h5py==3.16.0
RUN="$WORK/study07"
mkdir -m 700 "$RUN"
cp "$WORK/MindGuard-EEG-Models-06.zip" "$RUN/study06.zip"
python run07.py "$RUN" --check
python run07.py "$RUN" --examples
~~~

Omit --examples for an aggregate-only run. The preflight performs no network download. The reference run used two threads on a Linux x86-64 CPU, with torch 2.10.0+cpu from the PyTorch CPU index. No Apple processor was available. The study uses deterministic CPU operations, including when launched on a Mac. Recheck parity on each platform. The reported training and tests were run in stages. The driver serialises those same stages. A repeat analysis cannot provide another independent assessment.

## Trace and audit

- read07.py and collect07.py check pinned file inventories, native samples, reference clocks, repeated EEG, allocation integrity, the project compatibility check and quality. Only temporary derived descriptors and manifests persist during the run.
- fit07.py uses only the development partition. It freezes selection, calibration, operating points and weights. control07.py reproduces the primary CNN state before fitting the [unweighted control](CONTROL.md).
- evaluate07.py evaluates each site without refitting. boundary07.py performs the separate [post hoc timing and trade-off audit](BOUNDARIES.md). sparse07.py compares [annotation review priorities](SPARSE.md) on existing NMT files only.
- trace07.py optionally renders private-review/internal.html and private-review/external.html from the verified sources. Each shows a deterministic pair of missed and detected low-chin W epochs from the same night, native time traces, relative spectrograms and local feature replacements. Keep these examples private. They illustrate failures and cannot estimate performance.
- export07.py checks native, PyTorch and ONNX outputs on every quality-passing assessment interval. review07.py builds the aggregate dashboard. package07.py verifies provenance, screens aggregate fields and enforces a release allow-list. No development cache, public source identifier list, EEG, chin series, individual predictions or example pages belong in the release.

The existing clinical app, anaesthesia research, brain-age work, 531 NMT controls and DOSE-I files are untouched. A repeat clinical study still needs separate permission, governance, participant-level validation and clinical assessment.
