# MindGuard 08 · What sleep classifiers miss

27 December 2026 · Retrospective EEG research · Always abstain clinically

## Decision and safety

**Keep every model offline.** The temporal CNN ranked low-chin wake better than logistic regression in the Boston study, but failed the prespecified specificity requirement. In a separate behavioural challenge it labelled nearly half of response-positive intervals as sleep. A numerical warning failed to detect those mismatches.

The primary safety outcome remains **unavailable**. Zero new participants had verified systemic neuromuscular block, simultaneously documented positive communication and authorised aligned raw EEG. No error rate or confidence interval under awake paralysis can be calculated. Published observations, including earlier summaries from six volunteers, are excluded from training and all denominators here. Halder et al. require a request plus approvals. See sources.csv. Neither quiet chin activity nor keypresses establish a level of consciousness. No BIS or processed EEG index supplies any target. No medication, dose, movement or drug-response inference is supported.

Clinical results are always withheld, including with stale, conflicting, unknown or apparently reassuring context. The graphs bypass these controls and are for numerical reproduction only. The task here is binary human sleep scoring. The baseline is the prior research logistic model. There is no comparable published MindGuard anaesthetic output for this task. No claim of superiority over the app or any clinical monitor is made.

## A behavioural failure outside sleep scoring

The University of Coimbra data comprise 36 younger adults aged 19–30 and 39 older adults aged 52–70. All 75 first simple reaction-time runs had a verified file hash, consistent go and keypress event samples in EEGLAB and BIDS, and a usable two-lead montage. These event representations share a source clock. Their agreement cannot establish the absolute timing of sound playback independently. We found 3,731 single, qualifying responses to 3,750 targets, with 3,664 pairs falling in the same complete 30 s block. Total presses were 3,778. No negative label is assigned to an omission. Second runs and other tasks stayed unopened.

Of 1,218 full blocks, 1,215 passed signal checks. Of 1,213 blocks with at least one qualifying pair, 1,211 passed. Each block contributes once per analysis. The table reports sleep calls during positive responses, people with at least one such call, and the mean participant rate with 95% participant bootstrap intervals. All four Boston settings were locked before this challenge.

| Model and calibration | Sleep calls / 1,211 | People / 75 | Mean rate | 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Temporal CNN, Boston | 596 | 60 | 49.38% | 40.26–58.57% |
| Temporal CNN, Dutch | 250 | 27 | 20.79% | 13.48–28.54% |
| Logistic regression, Boston | 518 | 56 | 42.92% | 34.41–51.63% |
| Ordinary CNN, Boston | 571 | 57 | 47.35% | 38.09–56.63% |
| Combined, Boston | 536 | 54 | 44.43% | 35.21–53.80% |

For the Boston temporal model, 28/36 younger and 32/39 older people had discordant calls. Their mean rates were 49.86% and 48.93%. The pooled rate was 596/1,211 (49.22%). The fraction of people affected was 80% (70.67–89.33%). At least two adjacent windows were discordant in 49 people. The longest run had 17 blocks. Even with at least two responses required per block, there were 591 calls in 1,201 blocks. For windows ending 100 ms before the target, 330/1,008 were called sleep (48/75 people). This last analysis resets history and changes alignment. Earlier trials can occur within each window. None of these results document continuous wakefulness or paralysis.

**Processing amendment.** The first implementation created edge transients. See PADDING.md. It admitted only 1/1,213 positive blocks. Repeating that implementation reproduced the same quality masks and event counts. After subtracting each block's DC offset and reflecting its boundaries, the original quality thresholds admitted 1,211. Linear extension retained the same 1,211 with zero changes in the temporal decision. The corrected test is exploratory. The native Boston analysis was unchanged.

**Warning failure.** The original feature rule flagged none of the 596 sleep calls. Of these, 209 in 25 participants had a W score ≤0.10. A post hoc shrinkage covariance check fitted to 30 Boston calibration nights and thresholded on the other 30 flagged 108 response-positive blocks. Only 20 were discordant. This left 576 mismatches across 58 participants, including 202 with W score ≤0.10. In Boston it flagged 4,304/110,005 clean blocks, including 1,886 correct wake detections. Neither strategy qualifies a recording for use. The largest mean feature shifts included higher occipital relative spectral edge and lower variability of relative occipital delta in the auditory task. Setting, instrumentation, participant and scoring differences are confounded.

## Boston assessment at fixed operating points

From the 994 public annotated Massachusetts General Hospital training keys, exclude the study 07 sample of 80 and one format example. Before segmentation select 20 calibration and 40 assessment nights per age band, leaving 733 unaccessed here. Only public release identifiers and within-study signal digests are available for overlap checks. Repeated visits under distinct codes cannot be excluded. Study 07 findings were known, so this is a new same-site assessment. The challenge test partition stayed closed.

Fit monotone maps and sleep quantile thresholds on 46,483 labelled, clean epochs (6,715 W) from the 60 calibration nights. Never refit the underlying Dutch networks. The pooled calibration target is at most 5% sleep false positives. This does not force identical specificity on assessment. The primary ranking measure compares sensitivity integrated from 0 to 10% sleep false positives within each eligible night, normalised by 0.10. It uses low-chin W and all clean scored sleep. Report changes relative to the reference in percentage points.

| Strict rule | Wake sensitivity | Sleep specificity | W precision | AUROC | W average precision | Brier | ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistic reference | 69.65% | 95.70% | 75.12% | .9515 | .7935 | .0624 | .0227 |
| Temporal CNN | 74.48% | 95.35% | 74.90% | .9612 | .8066 | .0572 | .0149 |
| Ordinary CNN | 76.47% | 95.29% | 75.17% | .9629 | .8154 | .0556 | .0138 |
| Combined | 74.98% | 95.60% | 76.03% | .9628 | .8237 | .0556 | .0164 |

All 120 nights were retained. Among 110,530 complete epochs, 17,633 had uncertain reference stages. EEG quality withheld 525 epochs (0.475%), of which 278 had labels. Analysis used 92,619 epochs (771.8 h), including 14,546 W and 78,073 sleep. Of all clean blocks, 328 had extreme features. The temporal model missed 3,712 W and incorrectly called 3,630 sleep epochs W. Sensitivity including quality failures was 73.85%. The original Dutch threshold and calibration had 92.99% wake sensitivity, 87.21% sleep specificity and ECE .0526. The change in operating point therefore has a large cost in missed wake.

| Temporal CNN minus logistic | Strict, 109 nights for low chin | Edge rule, 114 nights for low chin |
| --- | ---: | ---: |
| Normalised partial ROC | +2.69 (+0.30 to +5.08) | +3.26 (+1.22 to +5.30) |
| Mean low-chin sensitivity | +3.07 (+0.14 to +6.14) | +1.84 (−1.17 to +4.87) |
| Pooled specificity, all 120 | −0.35 (−1.98 to +0.95) | −0.05 (−1.63 to +1.25) |

The strict rule used 32, 38 and 39 matched nights across ascending age bands. Low-chin sensitivity increased from 67.81% to 70.89%. Of 3,624 low-chin W blocks, 380 were gained and 216 lost. The specificity lower bound needed to exceed −1 point in both analyses. It failed twice. The secondary combination passed those engineering checks with a strict low-chin gain of 3.21 points (1.57 to 4.94), but its specificity lower bound was marginal at −0.965 points. The plan forbids substituting it for the primary model. Further independent confirmation is required.

The strict stage rule left no eligible sleep-to-W transitions. Allowing one inconsistent sample at either edge recovered 14,499 stage labels. Of 1,252 sustained W runs, the Boston temporal model detected 709 within 30 s and 929 within 60 s and missed 208 entirely. The Dutch setting missed 37. These delays use sleep scoring boundaries and include the 30 s observation time.

The planned Dutch age comparison showed mean wake sensitivity of 89.9%, 94.4% and 87.7% among 33, 38 and 39 nights with ≥20 clean W epochs. The 65+ minus 18–39 difference was −2.18 points (−10.28 to +6.32). At the Boston setting the difference was −5.15 (−17.22 to +6.78). Neither excludes substantial differences. Ages were used for sampling and audit only. Age-balanced selection affects prevalence and calibration.

Masking history at the same cut reduced mean discordant sleep calls on response-positive blocks by 17.26 points (11.97–22.61). It also reduced missed low-chin W in Boston by 6.51 points (4.74–8.40), with a loss of 1.90 specificity points (0.98–2.72). Resetting history changes the input distribution. This experiment cannot establish EMG causality.

## Signal path, uncertainty and reproducibility

- PSG inputs are native F4-M1 and O2-M1 at 200 Hz. Measure chin separately as the within-night rank of median 20 to below 45 Hz spectral power, comparing within-W quartiles with ≥20 eligible W blocks and distinct quartile boundaries. Chin, age, stage, task, response and site are absent from the prediction inputs. PSG technicians may have used muscle activity in their scoring.
- The auditory data have 500 Hz Neuroscan EEG referenced between Cz and CPz. Subtract recorded M1 from F4 and O2, check all three physical inputs and resample separately inside each window by 2/5. No chin lead was fabricated. Native analogue bandwidth and clipping limits on floating-point streams remain uncertain.
- Reject non-finite, flat, repeated, duplicated or highly spiky signal using the study 07 checks. Reject digital rails where available. Within each 30 s block, centre and standardise 15 non-overlapping 2 s segments per lead. Compute Hann spectral fractions from 0.5 to below 30 Hz with edges 4, 8, 13 and 16 Hz. For each lead use their means and standard deviations, mean normalised entropy and relative 95% spectral edge. No calibrated amplitude or burst-suppression claim.
- The reference uses 24 descriptors. Each 2,417-parameter CNN uses five causal steps of 24 clipped, standardised features plus a validity bit. Gaps reset history. The original primary training weighted low-chin W. An otherwise comparable ordinary CNN serves as a control. The blend averages original calibrated reference and primary logits before Boston recalibration. W requires strict exceedance of the model-specific threshold. ECE uses ten equal-width bins.
- Intervals are two-sided percentile intervals. Primary paired contrasts resample nights within age bands 5,000 times. Marginal sensitivity, specificity and precision use 2,000 unstratified whole-night draws. Age trends and AUROC use 5,000 stratified draws. Coimbra rates use 5,000 whole-participant draws. No multiplicity adjustment. Results cannot be extrapolated to general anaesthesia, sedation, other montages or other hospitals.
- Each numerical projection was tested on 112,228 inputs (110,005 Boston, 1,215 complete Coimbra blocks and 1,008 pre-target blocks). The last two sets overlap in time and are used separately. Maximum absolute discrepancy across native, PyTorch and ONNX outputs was below 3.35 × 10⁻⁷. No tested ONNX decision differed from native at the Boston cut or 0.5. See graphs/spec.json for shapes, precision, feature order and thresholds. ONNX is for repeatable research calculations only.
