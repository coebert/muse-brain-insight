# MindGuard 06 · Research model card

27 December 2026 · Retrospective development only · Clinical output always abstains

## Decision

Reject the recording filter. It reduced workload by discarding most of the marked activity that the preceding model had found. The temporal model remains an exploratory ranking tool. The two sleep models, the training penalty and movement classifiers are separate experiments. None can establish wakefulness under paralysis, absence of awareness, loss of responsiveness, a neurological diagnosis or a safe dose.

**New eligible awake-paralysis participants = 0.** The primary clinical safety error rate, confidence interval and detection latency remain unestimable here. No published score, absence of movement, sleep stage, task cue or low chin activity was used as a consciousness label. No DOSE-I or restricted study was opened. The operational MindGuard algorithm and the brain-age work are unchanged. The study 05 reference below is the earlier offline EEG research model.

## Measured muscle activity and scored wake

PSG-IPA 1.0.0 provides 20 de-identified recordings. The ten fitting and five calibration files had pre-filled clinical stages, checked for consistency in two files per recording. Those duplicates count only once. On five distinct assessment files at least 9 of 12 unassisted scorers had to agree on the exact stage. This difference in reference construction may affect calibration. Recording keys are the available grouping unit. Hidden repeated individuals cannot be ruled out.

Of 5,126 possible 30-second epochs, 891 lacked an agreed reference and 178 more failed EEG quality. There were 1,001 W and 3,056 sleep epochs. Of these 4,057 epochs, 3,362 had usable simultaneous chin activity. Inference used only relative F4-M1 and O2-M1 EEG descriptors at 256 Hz. Each model used means and variation of spectral fractions over fifteen two-second intervals plus entropy and relative spectral edge. Separate logistic calibration was fitted on the calibration records. The exploratory penalty used within-stage differences in chin activity during training only.

| EEG model at 0.5 | W called sleep | W sensitivity | Sleep specificity | AUROC | Low / high chin W misses |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.5 to below 16 Hz | 714/1,001 | 28.7% | 99.6% | 0.937 | 129/187 and 102/187 |
| 0.5 to below 30 Hz | 377/1,001 | 62.3% | 99.8% | 0.980 | 88/187 and 32/187 |
| Up to 30 Hz with penalty | 570/1,001 | 43.1% | 99.6% | 0.926 | 122/187 and 88/187 |

Among 742 matched W epochs in three nights with at least 20 each, compare the bottom and top quartiles of concurrent 20–45 Hz chin activity within night. Wide-band misses were 47.1% and 17.1%. One night supplied 145 of 187 observations per quartile. The equal-night mean difference in estimated W score was −0.253. Leaving each night out in turn gave means from −0.366 to −0.099. The corresponding W detection rate differences ranged from −51.8 to −14.7 percentage points. Rotating the chin sequence by half its length within W yielded a score difference of −0.004. The mean difference within N2 was −0.009. Small numbers, serial correlation, wake transitions and the role of EMG in scoring all limit interpretation. These checks cannot establish causation.

The exploratory penalty narrowed the average low-to-high score gap to −0.191 while losing 193 additional W epochs overall. A separate calibration rule targeting 80% W sensitivity gave 758/1,001 W detections and 18/3,056 sleep errors with the wider input, versus 695 and 126 with the penalty. Reused assessment nights preclude independent confirmation. A high AUROC alone masked poor W sensitivity at the fixed threshold. No sleep model was promoted.

## Routine EEG and the cost of suppressing review

NMT-Events 1.0 contains 1,075 participant keys. Preserve study 04 assignments for the 113 annotated recordings. Exclude 113 older normal controls and 48 additional study 05 controls. Of 801 remaining normal files, allocate 80, 30, 60 and 100 to fit, selection, calibration and assessment before windowing. Leave 531 sealed. No replacements. Eligibility for this release requires 19 expected leads at 200 Hz and at least 30 clean two-second epochs. Use relative shape, spectral, temporal and spatial features. Check flat, clipped, duplicated and extreme signals. Withhold calibrated voltage measurements.

| Role | Normal accepted / assigned | Annotated accepted / assigned |
| --- | ---: | ---: |
| Fit | 73/80 | 65/65 |
| Select | 26/30 | 12/12 |
| Calibrate | 55/60 | 12/12 |
| Assess | 93/100 | 24/24 |

Development lost 14 recordings to unsupported sampling and two to insufficient quality. Assessment lost six and one respectively. Excluded files stay unscored. All 24 annotated assessment recordings were previously examined. Only the 93 accepted normal files are new to assessment. They come from the same source. The reserve contains only normal-designated records and cannot support a full independent validation.

The two fitted record models use 408 features, the median, 10th and 90th percentiles and standard deviation of 102 uncentred study 05 descriptors. Training-free comparators summarise study 05 scores. Choose on whole-file average precision (AP) in selection, before assessment. The review rule requires a raw file score strictly above the 51st of 55 ascending calibration normal scores and a clean study 05 any-mark score of at least 0.32161293289633386. Predefined requirements were at most 10% of accepted normal files flagged and at least 80% retention separately for previously captured marked windows and people.

| Rule | Selection AP | Normal files flagged | Annotated files flagged anywhere | Retained marked windows | Retained people with a hit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Study 05 alone | — | 90/93 | 24/24 | 477/477 | 15/15 |
| Boosted trees, selected | 0.655 | 4/93 | 2/24 | 34/477 | 1/15 |
| Logistic regression | 0.623 | 3/93 | 6/24 | 204/477 | 5/15 |
| Maximum | 0.542 | 1/93 | 3/24 | 23/477 | 2/15 |
| Upper 5% mean | 0.444 | 6/93 | 8/24 | 364/477 | 7/15 |

All four candidates failed retention. No threshold was adjusted after assessment. The selected rule flagged 4.3% of accepted normal files (exact 95% interval 1.2–10.6%). The true rate may exceed the target. The file designation is an imperfect reference and says nothing conclusive about a particular epoch.

Study 05 timing uncertainty remains. Count marked time only when the two candidate clock interpretations support the same family under the previous overlap rule. Of 1,561 marked windows, 88 failed quality. Sixteen assessment participants had usable marks. The study 05 model captured 477/1,473 and the selected combination captured 34/1,473 (2.3%, participant bootstrap interval 0–5.7%). It retained 7.1% of old hits (0–25.4%) and 1/15 previously detected participants (exact interval 0.2–31.9%). The any-mark result included 34/912 sharp and 0/561 delta windows. Capture of eligible annotation rows fell from 417 to 35 of 1,210. Flags on unmarked time fell from 681 to 25 of 12,237. Unmarked time can contain unannotated events. A skipped file is never a negative finding.

For the separate whole-file designation target, the selected model gave AUROC 0.770 (95% interval 0.651–0.873), AP 0.477, Brier score 0.140 and ten-bin calibration error 0.081. The confusion matrix under pooled metrics uses 0.5. Review counts use the separate order statistic. Replacing one feature family at a time with its fit centre changed the raw score most for 35 ms turns, theta, variation, sigma and 75 ms turns. This measures model sensitivity only. No causal or individual clinical explanation follows.

## Temporal ranking, offline only

A 10,235-parameter PyTorch CNN takes five two-second vectors, including the two future intervals. It uses the 204 study 05 descriptors and a validity bit. It stops at quality gaps. Full-record centring also uses future information. Training used the fitting split only, with balanced losses for each annotated family versus unmarked time. The selected checkpoint was epoch 11 of 12. Mean within-person AP for any mark was 0.570 versus 0.569 (paired change interval −0.046 to 0.057). Sharp AP was 0.549 versus 0.550 and delta AP was 0.602 versus 0.513 (change interval −0.039 to 0.295). Differences remain uncertain.

At its own review cut the CNN found 608/1,473 any-mark windows, flagging 88/93 normal files. Its separate sharp output found 617/912 with 624 unmarked flags. A post hoc simulation ranked every clean interval within every file, including uncertain time, before comparing with the annotations. Reviewing the highest 5% in each of the 24 annotated files took 780 windows (26 minutes of EEG). It captured 249/1,473 marks versus 235 with study 05, reaching 15/16 people and 245/1,210 rows. Only 1/13 sparse windows had both a review hit and the correct top lead. These are exploratory development findings. The review budget is not a screening rule.

## Headset transfer

Ahn and Lee nm001677 uses paired tasks with frontal DSI FP1/FP2 and Muse 2 AF7/AF8. Preserve study 05 participant splits across devices. Calibrate each device separately. On reused Muse 2 task recordings, joint training reduced matched resting flags from 64/330 to 19/330 and improved clench cue AUROC from 0.834 to 0.905. It lost ten detected clench cues (115 to 105 of 165) and increased blink cue crossings from 9 to 17 of 162. Adding blink controls produced 20 resting flags, 99 clench detections and six blink crossings. Cues indicate instructions. Actual muscle activity and adherence are unknown.

## Reproduction, uncertainty and next evidence

Ten ONNX graphs matched all tested native threshold decisions. Maximum absolute discrepancy across PyTorch, native and ONNX scores was below 4.14 × 10⁻⁷. Inputs were 117 files, 73,740 intervals per NMT time graph, 4,057 epochs per sleep graph and 1,113 DSI or 981 Muse task windows per relevant graph. The temporal network expects pre-scaled masked input. The other graphs take ordered study descriptors. See graphs/spec.json and the model locks. No browser, Apple GPU, clinical device or live inference equivalence is claimed.

Aggregate result files include uncertainty estimates and confusion matrices with reference rows and prediction columns. File proportions use exact binomial intervals. Cluster resampling uses available participant or recording keys. The small numbers of contributing people make intervals unstable. Source demographics, agents, drug exposure and clinical responsiveness cannot support age or anaesthesia subgroup claims here. The studies remain separate. None tests cross-hospital anaesthesia generalisation.

First seek a permitted cohort with time-aligned independent positive communication during verified systemic blockade. Retain all uncertain intervals as abstentions and distinguish participant-level errors, window-level errors and abstention coverage. Separately repeat the EMG comparison on independent recordings with more waking time and an independently observed task. For routine EEG, evaluate sparse-event capture across people before using further normal controls. Keep the NMT reserve sealed until a new design is fixed.
