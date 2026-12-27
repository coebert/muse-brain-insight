# Integrity amendment · before fitting

The source has distinct whole-file checksums for 96 BIDS EEG files. The initial development integrity check nevertheless stopped on identical signals under two different participant codes, one assigned to training and one to selection. The measured 10-channel stream, each of the eight input leads, the behaviour table and 49 pre-target windows were identical. No model had been trained.

Checking all 96 event table digests in the release manifest then revealed a second pair across calibration and assessment, again at the first visit for the two-back task. The second pair had matching complete event tables. We did not inspect its assessment EEG. Identity and source mapping cannot be inferred from this. Do not assume duplicate volunteers.

Quarantine all four participant codes across tasks and visits before fitting. No reassignment. Rebuild from source, keeping the original split assignments. Expect 11 fit, 2 selection, 2 calibration and 5 final assessment people. The small selection and calibration sets make architecture and threshold estimates fragile. Keep the author's conversion warning exclusion as well. Recheck all contributing signals, channels, coded identities and pre-target windows for duplication. A further unresolved collision halts the run. No test signals are needed to implement this amendment.
