# Extra checks defined during training

After seeing development performance and response prevalence, before reading final predictions, specify these additional diagnostics. Keep the primary estimates fixed.

- Count missed responses conditional on a strict low-conflict definition. In San Diego exclude an additional instruction cue, ignored rare event or relevant target in the 800 ms after the target. Discard the no-press class if a later press occurs from 800 to 1,000 ms. Do not replace the original analysis with this subset.
- Verify time locking by comparing the frozen model with the last 160 ms of its input removed (zeroed in normalised coordinates). Another check zeros fronto-central channels F3, F4, Fz and Cz. Shared referencing and filtering can spread information. Neither is a clean refit.
- Fit a descriptive distribution warning to transformed EEG from the training participants only. Use diagonal standardisation of eight leads by four log band fractions and the 95th percentile calibration distance. Compare distance warnings in the held-out laboratory and on transfer. Small distance cannot establish validity.
- Inspect an illustrative uncertainty rule withholding observations with scores between 0.40 and 0.60 inclusive or a high distance. Also show the constraint of withholding any trial whose calibration-derived sensitivity and balanced cut-offs disagree. Count retained observations, missed presses and detected omissions with denominators. No threshold recommendations and no prospective coverage guarantee. The clinical function always abstains.
