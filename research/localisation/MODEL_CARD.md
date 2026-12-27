# MindGuard 05 · Results and limits

**Research only, 27 December 2026. Clinical output remains abstention.** These offline experiments rank annotation patterns, compare lead tags and recognise task cues. They cannot confirm a seizure, exclude abnormality, infer consciousness, establish freedom from awareness or guide drug administration. No new public recording qualified for the primary awake-paralysis analysis. The false-reassurance rate remains unknown. Six previously discussed figure summaries concerned another comparator.

## Decision

Keep the prior models and all clinical safeguards unchanged. The new timing models are useful for retrospective review experiments. Their missed marks and review burden rule out clinical or automatic screening. The electrode, eye and movement models are also research only. Treat unknown, conflicting, absent or stale information as insufficient for any reassurance. No result here should override the existing blockade checks. The code has no clinical application import or treatment interface.

## What the timing results measure

The targets were supplied terms for spike, polyspike, sharp and related spike-wave patterns, or explicit delta waves. Study 04 found mismatched header and CSV clocks across the annotation files. We retained the author-style relative origin hypothesis and bounded ambiguous decimal fields. A positive required at least 500 ms overlap under the allowed interpretations. Uncertain overlaps, other terms and conflicts were excluded. No individual discharge count, exact onset, time-to-detection or latency is supported. The two-second grid is nonoverlapping. Entire-record centring requires future samples. Unmarked time is an imperfect comparator.

All 89 NMT development recordings and 24 reused assessment recordings passed the file gate. The latter supplied 15,845 candidate epochs, of which 15,386 passed quality. Twenty had eligible marks before quality screening. Of 1,561 marked windows, 88 failed quality. The matched any-mark assessment had 13,710 windows including 1,473 positives. The archived boosted model reproduced study 04 exactly at 0.5. The new models were frozen before assessment retrieval. The earlier project had already seen these groups and outcomes. This is an internal comparison.

| Endpoint | Mixed participants | Previous / new mean within-person AP | Paired AP change, 95% interval | Mean within-person AUROC | Pooled AUROC / AP |
| --- | ---: | ---: | ---: | ---: | ---: |
| Any eligible mark | 16 | 0.401 / 0.569 | +0.167 (0.082 to 0.276) | 0.832 | 0.868 / 0.409 |
| Spike or sharp family | 12 | 0.297 / 0.550 | +0.252 (0.123 to 0.395) | 0.870 | 0.890 / 0.353 |
| Delta family | 9 | 0.455 / 0.513 | +0.057 (−0.006 to 0.122) | 0.905 | 0.929 / 0.386 |

AP is average precision. Compare the same eligible times for each contrast. Study 04 supplies a generic mark score for all three contrasts. No separate spike or delta detector existed for this comparison. Family-specific comparisons change both target and features. Mean within-person values exclude single-class records. Pooled values include those records and weight long files more heavily. Paired intervals use 2,000 participant bootstrap draws. The archive includes 1,000-draw participant intervals for pooled AUROC, sensitivity, specificity and Brier score. Small groups, model selection and prior access limit inference. Intervals describe a fixed model and these samples. No multiple-testing adjustment.

| Review rule | Cut | Sensitivity | Specificity against unmarked time | Precision | Marked windows found | Unmarked flags |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 04 any mark | 0.4115 | 15.8% | 96.5% | 34.8% | 232 / 1,473 | 434 |
| 05 any mark | 0.3216 | 32.4% | 94.4% | 41.2% | 477 / 1,473 | 681 |
| 05 spike or sharp | 0.2293 | 48.4% | 94.2% | 38.3% | 441 / 912 | 709 |
| 05 delta | 0.1812 | 50.4% | 95.9% | 35.8% | 283 / 561 | 507 |

Each review cut used the 95th percentile of unmarked calibration scores with equal participant weight. The any-mark rule missed 996 windows. At the separate 0.5 cut, study 05 found 192 marked windows and flagged 104 unmarked windows, versus 72 and 65 for study 04. Brier score improved from 0.0803 to 0.0770 and ten-bin calibration error from 0.0425 to 0.0261. This calibration cannot be transferred to other populations. The any-mark rule captured at least one qualifying window for 417 of 1,210 usable annotation rows. A total of 1,636 matching rows on contributing files yielded 1,266 aligned rows before filtering. A single review decision can cover several rows.

Ranking the highest 5% of eligible windows per person recovered a mean 37.5% of marked windows versus 28.5% previously. The separate annotation-row budget in results.json uses all clean time, even where references are unknown. Half-rotating labels within the eligible sequences retained pooled AUROC 0.712. The median mean within-person AUROC across 500 random rotations was 0.498. This suggests persistent between-record shortcuts. The rotation control preserves label counts in eligible order, without preserving elapsed time over gaps. An exploratory warning for scores within 0.05 of the review cut or extreme features left 860 marked windows missed without a warning. Confidence cannot establish safety.

## Performance on previously unused normal recordings

Forty-five of 48 additional same-source controls passed the 200 Hz gate, yielding 27,249 clean windows. The new any-mark model flagged at least one window in 44 of 45 at its review cut, versus 10 of 45 previously. Mean flagged time rose from 1.68% to 3.11% per recording. At 0.5 the corresponding numbers of flagged files were 28 and five. Recording-level designations cannot certify individual negative windows. This sample tests burden only. The previous and new cut points used abnormal-file unmarked time, creating spectrum and calibration risks.

The two 100 Hz exclusions each had 19 documented channels. A separate sensitivity check resampled them without changing the frozen 200 Hz analysis. Of 1,636 passing windows, 334 crossed the new any-mark cut. Different people, filtering and interpolation limit causal conclusions. One further file lacked enough good windows. No cases were replaced. The other 801 eligible normal records were left unused in this programme step.

## Spatial findings

Only 13 windows from three assessment participants had unambiguous sparse tags. The model placed the top lead inside the marked set three times and a top-three lead inside six times. Only two passed both the any-mark review and top-lead checks. Of nine strictly unilateral tags, seven matched the predicted side, all delta. Both sparse spike-family windows came from one participant and missed the lead and side. Treat these as insufficient evidence.

Tag extent compares one to four leads against all 19. For delta, there were 11 sparse and 493 all-lead windows across nine participants, with only one participant contributing both. Pooled AUROC was 0.568. Lead-set extent cannot establish focal or generalised pathology. The family-specific simple ranking rule uses the known annotated family. The combined ranking experiment therefore compares against a reference-informed rule.

Because the sparse assessment was so small, we also refitted the ranking rule leaving out one development participant at a time. Of 21 people with 716 sparse windows, the mean top-lead hit rate was 49.0% versus 40.3% for the simple rule. The paired difference spanned −12.6 to +30.2 percentage points. This post hoc test did not change the frozen weights. Only 11 people contributed sparse spike-family data and ten contributed sparse delta.

## General EEG and movement

- **Movement.** A logistic flag trained on two DSI frontal leads used 16 people for fitting and four for calibration. In ten held-out participants, 149 of 184 clench-cue windows and 0 of 368 matched rest windows crossed 0.5. With the same weights in nine Muse 2 participants the counts were 115 of 165 and 64 of 330. Pooled AUROC fell from 0.979 to 0.834. Blink cues also changed the DSI score (AUROC 0.951), despite only 16 of 187 crossing the clench cut. Cue timing and other movement can contribute.
- **Matched sessions.** For nine people with both systems and 453 quality-matched windows per system, mean per-person resting flags increased by 19.7 percentage points on Muse (95% interval 5.5 to 40.0). Matching is by trial number and condition across sessions. Removing frequencies from 30 Hz upward in individual epochs reduced the average clench flag rate from 81.2% to 51.4% on DSI and 68.9% to 28.2% on Muse. Filtering changes neural content too. This is a sensitivity analysis with no direct EMG reference. It cannot simulate neuromuscular blockade. The 19-lead NMT model was never run on Muse. DSI clench cues raised mean sharp review flags by 1.8 percentage points (interval 0 to 5.0).
- **Eyes.** Of 48 LEMON participants, 24 were used for a separate relative-feature fit, eight for calibration and 16 for testing, balanced by age stratum. Two younger participants failed the whole-file gate. In the remaining six younger and eight older adults, pooled AUROC by age was 0.953 and 0.843. Eyes-open errors were 19/120 and 58/160. These are repeated two-second observations and provide weak evidence about age. Age was used for sampling and evaluation only.
- **Transfer.** Applying the untouched EEGMMIDB study 03 eye model to the same LEMON test roster gave 31 usable runs of 32. Its different four-lead gate accepted 155 of 160 eight-second windows. All 15 complete pairs ordered correctly. The fixed cut classified 23 of 31 runs correctly and mislabelled seven of 15 eyes-open runs as closed. AUROC was 0.946 (95% interval 0.883 to 1.000) and calibration error 0.213. The prior graph remained fixed across datasets. This is a cross-dataset eye-condition experiment only. Scores with different windows, eligibility and units are not directly comparable.

## Primary question and next experiment

No new eligible command-response plus confirmed effective-block EEG was obtained. A public copy of the paper does not confer participant data access. The Halder study requires author access and institutional and ethical approvals. The Schuller monitor results cannot serve as training targets. Keep the separate [awake-paralysis protocol](../nmb/RESULTS_02.md) and anaesthesia reserves sealed. No synthetic EEG, eye instruction, movement cue or normal label entered a consciousness endpoint.

For a further public-data experiment, lock a record-level review budget on separate development normals. Measure how many files are flagged and how many potentially useful intervals are missed on disjoint records. Retain an untouched negative reserve. More independent recordings with adjudicated electrode tags and verifiable clocks are needed before any localisation claim. The 48 new controls, movement groups and LEMON subset are now used. No new software in this study is intended for patient care.
