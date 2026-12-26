# Public EEG search · 26 December 2026

> This is the initial screening record. See [subsequent source checks and experiments](RESULTS_02.md) for updates to eligibility and actual uses. The original screening results below are retained for provenance.

**No additional public cohort passed the awake-paralysis criteria. No new source was used to fit, calibrate or test a model.** The existing 256-entry source catalogue, existing validation register and the ten original nmb-01 source entries were checked first. New here means newly identified for this project. It does not imply the participants are independent of all previous research.

## Decisions for the next experiment

| Priority | Candidate | What it could establish | What is missing |
| --- | --- | --- | --- |
| 1 | [Su et al. surgical EEG](https://doi.org/10.6084/m9.figshare.3851385.v1) | Whether a frontal feature extractor transfers to another device and mixed-agent protocol involving cisatracurium | Column definitions, sampling clock, unfiltered signal, time-stamped behaviour, blockade and reversal |
| 2 | [Alameda et al. Granada](https://zenodo.org/records/21620509) | Whether pre-stimulus EEG contains information about a subsequent observed response during natural drowsiness | Confirmation of the response code discrepancy, clean epochs, independent participants and signal review |
| 3 | [Tamburro dry](https://doi.org/10.6084/m9.figshare.5537338.v1) and [wet](https://doi.org/10.6084/m9.figshare.5537326.v1) | How sensitive features are to induced jaw activity | Independent EMG and verified contraction times |
| 4 | [Doorn et al.](https://doi.org/10.6084/m9.figshare.29859185.v1) | Morphology of selected burst-suppression epochs | File-to-person key, electrode mapping and unbiased continuous negatives |
| 5 | [Farnes et al.](https://zenodo.org/records/4245091) | Cross-agent sensitivity under subanaesthetic ketamine with eyes open and closed | Native signal, behavioural reference at each epoch and overlap review |

Full status, access restrictions and exclusions are in [sources.csv](sources.csv). The five rows represent six accessible releases across five studies. They contribute **zero verified new awake-paralysis participants**. No sum across releases is a participant count.

## Primary challenge

For the primary endpoint require raw time-domain samples, a shared clock for commands and independently demonstrated responses during effective neuromuscular blockade, and block, cuff, reversal and recovery records. Adjudicate the response channel's availability and reliability. Record missing periods as unknown. Reserve qualifying people together before windowing. Never substitute absent movement, BIS, a drug timestamp, subsequent amnesia, EMG attenuation or a monitor replay. Keep an actual challenge cohort untouched through model and threshold selection.

- [Halder et al.](https://doi.org/10.1038/s41598-026-50911-6) describe six completers. Participant data require a request and institutional and ethical approvals. A grouped figure cannot establish the primary endpoint. Confirm alignment and distinguish periods after loss of the forearm communication channel.
- [Schuller et al.](https://pubmed.ncbi.nlm.nih.gov/26174308/) documented isolated-forearm communication. No new public files with aligned EEG, commands, responses and block measurements were located. [Conox replay](https://pubmed.ncbi.nlm.nih.gov/40683805/) and [Entropy](https://pubmed.ncbi.nlm.nih.gov/37879777/) add no confirmed independent cohort. [Whitham spectra](https://pypi.org/project/nmb-eeg/) are figure-derived power summaries.
- [NEMAR nm001260](https://nemar.org/dataset/nm001260) is a conversion of the single example from [DANDI 001285](https://dandiarchive.org/dandiset/001285/0.250110.2125), already EEG-015. The related 001286 and 001287 draft inventories each returned zero assets. The ten participants in the paper do not imply ten downloadable records.

## Verification and limits

### Frontal surgical EEG

The [Su methods, section 4](https://doi.org/10.1371/journal.pone.0164104) describe 20 ASA I–II adults aged 20–65. Midazolam and sufentanil were used for sedation, with remifentanil and cisatracurium also used at induction. Maintenance included propofol, remifentanil and dexmedetomidine. The study describes a Bio-AMP8, Fpz and Fp1, F8 ground, 1 kHz acquisition and processing that includes EMG removal. The stage represented by each deposited column needs confirmation.

The Figshare v1 file list includes clinical sEEG.mat and separate simulation code. A bounded header read found a 20 × 1 cell array. Its first matrix has three columns. The first five entries in column one increase in steps of 0.01. If that column is elapsed seconds this suggests 100 Hz. The provided analysis script takes column three. These checks do not establish the unit, clock, polarity, channel reference, which samples were discarded or whether either column is raw. Do not resample, assign observation times or use these signals for EMG attenuation testing until resolved. The public metadata gives 174,829,319 bytes and MD5 414c4841e239cb9e2a8be1ef7ae01f09. No published sample-aligned evidence of response during confirmed block was established.

### Granada event timing

[Alameda, Sanabria, Bekinschtein and Ciria](https://doi.org/10.5281/zenodo.21620509) released seven BIDS archives. The participant file contains 32 coded rows, ages 18–30. The task alternates wake and drowsy blocks. The study describes a 64-channel cap, with 63 EEG channels and a common reference in the sampled sidecar. The seven ZIP directories contained 32 SET/FDT pairs in total. Public metadata was read in memory. No recording was decompressed for modelling.

| Event screening result | Count |
| --- | ---: |
| Tables / rows | 32 / 131,498 |
| Positive latencies at most 4 seconds with a known response side | 61,839 |
| Left responses near S32 / near S34 | 28,650 / 0 |
| Right responses near S64 | 33,189 |
| Zero-latency field indicating no recorded response | 6,181 |
| Other unresolved latency or side entries | 279 |
| Boundary or overflow marks | 240 |

This is a schema and timing check. For each latency with a valid side, the audit searches within one sample of stimulus sample plus reaction time in milliseconds converted to samples. It accepts incorrect answers as evidence of a response for this count. It does not enforce unique matching or infer awareness. All event times agreed with the sample field to within 1.01 samples at 1 kHz. The codebook and README specify S34 for the left button. S32 matched instead. This is a candidate correction requiring confirmation. Do not silently remap it. The four-second response window can overlap subsequent stimuli at two to three seconds. Check for duplicate assignments, boundaries and clock resets before use. Quarantine ambiguous trials. Avoid post-stimulus button or muscle activity as input. A missed button press during drowsiness is not an anaesthetic outcome.

Run the checks from research/nmb using Python 3.12 or later.

~~~sh
python3 -m unittest -v test_screen_granada
python3 screen_granada.py --public-events
~~~

The second command requests bounded byte ranges from the pinned Zenodo publication. It reads archive directories, EEG sidecars and event tables, checks member CRCs and returns aggregate counts. ZIP ranges may include incidental adjacent bytes. No files are extracted or uploaded. This method does not check whole-archive hashes. For private copies of the seven ZIPs, use `python3 screen_granada.py --directory "$PRIVATE/granada"` for whole-archive checks against the published MD5 values. Checksums only check file integrity. Neither mode authorises training. The repository licence is CC BY 4.0 while the embedded BIDS metadata says CC0. Use attribution and resolve any remaining uncertainty before reuse.

### Controlled artefact and burst-suppression sources

- [Tamburro et al.](https://doi.org/10.7717/peerj.4380) report 19 male volunteers in the masseter task, mean age 26.7 years, ten wet and nine dry EEG datasets. Figshare v1 inventories and sample MATLAB headers were accessible. Both were sampled at 1024 Hz with a common average. [NEMAR v1.0.3](https://nemar.org/dataset/nm001229?v=v1.0.3) converts the nine dry recordings. Its sampled sidecar reports 97 EEG channels and zero dedicated EMG channels. No usable cue file was found in the conversion. Baseline duration and cue spacing vary. Use this study to investigate muscle susceptibility after independent annotation. Voluntary jaw relaxation cannot validate pharmacological paralysis.
- [Doorn et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC13846710/) describe preoperative baseline and propofol burst suppression in ten carotid surgery patients. Of 502 Figshare v1 files, 9 match Awake, 11 Anes, 23 EEG_m and 10 EEG_n. These 53 MATLAB files total 485,813,807 bytes. Each group returned a MATLAB header. The other files include cell recordings and simulations. Do not pool them. The study also describes 33 patients after cardiac arrest. Check overlap with other post-arrest studies including EEG-092. Keep arrest and surgery separate. Source processing selects ten bipolar channels, usually excluding frontal and temporal leads, filters to 0.1–25 Hz, resamples to 250 Hz, excludes artefacts and retains suppression epochs with at least two bursts. These samples cannot estimate the prevalence of suppression in continuous recordings, onset delay or error rates for the MindGuard montage.

### Ketamine and additional behavioural leads

- [Farnes et al.](https://doi.org/10.1371/journal.pone.0242056) used paired observations from ten volunteers. The [Zenodo ZIP](https://zenodo.org/records/4245091) is 933,721,800 bytes, published MD5 4c5de1404e351d3aec02548e9b6bc479. The directory and README identify 40 spontaneous SETs, 40 FDTs and 20 separate evoked MAT files. Processing included filtering, resampling and ICA. Eye condition, order and drug exposure can all change features. Keep all four conditions together per person. [Dryad](https://doi.org/10.5061/dryad.j9kd51c9q) and [the Mendeley reanalysis](https://doi.org/10.17632/dmk2dmzzwn.2) add no independent people. Check potential overlap with other Oslo work before partitioning.
- [Cambridge natural drowsiness](https://www.repository.cam.ac.uk/items/11398463-c0d5-4fd3-a5b4-e9011a585811) describes EEGLAB stimulus and button events for 19 participants. The two public ZIPs were listed but both returned HTTP 500 on content checks including normal requests. Recheck before use. The older Chennu propofol archive also returned HTTP 500 and remains historically used.
- [Hamburg ketamine](https://www.fdr.uni-hamburg.de/record/12692) lists S101/S103 responses and stimulus triggers in 24 participants across placebo and ketamine days. The repository requires approval. [JapanEEG](https://doi.org/10.7910/DVN/5RM3OT) has facial EMG but the current record requires a separate agreement. Do not rely on the earlier open-access description. [Glasgow](https://doi.org/10.5525/gla.researchdata.676) lists chin EMG with frontal EEG and associated video. Only a cleared signal-only subset would be appropriate. No media accessed.
- [Yawn induction](https://zenodo.org/records/20518544) describes de-identified EEG, but the live access flag was restricted. [PRIOS](https://nemar.org/dataset/on004370?v=v1.0.3) uses invasive stimulation and ECoG. Neither enters the scalp training pool.

## Reuse and next checks

The search covered published articles and repository metadata including DataCite, Zenodo, Figshare, Dryad, OSF, OpenNeuro, NEMAR, DANDI, PhysioNet, Cambridge Apollo, Harvard Dataverse and Mendeley. Terms included neuromuscular blockade, awake paralysis, isolated forearm, individual drug names, response to command, induction, emergence, burst suppression, jaw artefact, button responses and Chinese and Japanese equivalents. This is a dated targeted search. It cannot rule out unindexed, embargoed or newly added records.

Figshare reuse terms were checked against the version-specific DataCite records because some Figshare API licence fields were empty. A public licence does not complete a clinical privacy review. Inspect free text, dates, header paths, ancillary media and permissions locally before reading waveforms for modelling. Keep individual data and all fitted weights private. Use one participant key across visits, derivatives, sites and archive mirrors. Hold unresolved groups together. The original DOSE-I reserve, previous findings, frozen scoring protocol and app are unchanged.
