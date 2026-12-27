# MindGuard 10 · EEG during auditory tasks

**Research status on 27 December 2026 — clinical inference withheld.** The main model could not reliably distinguish a response from an omitted response in new participants. A second model could distinguish requested attention modalities to some extent, but stimulus frequency gave away much of the instruction. None of these experiments establishes a marker of consciousness or a method of detecting awareness during paralysis.

## Decision and primary endpoint

The main test asks whether an independently logged keypress follows a relevant rare tone. At the default threshold the model labelled **every eligible trial as a press** in both laboratories. Apparent sensitivity of 100% came with zero specificity. The model learned a response probability close to the high proportion of presses in calibration. Output calibration and discrimination were inadequate for the proposed application.

No eligible data in this study combined systemic neuromuscular blockade, independently verified preserved communication and aligned raw EEG. The priority awake-paralysis miss rate is unknown. A response requires an available means of movement. Its absence may reflect motor restriction, inattention, timing outside the chosen window, a recording failure or an incorrect decision. No omission is called unconsciousness. There was no anaesthetic administration verified in these tasks, no direct EMG or train-of-four ground truth, no sedative or depth reference, and no time-to-recovery endpoint. No BIS or other processed index provided a label. No DOSE-I recordings or earlier model parameters were used.

## Data and integrity

All files came from public CC0 releases with pinned manifests. [The register](sources.csv) credits the datasets, describes checksums, permissions and other screened candidates. Each source's own coded keys stay private. We checked participant keys, group allocations, acquisition format, event clocks, whole-file digests, selected signal streams and individual channels, identical windows, and repeated sessions across splits. There was no identity linkage across institutions and original source anonymisation cannot be independently certified. Undisclosed overlaps or transformed copies remain possible.

**San Diego.** The OpenNeuro dataset ds002893 was accessed via NEMAR on002893 v1.0.0. The same 49 coded adults contributed 52 runs. Splitting by participant preceded epoch generation. The first format example stayed in training. The research release contains 19 younger and 30 older adults, with four missing numeric ages and known ages spanning 20–78. This exceeds the upper limit given in the README. We used the original group categories. We did not use birth year or laboratory identifiers as predictors.

| Stage | Participants | Main targets after quality checks | Presses | No press |
|---|---:|---:|---:|---:|
| Fit | 25 | 5,822 | 5,042 | 780 |
| Select | 6 | 1,333 | 969 | 364 |
| Calibrate | 6 | 1,389 | 1,267 | 122 |
| Assess | 12 | 2,846 | 2,490 | 356 |

A high 550 Hz tone is a target only under an auditory instruction. In some blocks that instruction is fixed in advance. In others, a simultaneous spoken and displayed word tells the person to listen or watch. In both conditions we checked the relevant modality and the task role before looking for a key event. A press requires a single button marker 260–800 ms from the relevant tone. We do not treat a marker's target-detected tag alone as evidence of a correctly timed event. A no-press trial has no press in 800 ms with complete observation. Stimulus, press and cue times were reconciled to the same EEG sample clock. Their source is separate from the model features, although absolute stimulus delay and key hardware latency were not measured independently.

In the 14 assessment runs, 3,463 attended tones with usable cue context were screened. There were 455 recent presses, 84 competing targets and 77 ambiguous or rapid responses. Of 2,847 linked trials one failed signal checks. We did not assign targets to rows with unresolved cue context. The linked press and omission labels can still be noisy, particularly when other stimuli occur nearby. In a stricter post hoc screen of the immediate event neighbourhood, the primary within-person AUROC was 0.528.

**Rishikesh.** The assessment used a different eyes-closed task with rare 1,000 Hz targets. The 13 coded adults were aged 24–58. Author annotations, response times and separate button markers had to agree. We screened 4,244 targets across 38 retained runs and removed 75 ambiguous, 38 boundary, 10 prior-event and 50 timing conflicts, then 2 low-quality trials. Of 4,069 remaining targets, 3,494 had a verified press and 575 had no press in the observation interval. Three people accounted for 411 of those omissions. Without the first person inspected for format, the within-person AUROC was 0.514 (0.456–0.580) in the remaining 12 people.

The [version audit](RELEASE.md) identified one changed EEG recording with a documented blank segment. It was excluded in full before scoring. All 152 EEG, acquisition, channel and event files used for the retained runs matched the newer release by size and provider digest. No Indian observations contributed to model selection or calibration. This is a cross-task laboratory check, without independent clinical validation.

## Signal inputs and model selection

The UCSD data include 33 scalp electrodes, two eye channels and a left mastoid channel. The README and sidecars disagree about the mastoid reference and lower passband. We used an unknown reference in the compatibility check and a conservative 0.1–60 Hz passband. The nominal 250 Hz was slightly higher in 10 runs across development and assessment. Treating the timebase as exactly 250 Hz over a long run would misalign events. We used the actual rate and reconciled BIDS events with one-based EEGLAB markers to within 0.01 sample. The Indian study used BioSemi CMS/DRL at 256 Hz and zero-based BIDS markers with uncertain original passband. We resampled each cropped segment in isolation. Different reference schemes, apparatus and analogue filters can affect transfer.

Only F3, F4, Fz, Cz, Pz, O1, O2 and Oz in that order enter the EEG models. Each crop is finite, nonflat, screened for duplicate channels and outliers, centred across time and referenced to the measured lead mean. We normalised signals, applied a third-order 2–28 Hz Butterworth bandpass in second-order sections forward and reverse within each crop, then standardised channel variation. No amplitude calibration, artificial gain or claim of equivalence to the MindGuard wearable montage. The filtering can spread information within an epoch, precluding exact latency localisation. The original preprocessing can also affect timing.

The primary input spans −640 to +160 ms, excluding the end. Comparison inputs are the previous 800 ms, two seconds ending at +160 ms, and a separate −500 to +300 ms interval. The later comparison requires no intervening stimulus and at least 400 ms to any press. It uses future response timing and cannot be used online. Responses occurring under 260 ms were already excluded from the main analysis. A minimum of about 100 ms between a crop and recorded movement cannot exclude motor preparation, tension, eye activity or other artefacts.

The independent selection group chose among linear time averages, a 1D CNN and, for the main task, a two-second CNN. Simpler candidates within 0.01 AUROC were preferred in that order. The short 1,921-parameter CNN was selected for all three experiments. Training used equal total weight per participant, AdamW, 14 epochs and seed 271210. Comparators included a constant training prevalence, pre-target spectral and time regressions, two eye channels alone and event history without EEG. No comparator was substituted after observing assessment scores. We used monotonic logistic calibration and locked all thresholds before reviewing the final group. The age groups, past events, response times and eye activity do not enter the EEG models.

## Results

The primary ranking measure is AUROC within a person's run and condition, averaged first over informative recording strata and then equally across participants. Runs or conditions missing a class cannot supply an AUROC. Pooled metrics count trials. Uncertainty is a descriptive 95% percentile interval from 5,000 whole-participant resamples, conditional on the learned model. Small samples, calibration uncertainty, multiple exploratory analyses and repeated observations constrain interpretation.

| Measure | UCSD 160 ms | UCSD 300 ms, restricted | India 160 ms |
|---|---:|---:|---:|
| Trials | 2,846 | 1,424 | 4,069 |
| Within-person AUROC | 0.515 (0.449–0.588) | 0.558 (0.502–0.620) | 0.509 (0.454–0.572) |
| Pooled AUROC | 0.489 (0.420–0.561) | 0.540 (0.488–0.598) | 0.677 (0.590–0.741) |
| Average precision | 0.869 | 0.801 | 0.924 |
| Brier loss | 0.1123 | 0.1649 | 0.1253 |
| Constant Brier loss | 0.1095 | 0.1651 | 0.1214 |
| Ten-bin calibration error | 0.0453 | 0.0277 | 0.0808 |
| Pre-tone linear AUROC within people | 0.527 | 0.493 | 0.530 |
| History of events alone | 0.587 | 0.583 | Unavailable |

The primary result changed by −0.012 (−0.066 to +0.044) relative to the pre-tone time course. The two-second CNN reached 0.511. Shifting the primary predictions by half a recording within condition gave 0.522. The status of the recorded response is therefore poorly recovered. The later comparison improved by 0.047 (0.010–0.090) on the 1,423 target trials common to both intervals. Its dependence on future timing, the stronger event-only comparison and a pre-stimulus spectral score of 0.571 prevent attributing this difference specifically to an evoked cortical response.

| Operating point for the 160 ms model | Presses missed, UCSD | No-press trials detected, UCSD | Presses missed, India | No-press trials detected, India |
|---|---:|---:|---:|---:|
| Default 0.50 | 0 / 2,490 | 0 / 356 | 0 / 3,494 | 0 / 575 |
| Fifth percentile 0.8604 | 111 / 2,490 | 10 / 356 | 4 / 3,494 | 3 / 575 |
| Youden cut-off 0.9179 | 1,006 / 2,490 | 146 / 356 | 371 / 3,494 | 147 / 575 |

The final row corresponds to sensitivity and specificity of 59.6% and 41.0% in San Diego, and 89.4% and 25.6% in India. The thresholds are research comparisons only. The dashboard and results file provide confusion matrices, precision, recall, calibration bins, intervals and trial accounting. The San Diego within-person estimates were 0.466 in five younger and 0.550 in seven older participants. The bottom and top quartiles of a separate C3 minus C4 high-frequency fraction gave 0.508 and 0.575. This ratio of 35–45 to 4–45 Hz activity can reflect noise and cortical or muscle activity. It cannot identify EMG loss or pharmacological paralysis. In the transfer experiment these estimates were 0.540 and 0.497.

## What did the model learn about instructions?

On ordinary 500 Hz tones we tested requested auditory versus visual attention during shifts. These tones themselves did not call for any press. We excluded recent cues, nearby rare targets and presses, and required a confirmed relevant target press elsewhere in the same cue period. This is response-conditioned selection, without direct evidence of attention at the instant of each tone. The source descriptions of visual colours conflict. The coded infrequent visual role was used for linkage. No labels were inferred from colour words.

The short CNN achieved within-person AUROC 0.640 (0.594–0.687) on 3,847 ordinary tones. The prior-event-only model reached **0.931**. In the assessment shift blocks there were 9,128 ordinary tones and 4,609 ordinary visual events during auditory instructions. During visual instructions there were 4,663 ordinary tones and 9,191 ordinary visual events. Sensory adaptation and the task schedule can therefore mimic a difference in voluntary attention. Scores averaged across 16 cue periods per known instruction yielded AUROC 0.908. That averaging uses known labels, strengthens schedule effects and cannot establish command following. In the fixed-condition control, actual modality gave 0.566 and the irrelevant cue word 0.514.

In an explicitly [post hoc analysis](MATCH.md) matching the same previous two stimulus types and similar timing, EEG ranked the auditory condition higher in 55.7% of pairs on average across participants (49.7–63.1%, 214 pairs). The event-only score still ranked 85.5% correctly. Adding the EEG score to the history comparison gave a small exploratory AUROC gain of 0.0055 (0.0031–0.0079). Only 24 pairs survived a [further common-support restriction](OVERLAP.md). We withheld the estimate. On 76 stricter press-versus-no-press pairs the EEG concordance was 47.1% (28.7–63.9%). Neither audit establishes an independent motor-free measure.

## Warnings, reliability and next experiment

The [warning analysis](AUDIT.md) flagged 78 of 2,846 UCSD trials and 417 of 4,069 Indian trials as distant from development EEG. Removing those and scores near 0.50 still detected no omissions at the default rule. A narrow range of confident scores can conceal a model that predicts only one class. No validated confidence, burst suppression, anaesthetic agent, awareness, drug dosing or individual prognosis output is available. The clinical entry point returns no score and abstains under every blockade state, including conflicting, unknown or stale information. There is no deployed app path. A comparison with the existing depth algorithm would require a compatible montage and aligned clinical endpoints, absent here.

The private archive includes 16 PyTorch states and matching ONNX numeric projections. The graphs require prechecked float32 features. The short and history CNNs take N × 8 × 200 and N × 8 × 500. The spectral and temporal baselines take 32 and 200 values per trial. The eye-only control takes 50. The two float64 outputs are [no press, press] or [visual task, auditory task]. Use the graph specification, model lock, preparation code and protocols together. The graphs alone provide no quality or scope checks. The 75,896 comparisons reuse trials across graphs. Largest absolute PyTorch–ONNX difference was below 1.34 × 10⁻⁷, with agreement at all three rules. Repeated CPU fitting reproduced the same parameter and calibration files.

The next informative experiment needs identical, counterbalanced stimulus histories across instructions and a delayed response after a fixed observation interval, with direct EMG and eye recordings. Use separate cue and target response clocks. Keep any new, authorised awake-paralysis cohort completely separate from development. Document positive communication through an available response route, its timing, drug exposure and measured block. A behavioural absence during blockade cannot serve as a validated negative label.
