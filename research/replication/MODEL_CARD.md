# MindGuard 07 · Research model card

27 December 2026 · Offline study of scored wake and chin activity · Always abstain clinically

## Decision

The previous EEG-only model missed more technician-scored W during low chin activity at both sites. The temporal model improved detection at the chosen cuts but also increased sleep errors and was less well calibrated in Boston. The extra weighting of low-chin examples showed no clear independent benefit. **No promotion, clinical deployment or change to the anaesthetic model.** Results concern polygraphic sleep scoring. They cannot establish responsiveness, unconsciousness, absence of awareness or a safe drug dose.

The primary anaesthetic safety endpoint remains unavailable. There were zero new eligible participants with independently demonstrated positive communication during verified systemic neuromuscular blockade. No BIS or other processed measure supplied labels. No restricted or identifiable clinical data were requested for this study. Neither the public study 06 comparator nor the study 07 classifiers are the published MindGuard clinical algorithm.

## Study populations and clocks

A total of 231 public sleep recordings were processed. Verify the sources and terms in sources.csv. Separate the 2018 Dutch release from the 2019 study 06 pilot at the same centre. The provider removed three faulty files in HMC 1.1. Retain the 151 corrected-release records. Use 70 for fitting, 20 for selection, 20 for calibration and 41 for internal assessment. This yielded 61,169, 17,316 and 17,191 clean labelled epochs in the three development groups. For external assessment, choose 80 keys by hash before segmentation from the 994 annotated Massachusetts General Hospital challenge training records, excluding the example used for format checks. The remaining 913 eligible keys were unused. No replacements, overlap of public keys within releases or duplicate selected EEG streams were found. Unknown return visits and aliases remain possible. The challenge test partition stayed closed.

| Assessment | Recordings | Complete epochs | Reference uncertain | Quality failed with label | Analysed W | Analysed sleep | Analysed hours |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| The Hague | 41 | 37,782 | 1 | 2,306 | 5,492 | 29,983 | 295.6 |
| Boston | 80 | 74,271 | 12,490 | 183 | 12,080 | 49,518 | 513.3 |

At HMC the native EEG and scored EDF clocks had to agree. At MGH the primary rule required one stage on every sample of each complete 30-second interval from sample zero. Exclude overlaps, mixed and unknown labels. Full-interval signal rejection was 6.10% and 0.47% respectively, including intervals without a usable reference. Chin activity was available for 5,029 and 11,982 quality-passing W epochs. A clinical request always produces abstention. Descriptive feature range warnings indicate more than 10% of descriptors beyond six fitting standard deviations. This is an exploratory shift check with no established clinical sensitivity.

## Primary replication

Freeze the unchanged study 06 wide-band model and its 0.5 threshold. Compare lower and upper quartiles of measured chin activity within W in each recording having at least 20 matched W epochs. The main estimate averages each recording's low-minus-high difference in missed W proportions. Pooled counts weight the longer W periods more. Confidence intervals resample whole recordings. Neither contrast establishes a causal role of EMG, especially as human sleep staging may itself use EMG.

| Cohort | Eligible nights | Pooled low misses | Pooled high misses | Mean excess misses, percentage points | 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| The Hague | 37 | 625/1,259 | 436/1,259 | +15.78 | +8.44 to +23.35 |
| Boston | 72 | 1,084/2,999 | 853/2,999 | +8.78 | +3.94 to +13.72 |

The external comparison met the planned replication criterion. Leaving one Boston recording out at a time gave +7.96 to +9.80 points. One night contributed at most 5.94% of the Boston low group. Restricting to W surrounded by two clean W epochs on either side gave +5.62 points (66 nights, +0.71 to +10.30). Rotating the chin sequence within W gave −0.60 points (−4.71 to +3.57). In N2 the difference in calls of sleep was +2.15 points (+1.20 to +3.13). These controls suggest sensitivity to stage and alignment. The narrower pilot model reversed the W association in Boston, with −7.77 points, so the result does not generalise to every EEG classifier.

## Models and analysis

Use native F4-M1 and O2-M1 at 256 Hz for HMC and 200 Hz for MGH. Separate bipolar chin measurements provide only a within-night rank of median 20 to below 45 Hz power. No EMG, demographics or reference labels enter inference. Quality checks cover flat, duplicate, clipped, extreme and incomplete signals. Require both EEG derivations. Use relative spectra only. No absolute voltage, suppression or derived depth output is available.

Each lead contributes mean and SD of relative power in five bands bounded by 0.5, 4, 8, 13, 16 and 30 Hz, plus mean normalised entropy and relative 95% edge across 15 two-second Hann spectra. Narrow features omit the final band and recompute within 0.5 to below 16 Hz. The main reference is a new logistic fit with equal recording and class weight. A weighted logistic model and a 2,417-parameter convolutional neural network triple the fitting contribution of low-chin W before restoring each class total within each recording. Input scaling uses the fit partition. The network sees the current and four preceding intervals with zero padding and validity bits. Gaps stop history. The selected epoch was 8 of 8. Selection low-chin W recall was 66.9% for the network versus 55.7% for weighted logistic regression. Select once before either assessment.

Use separate logistic calibration and a strict threshold above the 95th percentile of calibration sleep scores for each new model. These cuts target a common calibration operating point. The target is not guaranteed on new data. The 0.5 pilot rule is a distinct question. Report pooled sensitivity and specificity alongside recording-weighted low-chin W recall.

| Model and site | W sensitivity | Sleep specificity | W precision | Low-chin W recall | AUROC | AP | Brier | ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference · The Hague | 82.3% | 91.5% | 63.9% | 83.0% | .946 | .762 | .065 | .024 |
| Temporal · The Hague | 89.8% | 90.9% | 64.4% | 88.4% | .964 | .831 | .054 | .016 |
| Reference · Boston | 89.9% | 86.1% | 61.1% | 90.5% | .949 | .828 | .073 | .036 |
| Temporal · Boston | 94.1% | 84.1% | 59.1% | 94.0% | .956 | .831 | .077 | .060 |

The Boston low-chin W recall gain was +3.45 points (paired 95% interval +1.69 to +5.53). Overall W sensitivity increased 4.21 points. Sleep specificity fell 1.90 points. Relative to the logistic reference, the CNN recovered 679 W epochs and lost 171, while correcting 1,177 sleep errors and creating 2,120 others. The net change was 508 more W detections and 943 additional sleep epochs called W. The CNN had a −0.43 point low-minus-high W miss difference (−2.89 to +1.86). No equivalence claim follows. Across the three Boston age bands 18–39, 40–64 and 65+, W sensitivity was 98.7%, 94.8% and 92.4%, with 14, 42 and 24 recordings. Sleep specificity was 89.1%, 82.8% and 83.1%. Differences are descriptive. HMC provides aggregated demographics only.

A second CNN reproduced the original training weights exactly before the controlled comparison. Removing extra chin weighting and otherwise repeating model development changed little. Weighted minus ordinary CNN low-chin recall was +0.13 points (−0.54 to +0.86). With all preceding EEG masked at the same cut, specificity fell 8.29 points while sensitivity increased 2.84 points. This history check creates an artificial input shift. It is not an EMG intervention.

## Why the candidate remains experimental

The planned comparison met its point limits, including a maximum specificity loss of two percentage points. Two secondary checks limit interpretation.

1. The recording-paired 95% interval for the specificity change spans −3.54 to −0.41 points. At false-positive rates from 0 to 10%, the normalised partial ROC advantage for low-chin W was +1.88 points (−1.17 to +4.80). An advantage at comparable error rates remains uncertain.
2. No Boston transition satisfied the strict adjacent known sleep-to-W timing definition, so the primary latency is unavailable. A post hoc check allowing only a single 5 ms disagreement at the first or last sample recovered 10,368 stage labels, leaving 2,122 uncertain. The pilot contrast persisted at +9.60 points (75 recordings, +4.91 to +14.30). The CNN specificity loss reached 2.05 points, crossing the limit. Of 1,044 newly evaluable sustained W runs, 953 were flagged by 30 seconds and 996 by 60 seconds, with 34 missed. These are exploratory timings from the scored stage boundary. Under the strict HMC rule 434/536 runs were detected by 60 seconds and 47 were missed. No clinical response time can be inferred.

## Separate EEG event study and engineering

The known 24 NMT-Events assessment files yielded 249 of 1,473 clean marked windows under the previous 5% review budget. Combined ranking reduced this to 229 and spaced ranking to 212. Sparse-lead hits fell from 5/13 to 4/13 and 2/13. All three reached 5/6 people meeting the rare-event definition. Keep the original research ranking. No independent validation of that ranking is claimed.

All seven ONNX projections were checked on 109,396 quality-passing intervals each, including those without a usable stage reference. The largest native, PyTorch or ONNX absolute difference was below 4.67 × 10⁻⁷. No tested threshold decisions changed. ONNX graphs take verified descriptors only. See graphs/spec.json for types, shapes, feature order and cut semantics. The temporal inputs are pre-scaled, clipped and masked. Other graphs implement scaling internally. No QC, safety layer or brain-age component is embedded. Follow-up priorities are independent response-marked data during confirmed blockade, independent behavioural labels during low chin activity and specificity-preserving calibration on new development data. Do not retune on these assessment recordings.
