# Model card · MindGuard 09 · 27 December 2026

## Decision

**Keep all candidates offline. Clinical output always abstains.** The primary 1D CNN missed 208 verified button presses and incorrectly predicted a response on 233 omitted targets. All five assessment participants had a missed response. No study 09 cohort has independently confirmed, time-aligned communication during systemic neuromuscular blockade. The awake-paralysis false-negative rate is unknown. No one should infer unconsciousness, protection from awareness or an appropriate anaesthetic dose from these scores.

This study asks whether short EEG segments contain information about an independently recorded **behavioural response to a particular stimulus**. A participant can see a letter and miss the memory match. A response also requires an intact and available means to communicate. We cannot use failed movement to establish lack of awareness. There are no inferred sedation labels, processed monitor targets or clinical reference classifications. This question is different from sleep stage classification and from detecting anaesthetic-related unresponsiveness.

## Primary experiment

Delorme and Brandmeyer's public Toulouse study includes repeated visual tasks before and after a neurofeedback experiment. We used continuous time-domain EEG in the public BIDS conversion, with prior high-pass filtering and downsampling. We never opened the original BDF directories. We kept both visits and tasks together per participant. The [plan](PLAN.md) records the split, models, comparisons and thresholds. All studies and terms are in [sources.csv](sources.csv).

### The integrity check changed the cohort

All 96 recording file checksums were distinct. Two codes in the fit and selection sets nonetheless shared an entire event table, the same ten measured traces and 49 identical pre-target windows on one run. An event-table digest also matched across calibration and final assessment for a second pair. No final-group EEG was inspected to make this decision. These observations cannot establish whether a person, event file or recording was misassigned. We excluded all four codes across every session before fitting and did not replace anyone. The [amendment](DUPLICATES.md) preserves the original failure. One additional run was omitted for a source conversion warning. Digest checks cannot rule out unrecognised overlap or transformed copies.

| Partition | People | Runs | Targets | Confirmed | Pre-target responses / omissions | Through 250 ms responses / omissions |
|---|---:|---:|---:|---:|---:|---:|
| Fit | 11 | 43 | 2,991 | 2,394 | 1,260 / 1,134 | 1,241 / 1,134 |
| Model selection | 2 | 8 | 544 | 448 | 277 / 171 | 261 / 171 |
| Calibration | 2 | 8 | 541 | 445 | 224 / 221 | 223 / 221 |
| Final assessment | 5 | 20 | 1,402 | 1,123 | 772 / 350 | 769 / 350 |

A verified target matches the letter two or three steps earlier. It must have regular surrounding timing. A response requires an explicit hit annotation, a single response marker on that trial, 150–1,500 ms latency and agreement of the two reported reaction times. A negative requires an explicit target miss, no response marker and at least 1.5 s of observation. No instructed withholding trials or unlabelled gaps enter as negative examples. A previous press within 1.25 s excludes the target. EEGLAB and BIDS events agree after adjustment for indexing to within 0.001 sample. They share a source clock. This establishes recorded behavioural evidence separate from the EEG features. It does not independently certify stimulus delivery, physical key latency or participant comprehension.

In assessment, 258 targets followed recent presses, 6 were ambiguous or late, 7 had invalid timing or insufficient follow-up and 8 failed the latency rule. One of 1,123 confirmed targets failed pre-target signal quality. The early analysis also removed three fast responses. The resulting coverage of all targets is 80.0% and 79.8%. The small post-label exclusion fractions, 0.09% and 0.36%, should not be read as confidence estimates. Every clinical request is withheld.

### Time, montage and quality

- The 64-channel BioSemi source reports CMS/DRL acquisition, continuous average-referenced processing, 1 Hz high-pass and resampling to 256 Hz. We retained F3, F4, Fz, Cz, Pz, O1, O2 and Oz in that order. The existing harmonisation checks permit relative theta, alpha and beta experiments. This montage is not equivalent to a frontal bipolar wearable. No amplitude correction, absolute voltage inference, delta, suppression or processed-index comparison is supported here.
- Crop one second before our signal transforms. Relative to the floored cue sample, the main interval is [−272, −16) samples, or −1062.5 to −62.5 ms, with the right end excluded. The second interval is [−192, 64), or −750 to +250 ms. For that interval require a press no sooner than 375 ms or a confirmed omission. The latter analysis depends on future response timing. Neither epoch rules out earlier motor preparation, task engagement, eye movement or time smearing from source preprocessing.
- Reject missing or non-finite data, flat or nearly identical leads, too few changes, extreme within-lead outliers and negligible in-band signal. Demean, re-reference to the eight measured leads, standardise per channel, apply a 256-point Hann taper, retain integer Fourier bins 4–29 Hz, reconstruct 128 samples and scale each channel to unit standard deviation. These are study-specific quality screens, without clinical sensitivity estimates. Reference and processing details matter.
- We calculated a separate C3 minus C4 high-frequency fraction using bins 35–44 and 55–75 Hz. The proxy never enters the models. It has no direct EMG reference. Within-recording bottom and top quartiles had pre-target AUROCs of 0.467 and 0.541, and early AUROCs of 0.504 and 0.572. These comparisons have different case mixes and cannot identify muscle dependence or simulate paralysis. Lead masking and band removal in the dashboard quantify changes after artificial perturbation. The influence function gives per-interval changes locally. No individual scores or waveforms are exported.

### Fitting and results

We fit the prevalence and task-only controls on training participants. We compared regularised logistic regression on 32 log band fractions and 256 time averages with a 1,705-parameter 1D CNN and a 1,627-parameter spectrogram CNN. The EEG models give each training participant equal total loss weight. The neural networks use AdamW for 16 epochs with fixed seed 291209. Model choice used the mean of within-recording AUROCs, averaged first across recordings of each participant and then across participants. We preferred the simplest model within 0.01 of the best score. The 1D CNN led both selection comparisons, at 0.549 and 0.556. Two people determined model choice and two other people determined calibration. This limits both. Monotone logistic calibration gave flat maps for the three other pre-target models and the early time regression. The archive preserves their uncalibrated ranking results too.

We locked models and operating points before ingesting final assessment EEG. All rates below use the recorded response as positive. Sensitivity is the proportion of verified presses detected and specificity is the proportion of verified omissions detected. The main comparison controls for participant, visit and task. Rates, pooled AUROC, precision–recall average precision, Brier loss and ten-bin expected calibration error (ECE) count trials. Intervals are 95% percentiles from 5,000 participant-level resamples, conditional on fitted models. Five final participants give limited uncertainty information regardless of the number of targets.

| Assessment | Before target | Through +250 ms |
|---|---:|---:|
| Within-person AUROC | 0.517 (0.480–0.559) | 0.526 (0.505–0.547) |
| Two-back / three-back | 0.509 / 0.519 | 0.498 / 0.539 |
| Pooled AUROC | 0.554 (0.481–0.591) | 0.564 (0.506–0.603) |
| Pooled task difficulty alone | 0.634 | 0.635 |
| Average precision | 0.736 (0.612–0.813) | 0.727 (0.616–0.812) |
| Brier loss / constant loss | 0.245 / 0.241 | 0.239 / 0.242 |
| ECE | 0.178 | 0.164 |
| Sensitivity at 0.50 | 73.1% (65.3–79.0) | 75.4% (69.8–79.5) |
| Specificity at 0.50 | 33.4% (21.1–43.2) | 32.9% (22.8–38.9) |
| Hits detected / missed | 564 / 208 | 580 / 189 |
| Omissions detected / missed | 117 / 233 | 115 / 235 |
| Calibration-positive fifth percentile | 0.47457 | 0.45833 |
| Hits missed at that threshold | 20 of 772 | 35 of 769 |
| Omissions detected at that threshold | 14 of 350 | 27 of 350 |

Neither candidate met the full exploratory rule in the plan. The primary score was indistinguishable from the control that shifted predictions by half a recording (difference 0.0003, interval −0.049 to 0.050). The primary model had 1,096 of 1,122 estimates within 0.05 of 0.50. Threshold changes mainly trade one type of error for the other. The early model failed on the easier task. Its gain over the primary model on matched trials was 0.011 (−0.048 to 0.063).

[Later timing](DELAY.md) was explored after seeing the results. Three-fold out-of-fold linear predictions in 15 development people used 975 of 1,761 responses with sufficient clearance and 1,526 omissions. The within-person AUROCs were 0.482 before the target, 0.498 through +250 ms, 0.515 through +500 ms and 0.532 through +500 ms on posterior leads only. The paired change from 250 to 500 ms was 0.017 (−0.011 to 0.045). The folds shared training cases. Conditioning on future response time selects slow responders. No later candidate replaced the frozen models. There is no clinical transition or detection latency endpoint.

## What happened elsewhere?

### Coimbra, Portugal · 75 people · positive responses only

Ribeiro and Castelo-Branco's second simple auditory reaction-time run was new to this experiment. The same participants contributed their first runs to study 08. We applied the locked pre-target model without adjustment. Each qualifying target had a single matched response with compatible latency. We used the same eight leads, originally recorded at 500 Hz relative to a point between Cz and CPz. We cropped a second ending 64 ms before the cue and resampled only that segment with a reflected boundary at a ratio of 64/125. Of 3,750 targets, 3,722 had verified positive responses meeting the rules and passed signal screening. No negative examples were inferred.

The primary model missed 1,731 of 3,722 responses (46.5%) and at least one in all 75 participants. At the lower cut-off it missed 327 responses (8.8%) in 67 people. At 0.50, participants aged 19–30 (36 people) had a mean miss rate of 39.3%. Participants aged 52–70 (39 people) averaged 53.2%. The exploratory difference was 13.9 percentage points (5.7–21.8), with separate resampling within age groups. At the lower threshold the difference was 3.8 points (0.6–7.1). No adjustment for multiple comparisons. Task, site, equipment and preparation differ. There is no estimate of specificity, no causal attribution to age and no independent clinical validation.

### Granada, Spain · 32 people · separate fits

The [separate experiment](GRANADA.md) used Alameda and colleagues' published personalised central theta and occipital alpha powers, with the authors' behavioural table reconciled to the 1 kHz EEG event stream. We matched valid left or right presses including incorrect choices, retaining the earlier study 02 safeguards, motor exclusions and participant groups. We required consecutive eligible trials in the same block. Prior context reduces test coverage to 2,977 of 5,367 eligible trials in the same 8 test participants as study 02. Author selection uses information from the wider recording, including future trials. This is a retrospective association with material selection bias risk.

Current-trial regression won selection. Mean within-person AUROC was 0.682 (0.612–0.758), compared with 0.683 for two-trial regression and 0.678 for a temporal CNN. On rotating previous features within participants, those latter two estimates fell to 0.661 and 0.651. Adding history did not show a clear advantage over using the current trial alone. Pooled AUROC was 0.735, average precision 0.894, Brier loss 0.161 and ECE 0.056 for the selected model. It detected 2,265 of 2,280 presses (99.3%) but just 27 of 697 omissions (3.9%) at 0.50. Its separately derived fifth percentile was higher at 0.531 and detected 40 omissions while missing 24 presses. No waveform model was fitted to Granada. No comparison between these different endpoints justifies promoting one model across settings.

## Archive and safeguards

The archive contains two weight locks and eleven PyTorch state dictionaries with their ONNX projections. graphs/spec.json specifies float inputs, order, shapes, output columns, hashes, thresholds and observed errors. The primary graph takes N × 8 × 128 preprocessed samples. The spectral, time-average and spectrogram alternatives take N × 32, N × 256 and N × 8 × 13 × 7 respectively. The separate Granada graphs require N × 2 × 2 log powers ordered previous then current, theta then alpha. Columns are task omission and recorded response. Use read09.process and fit09.design for the fixed transformations. ONNX does not check source eligibility or supply a safety wrapper.

The 32,783 numerical checks reuse observations across candidates. The largest absolute PyTorch–ONNX output difference was below 6.31 × 10⁻⁸. Both decision points matched on every comparison. Repeating the fits on unchanged private inputs reproduced the saved weights and calibration. This tests the computation. It cannot establish clinical performance.

The clinical function returns abstention with no score, state or recommendation, including when blockade is reported as present, absent, uncertain, conflicting or stale. There is no validated out-of-distribution detector, awareness endpoint, burst-suppression endpoint, pharmacological testing or dose response in study 09. A live MindGuard depth score would answer a different question and requires a different montage. We did not compute a head-to-head comparison against it or alter any clinical safeguards. This study does not supersede previous failures.

The next useful test needs a simple repeated instruction with both verified responses and adjudicated omissions, a reliable response route, independently logged timing, and simultaneous EEG and direct EMG. For the priority safety question, preserve any new cohort with confirmed wakeful communication during neuromuscular block for a separate locked assessment. Count failures by person as well as by interval. A missing motor response under blockade must never become a label for unconsciousness.

See the [source and attribution register](sources.csv) for reuse terms, publications, file pins and limitations. The public research releases use coded data. We did not independently certify original anonymisation or link identities across sites. Derived summaries and models are for private retrospective research. No original EEG files, subject keys or individual predictions are included.
