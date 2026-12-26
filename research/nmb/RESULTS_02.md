# MindGuard · EEG research extension 02

26 December 2026 · Retrospective development only · [Plan and amendments](EXTENSION_02.md) · [Source register](sources.csv) · [Original nmb-01 model card](MODEL_CARD.md)

## Decision on awake paralysis

**No eligible independent awake-paralysis participants. False reassurance, sensitivity, specificity, calibration, coverage and detection delay under verified block remain unmeasured.** The ordinary interface continues to abstain. No anaesthetic-response model was updated, promoted or deployed. The two experiments below answer separate, narrower questions.

The primary error would be a low-response label during effective blockade in a person independently demonstrated to be responding to a command. Even a correct label would not establish absence of awareness. No BIS, processed monitor score, loss of EMG, drug timing or unassessable motor response served as a consciousness label.

| Evidence | Decision |
| --- | --- |
| [Schuller et al.](https://pubmed.ncbi.nlm.nih.gov/26174308/) | Isolated-forearm communication described. No authorised native stream paired with command, response and block timings obtained. Replays cannot increase the number of volunteers. |
| [Halder et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC13612226/) | Author access requires institutional and ethical approvals. Six published figure summaries have already informed development. The historical 1/6 error belongs to a separate comparator. Cuff release, response-channel availability and a reversal deviation need specific adjudication. |
| [Su et al.](https://doi.org/10.6084/m9.figshare.3851385.v1) | Cisatracurium exposure alone is insufficient. All 20 clinical matrices were finite, with three columns, 17,623,258 rows in total and 20 distinct third-column hashes. First-column increments were uniformly 0.01. This implies 100 Hz **only if** the unit is seconds. [Methods](https://doi.org/10.1371/journal.pone.0164104) describe 1 kHz acquisition and EMG removal. Raw status, units, clock, gaps, reversal, TOF and responses remain unresolved. No resampling, fitting or scoring. |
| [DOSE-I v2](https://zenodo.org/records/22145442) | Prior local propofol models and their 30-person internal test remain unchanged. No new access to recordings or weights. The 25-person same-source reserve was left unopened. Blockade was unverified in the prior analysis. |
| Other sources | Cambridge downloads remained unavailable. Access restrictions remain on Oxford, the multi-agent resting cohort, Hamburg and the Chinese induction record. No training on invasive recordings, voice-linked records, duplicates or sources awaiting permission. |

### Protecting the denominator

[Adjudication](adjudication.py) now requires the command and positive response to fall within the *same* scored interval, with allowance for clock uncertainty and unambiguous ordering. Confirmed, current blockade and evidence intervals must cover the expanded window. Adjacent intervals cannot borrow a response. Missing, stale, conflicting, mixed, unlinked or unassessable evidence fails eligibility.

[The independent roster check](roster.py) keeps the blinded reference separate from outputs. It requires the independent group to supply a fixed recording and participant roster, model digest, threshold, persistence and minimum coverage. There is no default threshold for this challenge. Freeze the roster and settings outside the scoring system. Inputs are in memory only.

- Each planned row contains the evidence required by `covers` and no model outputs. Each eligible interval must have one output keyed by pseudonym, recording, SHA-256, start and stop, with a matching model digest, score and reason. An abstention has a null score and an enumerated reason. Unexplained missing results halt the audit. Duplicate recordings, overlaps, mismatches and scores on ineligible intervals also halt it.
- Count people with **any** threshold crossing among scored people, with a two-sided exact 95% binomial interval. Report persistent episodes separately. Withhold the rate if either participant or eligible-time coverage misses the independently set floor. Empty and fully abstained cohorts have no error estimate.
- This is an accounting check. It cannot itself verify a recording, discover someone under a new pseudonym, authenticate approvals or guarantee completeness of the supplied roster. The [independent protocol](../learning/external-validation-protocol.md) still needs independent review, approval, registration and a locked external analysis before opening new challenge outcomes. No validation records were opened.

## 1 · Selected propofol burst-suppression morphology

[Doorn, Hassink, Frega and van Putten](https://doi.org/10.1093/brain/awag163) · [Figshare v1](https://doi.org/10.6084/m9.figshare.29859185.v1) · CC BY 4.0 · [Analysis](auxiliary.py)

The archive contains nine Awake and eleven Anes containers. All 20 had a matching embedded numeric recording key. One Anes container had an embedded AWAKE source name. We excluded that entire pair. We checked 53 epochs for shape, finiteness and duplicate content on the two selected leads. Three lead layouts occurred. We matched C3–P3 and C4–P4 by name at 250 Hz and required agreement within each pair. Post-arrest cases, cultures and simulations were excluded. Author verification of the person mapping remains outstanding.

Nine provisional keys supplied one preoperative baseline and one selected burst-suppression epoch each. Both observations from each key stayed together in leave-one-key-out evaluation. The first 50-second epoch of each condition was chosen without reference to model scores. No inference to unseen hospitals, unselected epochs, frontal leads or anaesthetic depth is justified.

| Fixed 0.5 threshold · 18 held-out predictions per model | Excursion spread | Spread plus low-excursion fraction |
| --- | ---: | ---: |
| AUROC (95% interval) | 0.889 (0.790–1.000) | 0.889 (0.790–1.000) |
| Average precision (95% interval) | 0.911 (0.836–1.000) | 0.911 (0.836–1.000) |
| Sensitivity | 6/9 (66.7%) | 6/9 (66.7%) |
| Specificity | 8/9 (88.9%) | 8/9 (88.9%) |
| Precision | 6/7 (85.7%) | 6/7 (85.7%) |
| Brier / five-bin ECE | 0.167 / 0.085 | 0.169 / 0.131 |
| Suppression ranked above own baseline | 9/9 | 9/9 |

**Both models missed three suppression epochs and flagged one baseline.** Exact 95% intervals are 29.9–92.5% for sensitivity and 51.8–99.7% for specificity. Ranking within a person did not ensure a reliable absolute threshold. The samples were preselected. There was no continuous negative control, onset reference, abstention model or separate probability calibration. AUROC and AP intervals use 1,000 whole-key resamples conditional on overlapping fitted folds. These are illustrative internal precision estimates. Neither probability output is suitable for deployment.

[Post hoc frequency check](band_check.py) reloaded each held-out fit, verified its original confusion matrix and Brier score, then reduced 30–42 Hz amplitudes to half and to zero with tapered edges. No decisions changed. Maximum absolute score changes at zero band amplitude were 0.0408 and 0.0375. Both models rejected all 18 single-lead inputs. Halving overall gain changed neither score. These edited signals test software sensitivity only. The band contains mixed sources and the intervention cannot reproduce neuromuscular blockade.

## 2 · Button omissions in natural drowsiness

[Alameda, Sanabria, Bekinschtein and Ciria](https://zenodo.org/records/21620509) · [OSF processed data and code](https://osf.io/3kgjw/overview) · [Preprint](https://doi.org/10.64898/2026.09.28.754917) · [Alignment](granada_link.py) · [Training](behaviour.py)

We used the authors' derived central theta and occipital alpha powers and the 1 kHz event tables. No new waveform extraction from the full Granada collection was performed. A response included an incorrect button choice. An omission meant no recorded button response meeting the task rule. Neither implies a drug state. This young cohort (18–30 years) cannot establish age generalisation.

The published BIDS conversion script maps different numeric study keys between releases. All 21,466 selected rows joined uniquely via that mapping and trial number. We checked stimulus code, block, accuracy, latency and the response side. The authors' original MATLAB preprocessing uses S32 on the left and S64 on the right. This resolves a discrepancy with S34 in the BIDS documentation for the purpose of this analysis. A marker also had to agree with the recorded side and timing to one sample. Of the earlier 279 unresolved latencies across the full event files, all exceeded 4 seconds.

We dropped 121 trials with a preceding press during the feature crop, six with a boundary or other event and two uncertain omissions. No duplicate predictor pairs or reused responses were found in the retained data. A single published assignment was used across files. No outcome, time, ID, block or reaction time was supplied to the predictor.

| Fixed split | People | Retained trials | Omissions | Excluded |
| --- | ---: | ---: | ---: | ---: |
| Fit | 16 | 10,774 | 2,255 | 60 |
| Model selection | 4 | 2,822 | 464 | 10 |
| Calibration | 4 | 2,374 | 649 | 21 |
| Internal test | 8 | 5,367 | 965 | 38 |

**Important leakage limitation.** No participant crossed the model partitions. The authors estimated spectral peaks and a 67th percentile using the wider record, then adjusted selected trials using neighbouring events, including later events. The source epoch extends to +5 ms to retain the cue marker. We cannot guarantee strictly causal spectral estimates or rule out temporal smearing from filtering. The subset is retrospective and conditioned on the predictors. This prevents an online forecasting claim even with participant separation.

The candidates used a log ratio, two separate log powers or a four-unit PyTorch network. Fit-only scaling, selection AUROC with a simplicity preference within 0.01, then monotone calibration on four other people. The two-power logistic model was fixed before test scoring. Selection AUROCs were 0.6894, 0.7161 and 0.7176 respectively. No new model or cut-off was chosen after testing.

| Same 5,367 test trials | AUROC | AP | Sensitivity | Specificity | Brier | ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Training prevalence | 0.500 | 0.180 | 0% | 100% | 0.148 | 0.029 |
| Log theta/alpha | 0.766 | 0.406 | 2.38% | 99.66% | 0.129 | 0.017 |
| **Two log powers, selected** | **0.765** | **0.406** | **3.11%** | **99.55%** | **0.130** | **0.040** |
| Four-unit network | 0.766 | 0.412 | 0% | 100% | 0.131 | 0.055 |

| Observed at test | Predicted press | Predicted omission |
| --- | ---: | ---: |
| Button press | 4,382 | 20 |
| Omission | 935 | 30 |

**The fixed 0.5 decision missed 935/965 omissions.** Four of eight people with responses had at least one false omission (exact 95% interval 15.7–84.3%). Precision was 60%. Mean within-person AUROC was 0.717. The descriptive abstention rule (0.35–0.65 or beyond four training SD) withheld 527/5,367 trials (9.82%), including all true positive decisions. **Zero of 711 retained omissions were detected.** This rule failed and must not be carried into the app.

Whole-person percentile intervals from 1,000 resamples of the eight test participants, conditional on the frozen fit, were AUROC 0.662–0.833, AP 0.198–0.543, sensitivity 0.55–5.80%, specificity 99.04–99.88%, precision 23.5–77.3%, Brier 0.086–0.178, ECE 0.028–0.100 and descriptive abstention 3.12–19.21%. Repeated trials weight people unequally. Refit uncertainty and domain shift are outside these intervals.

[Timing checks](sensitivity_02.py) found 257 selected rows below the source's 67th percentile and 32 latencies under 150 ms, as short as 7 ms. Four competing cue windows were already excluded by the original gates. Post hoc removal of the remaining flagged test trials left 5,286 trials, AUROC 0.763, AP 0.407 and 30/961 detections. Allowing preceding presses separately gave AUROC 0.762. These analyses use unchanged weights and threshold. They cannot undo source selection or certify that a press was intentional.

## 3 · Signal stress checks without response labels

| Public source | Verification and result | Interpretation |
| --- | --- | --- |
| Tamburro et al. [dry](https://doi.org/10.6084/m9.figshare.5537338.v1) and [wet](https://doi.org/10.6084/m9.figshare.5537326.v1), [study](https://doi.org/10.7717/peerj.4380) | Nine dry and ten wet recordings at 1024 Hz. Zero event markers in the analysed matrices. In non-overlapping 2 s segments, within-record upper versus lower 30–42 Hz power quartiles differed by a median 14.90 and 12.23 dB respectively. Median absolute differences in log alpha/delta were 0.377 and 0.430. | Extreme high-band separation follows from selection. No timed contraction labels or direct EMG. The low-band difference demonstrates covariation only. |
| Farnes et al. [Zenodo](https://zenodo.org/records/4245091), [Dryad](https://doi.org/10.5061/dryad.j9kd51c9q) | 40 spontaneous recording pairs of SET/FDT files across ten source groups. Two groups excluded for ambiguous eye-state names. [Analysis](ketamine_check.py) retained 32 files, 447 eight-second ICA-processed epochs at 250 Hz. Median within-person later minus earlier log alpha/delta was −0.565 eyes open and −0.062 closed on Fp1–F7 and Fp2–F8. Corresponding log high/low changes were +0.134 and +0.338. | Subanaesthetic ketamine protocol. The order comparison can include time or other effects. No verified response or blockade at the epoch. No pooling across eyes, cohorts or mirrors for model fitting. |

None of these cohorts supplies matched frontal clinical response windows for a fair comparison with the published MindGuard score. The original same-window comparisons remain in the [model card](MODEL_CARD.md). These studies cannot estimate time to clinical response loss, anaesthetic-agent or age interactions with block, or safety in a new hospital.

## Reproduce the extension in isolation

Use an empty, private, non-synchronised directory outside the checkout. The new scripts fetch fixed public source versions directly. Do not point them at patient files. The CPU run used a temporary Linux x86-64 research environment with Python 3.14.4, torch 2.10.0+cpu, NumPy 2.5.5, SciPy 1.18.1, ONNX 1.24.0, ONNX Runtime 1.32.0, pandas 3.1.2 and requests 2.34.2. Keep this environment separate from the original Mac run. The original [Mac setup](README.md) is a different stack. Recheck results and graph parity across platforms. From research/nmb in a dedicated environment with these dependencies, run the following.

~~~sh
set -eu
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
export RUN02="$HOME/MindGuardResearch.nosync/extension-02"
mkdir -p "$(dirname "$RUN02")"
mkdir "$RUN02"
python3 -m unittest discover -v
python3 auxiliary.py --fetch "$RUN02"
python3 band_check.py "$RUN02"
python3 ketamine_check.py --fetch "$RUN02"
python3 behaviour.py fetch "$RUN02"
python3 behaviour.py fit "$RUN02"
shasum -a 256 "$RUN02/granada-02/lock.json"
cat "$RUN02/granada-02/lock.sha256"
python3 behaviour.py test "$RUN02"
python3 sensitivity_02.py "$RUN02"
~~~

No DOSE-I access is needed for these commands. The source pins, versioned weight files, training loss history and preprocessing parameters are generated privately. Do not mix runs. The repeated CPU fit reproduced the lock and aggregate metrics from the verified cache. File hashes can change with serialization, numerical libraries or OS. A matching digest detects changes to the specified bytes only. It cannot certify external provenance or authorisation.

| Reference output | SHA-256 on the analysed run |
| --- | --- |
| aux-02 one-feature folds | `dac00813461c716eb5955ae5a2e06425b82f437f72bfb7c6f115aa4be6307217` |
| aux-02 two-feature folds | `3e35b20222897c03d32cb7a67e3815f301d83ee730d194d3c6c460fb1a1ca398` |
| aux-02 quality report | `4d4a280b397d578c35ec61190cfa8d96b304be49fbde48e2f0cd7772c1606650` |
| granada-02 frozen lock | `423e2d252637b791423338a37ffe2b91bf03498a2cb66ef8d0726f9726e7a1ca` |
| Selected two-power checkpoint | `bd7a73e258c8ba8dec6bb45dfc13c02a2f784967eb194ebb79ad0e91014d302d` |
| Offline ONNX graph | `07467f6541bce056ade457115684fb94e9243f88605c4ce2d3fe4472f1ff6308` |
| granada-02 evaluation | `0338bba2214b35f722bc16585599a63807de95efa25e3d7d1d0e884c562373e0` |

The graph receives float32 [N,2] natural-log source theta then alpha power. It returns float32 [N] omission estimates for the selected task. It lacks EEG extraction, source validation and operational abstention. ONNX opset 17 matched PyTorch on batches of 1, 7 and 5,367 trials to a maximum absolute discrepancy of 7.46 × 10⁻⁸ or less. No clinical graph was exported.

## Governance and attribution

Figshare v1 study materials and the Granada Zenodo release are credited under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The linked Granada OSF material and Farnes release indicate CC0. Transformations are described above. This report contains original aggregate analyses. No author endorsement is implied. Figshare checks used pinned file inventories, sizes and source MD5 values. Granada used checksummed processed and mapping files with a combined digest of 32 event tables. The Farnes analysis verified a pinned range and the CRCs for parsed archive members. Range checks do not verify unrelated members or complete large archives.

Only the needed public coded signals, labels and study metadata were analysed. Some archive paths carry dates. The checks do not establish anonymity of every original file. No re-identification, redistribution of recordings, participant-level outputs, fitted weights or private study artefacts is authorised here. This branch contains code and aggregate findings only. Never use it for clinical care or treatment decisions.
