# 09 · Target responses from EEG

27 December 2026. Internal analysis plan, set before deriving EEG windows or scoring participants. We have seen event-table examples and pooled target counts, the data format in one training file, the study 02 Granada summary and the study 08 Coimbra results.

## Primary task

Predict a confirmed target button response versus an explicitly marked target miss on the same visual two-back and three-back tasks. Use only the coded NEMAR on004350 v1.0.0 BIDS conversion from Toulouse. Exclude non-targets, instructed no-go trials, false alarms, late, unlinked or multiple presses and uncertain intervals. A missed target can reflect memory failure or inattention. No target here implies sedation, motor capacity, consciousness or lack of awareness.

Keep both visits, tasks and all windows for each person together. Place the inspected format example in training. Sort the other 23 public keys by SHA-256 of "response09|" and the key. Use the first 12 people including the example for fitting, then three for model selection, three for calibration and six for final assessment. Never replace exclusions. Exclude the session 1 second n-back run flagged by the authors (participant 11, NB2). Verify coded identities, file checksums, sample clocks, event alignment and letter sequence, and screen for duplicates. Do not access the original BDF folders or use group assignment as predictors. No evaluation waveforms before the candidate decisions and calibration are locked.

Confirm target identity from the letter n positions earlier. A hit requires its own matching response marker, author agreement and 150–1500 ms latency. A miss needs an explicit miss annotation, at least 1.5 s of observation before the next letter and no response in that interval. Require regular stimulus timing around the target and reject interfering markers. Remove previous button events within 1.25 s before the cue. Account for all exclusions. Never classify the absence of a motor response as loss of consciousness.

## Comparisons

Primary analysis uses one second of EEG ending 62.5 ms before the stimulus. Secondary analysis uses a one-second epoch ending 250 ms after onset, with all presses before 375 ms excluded from that comparison. Match the primary model to those same trials for a paired comparison. The observed reaction time is used for retrospective audit only. The restricted analysis cannot operate online. Epochs are cropped before transforms. The published continuous recordings have prior filtering of uncertain temporal extent. Do not claim strict online causality.

Use F3, F4, Fz, Cz, Pz, O1, O2 and Oz at 256 Hz, subtracting the contemporaneous mean of these eight leads and retaining only scale-independent 4–30 Hz patterns. Verify compatibility with these bands. Check a separate C3/C4 high-frequency proxy, never as a predictor. No claim of direct EMG measurement.

Fit a constant, spectral logistic regression, regularised time course regression, small 1D convolutional network and short spectrogram network. Use a task-load-only comparator separately to screen for task difficulty confounding. Select by equal-person mean within-task and within-visit AUROC on selection people only. Prefer the first simpler learned model within 0.01 of the best. Use monotone logit calibration on separate people. Primary threshold is 0.5. Also report a conservative lower threshold from the fifth percentile of calibration responses. Do not promote a model because of marginal accuracy or high sensitivity alone. Assess the paired change relative to chance by participant bootstrap (5,000 draws). A lower bound above 0.5, positive Brier skill versus a constant and positive within-context performance in both loads are minimum exploratory signals only. Report coverage, confidence intervals, misses, confusion, calibration, high-frequency sensitivity, warning failures and calibration uncertainty. Never tune after assessment.

## Separate evidence

Use the prior Granada analysis only for a complementary drowsiness experiment with verified behavioural markers and published powers, preserving the original people and split. Keep those parameters and outcomes separate. For transfer check the Toulouse pre-target model on positive simple reaction-time trials in a second Coimbra run. The participants were used for a different challenge in 08. No new independent site validation is claimed. No score on a positive-only task can measure specificity. Training, calibration and thresholding must not use Coimbra.

All outputs are offline research results. Clinical responses always abstain. No administration of drugs, verified systemic blockade or acceptable awake-paralysis endpoint is established by these tasks.
