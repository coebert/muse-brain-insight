# Additional reliability checks

Defined before inspecting assessment predictions. These secondary diagnostics cannot modify the locked study or qualify any model.

1. For the prespecified temporal model at its Boston cut count discordant calls on response-positive intervals with and without a simple descriptor warning (more than 10% of features exceed six training standard deviations in magnitude). Also count discordant calls with PSG W score ≤0.10. A small score on this unfamiliar task need not be calibrated. Count distinct participants and the longest consecutive sequence of positive, assessable but discordant blocks. Gaps, withheld and non-positive epochs break a sequence. A run of responses does not establish a continuous state.
2. Recompute only the regular, response-positive 30 s blocks after masking all history. Hold current EEG and model cut exactly fixed. Estimate the paired, equal-participant change in the fraction called sleep, with percentile intervals over 5,000 participant resamples. This is a software sensitivity check and may itself introduce distribution shift.
3. Test potential reliance on past versus present EEG during strict and edge-rule Boston wake episodes with low chin activity. For the same fixed model compare sleep calls on the same low-chin W epochs after removing history. Include the change in pooled sleep specificity and any one-sided diagnostic effects. This is neither an EMG-removal test nor proof of a mechanism.

Do not fit an abstention rule to the new assessments. All clinical contexts remain unsupported. An out-of-distribution flag based on the study setting applies to every auditory-task interval, independently of the numeric warning.
