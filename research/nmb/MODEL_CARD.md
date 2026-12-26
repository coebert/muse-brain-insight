# MindGuard nmb-01 · research model card

26 December 2026 · Retrospective development · **No clinical release**

## The result that matters most

**The new models have zero eligible native recordings of independently confirmed awake paralysis. The error rate, specificity and time to detection under blockade are unknown.** No online score is available, even when a record describes absence of blockade. Universal abstention establishes a software behaviour only.

[Schuller et al.](https://pubmed.ncbi.nlm.nih.gov/26174308/) reported communication through an isolated forearm in ten awake volunteers given suxamethonium and rocuronium. BIS fell as low as 44 and 47 on the two systems. An EEG index cannot serve as the reference for this question.

[Halder et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC13612226/) provide six historical volunteers and a different comparator. The original study used cisatracurium, isolated-forearm access for a limited period, EMG and train-of-four. Communication could no longer be verified after cuff deflation. The subsequent propofol condition describes the protocol. The investigators report a reversal deviation in P5. No authorised native time series with a matched response log was obtained. Figure S3 does not establish time-aligned response for every sample.

We extracted 18 frontal log-alpha medians from that figure and used participant-held-out logistic fits. Each fit scales only on its training volunteers. Personalisation uses a pre-block measurement from the held-out person as a reference. There is no independent test of that person's baseline in the personalised fit.

| Historical comparator | Awake under block above 0.5 | Error in figure | Propofol protocol above 0.5 |
|---|---:|---|---:|
| Absolute alpha | 1/6 | P4 | 5/6 |
| Change from own baseline | 1/6 | P0 | 6/6 |

Omitting awake paralysis from fitting still gave 1/6 for each. Excluding P5 from all folds gave 1/5 for both approaches. The illustrative exact 95% interval for 1/6 is 0.42%–64.1%. The six fits overlap and the figure was already used in project development. This is neither an independent rate estimate nor a test of the new networks. The complete challenge remains open.

## What the models estimate

The retrospective question is which recorded study event an eight-second pre-marker EEG resembles. The input ends six seconds before the study key. The probed event occurs later than the EEG, and button timing can vary. The result cannot be interpreted as a current brain state or an individual's probability of awareness.

- **Transition** predicts a documented loss key after repeated failure to squeeze versus a return key after repeated adequate response. Drug exposure must precede the crop. This is an association with test behaviour. Paralysis, impaired motor access, timing and artefact can all invalidate interpretation.
- **MOAA/S** distinguishes the recorded low-response bin 1 (0/1 pooled) from high-response bin 5 (5/6 pooled). Other scores are excluded, as are observations within 15 seconds of a transition. Some high-response observations precede a recorded dose. This deliberately easier extremes task cannot establish a sedation continuum.

The underlying [Garbe et al. DOSE-I v2 release](https://doi.org/10.5281/zenodo.22145442) describes propofol endoscopies at one centre. The [technical report](https://doi.org/10.48550/arXiv.2607.02570) describes the command sequence, grouping and device. Block status was not verified for this analysis. Neither an EEG index nor lack of EMG supplied a target.

## Internal test

171 study IDs were partitioned before generating windows. 80 assigned to fitting, 18 to model choice, 18 to calibration, 30 to internal test and 25 to an unopened same-source waveform reserve. Two test IDs had no usable observations for each endpoint. Counts below describe eligible events. Multiple events can belong to one person.

| Measure | Loss versus return · spectrogram CNN | MOAA/S 1 versus 5 · waveform CNN |
|---|---:|---:|
| Fit windows / contributing IDs | 375 / 75 | 1,241 / 75 |
| Choice windows / IDs | 60 / 16 | 230 / 16 |
| Calibration windows / IDs | 87 / 17 | 274 / 17 |
| Test events used / marked | 128 / 178 | 662 / 1,026 |
| Positive / negative | 70 / 58 | 595 / 67 |
| AUROC | 0.629 (0.522–0.737) | 0.853 (0.752–0.932) |
| Average precision | 0.662 (0.571–0.794) | 0.969 (0.933–0.990) |
| Sensitivity | 71.4% (60.9–81.5) | 92.6% (90.8–95.5) |
| Specificity | 51.7% (40.9–63.6) | 67.2% (50.9–79.5) |
| Precision | 64.1% (56.3–72.9) | 96.2% (92.8–98.0) |
| Brier score | 0.237 (0.215–0.256) | 0.078 (0.063–0.094) |
| Expected calibration error | 0.033 (0.022–0.136) | 0.098 (0.049–0.130) |
| TN / FP / FN / TP | 30 / 28 / 20 / 50 | 45 / 22 / 44 / 551 |
| People with ≥1 false positive / with negative-class evidence | 16/24 (44.7%–84.4%) | 15/21 (47.8%–88.7%) |
| Offline uncertainty screen abstained | 111/128 (86.7%) | 107/662 (16.2%) |
| Retained TN / FP / FN / TP | 5 / 3 / 2 / 7 | 33 / 18 / 15 / 489 |
| Ordinary interface abstention | 100% | 100% |

Threshold 0.5. Positive means the lower-response label. The unscreened transition model put **28 of 58 documented returns** on the loss side. Even the offline uncertainty screen leaves three such errors among eight retained returns. On the secondary task 89.9% of observations are positive, so high average precision alone says little. Among 31 observations in the 0.2–0.4 probability bin, mean predicted probability was 0.330 versus observed frequency 0.774. Calibration is inadequate for clinical interpretation.

Intervals use 1,000 whole-ID percentile resamples of fixed predictions, except the per-person error proportions which use exact binomial intervals. Predictions within an ID are clustered. Uncertainty from refitting, model selection and dataset shift is outside these intervals. ECE uses five equal-width bins. The 22 overlapping successive MOAA/S windows remain within IDs. Event metrics weight frequently assessed people more. Mean within-person AUROC among IDs with both classes was 0.663 (23 IDs) and 0.860 (21 IDs).

### Model choice and comparison

| Method | Transition choice AUROC | Transition test AUROC / AP | MOAA/S choice AUROC | MOAA/S test AUROC / AP |
|---|---:|---:|---:|---:|
| Log alpha/delta | .547 | .537 / .633 | .555 | .738 / .949 |
| Two log ratios | .544 | .624 / .667 | .560 | .757 / .949 |
| Six-feature logistic | .577 | .644 / .684 | .646 | .704 / .947 |
| 1D waveform CNN | .659 | .664 / .677 | .932 | .853 / .969 |
| 2D spectrogram CNN | .674 | .629 / .662 | .850 | .849 / .970 |
| Refit broadband comparator | .636 | .678 / .719 | .921 | .809 / .973 |
| COEBIS-2, short-crop rank | — | .596 / .655 | — | .706 / .943 |
| Prior frontal coefficients, short-crop rank | — | .465 / .533 | — | .587 / .901 |

AP denotes average precision. Single-ratio and broadband methods were comparators. The eligibility list and 0.01 tie rule are in [protocol.json](protocol.json). The frozen spectrogram model trailed both the broadband refit and waveform CNN on the transition test. The original selection was retained. Paired AUROC differences versus COEBIS-2 were +0.033 (95% interval −0.100 to +0.164) and +0.147 (−0.015 to +0.302). Neither establishes superiority. The existing estimator was evaluated with limited history outside its fitted montage. See [the audit](AUDIT.md).

### Shift, artefacts and timing

- On 112 matched transition windows, AUROC rose from 0.595 to 0.737 when the excluded six seconds were restored by moving the eight-second crop closer to the marker. This could include muscle or response-related information. The original guarded window remains frozen.
- Removing 30–42 Hz changed zero selected decisions in 128 and 661 usable matched perturbations. One further MOAA/S crop failed quality. The broadband refit changed 2 and 21. Adding a 35 Hz tone changed zero selected decisions versus 49 and 525 for the refit. Muscle signal extends beyond this proxy and signal transformations are not pharmacological paralysis. The score versus proxy Spearman correlations were 0.010 and −0.253.
- Swapping channels changed 4/128 and 65/662 classifications. All injected spikes and flat channels were rejected. No accepted reference window triggered the burst-suppression candidate. There were no adjudicated suppression labels. Clinical sensitivity cannot be estimated.
- In age bands under 50, 50–64 and 65+, transition AUROCs were 0.528, 0.600 and 0.726, and MOAA/S AUROCs were 0.724, 0.880 and 0.884. The bands contained 3, 16 and 9 contributing IDs. Mirrored versus standard leads gave 0.701 versus 0.612 and 0.964 versus 0.830 (5 versus 23 IDs). These tiny, confounded subgroups support no causal conclusion or subgroup threshold.
- In a previously studied [Oslo protocol](https://doi.org/10.18112/openneuro.ds005620.v1.0.0), ranking **reversed** on frontal pairs (AUROC 0.170, 17 pairs). The transition model crossed 0.5 for 14/17 awake eyes-closed and 5/17 eyes-open baselines. Posterior ranking was 0.730 on 14 pairs, with 4/17 and 12/18 awake baselines crossing 0.5. These are off-target comparisons of protocol conditions. No montage was selected from this result.
- An exploratory alignment analysis required two consecutive non-overlapping post-marker windows in the expected direction, stopping at 56 seconds, the next transition or end of coverage. 23/58 returns and 52/70 losses aligned, with 35 and 18 censored. Conditional medians were both 16 seconds, the shortest possible time. Among 28 previously discordant returns only 10 aligned (median 20 seconds). A pre-key classifier applied after a key is off-target. Time to detect awareness or a verified change under stable blockade remains unmeasured.

## Outputs and limits

The selected graphs use float32 preprocessed input named preprocessed_eeg, shape [N,2,29,12] for transition-spec or [N,2,1000] for moaas-wave. Output study_event_probability has shape [N]. Both architectures were exported for both tasks at opset 17. The fit and calibration are embedded. Filtering, signal quality, identity checks, drug context, outlier tests and abstention are outside the graph. The raw graph must never be called as a monitor. Each local .io.json records version, preprocessing, checksums, endpoint, dimensions and parity.

All four ONNX files passed on the Mac across batches of 1, 7 and the full held-out set. Maximum absolute difference was 5.96 × 10⁻⁷ against a tolerance of 10⁻⁵. PyTorch checkpoint reloads were also checked. This establishes numerical consistency only.

No awake-blockade performance, general anaesthesia performance, cross-agent reliability, awareness sensitivity, paediatric use, live headband compatibility or dose guidance has been established. Independent validation, information governance, human factors, safety review and assessment under the applicable [MHRA framework](https://www.gov.uk/government/publications/software-and-artificial-intelligence-ai-as-a-medical-device/software-and-artificial-intelligence-ai-as-a-medical-device) remain outstanding. No deployment or change of intended purpose is authorised.
