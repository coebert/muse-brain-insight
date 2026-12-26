"""In-memory check of a separately fixed blinded reference roster, independent of score availability.
No file reader or inference. This does not authorise access to a validation cohort.
"""
from collections import Counter
import math
import re

from adjudication import covers, primary


ABSTENTIONS = frozenset(("signal", "missing_channel", "out_of_distribution", "uncertain",
                         "blockade_context", "technical_failure", "insufficient_history"))
IDENTITY = ("subject", "recording", "recording_sha256", "start", "stop")


def digest(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value) is not None


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def interval_key(row):
    key = tuple(row.get(k) for k in IDENTITY)
    person, session, fingerprint, start, stop = key
    if (any(not isinstance(s, str) or not s or s.strip() != s for s in (person, session))
            or not digest(fingerprint) or not number(start) or not number(stop) or not 0 <= start < stop):
        raise ValueError("incomplete planned interval")
    return key


def audit_roster(roster, outputs, *, model_sha256, threshold, persistence, min_coverage):
    """One explicit result per eligible reference interval. No inferred missing scores.

    The independent group sets the participant AND time coverage floor in advance.
    Aggregate diagnostics are conditional on a valid independently frozen roster.
    """
    if (not digest(model_sha256) or not number(min_coverage) or not 0 < min_coverage <= 1
            or not number(threshold) or not 0 < threshold < 1 or type(persistence) != int
            or persistence < 1):
        raise ValueError("invalid frozen settings")
    planned, sessions, hashes, eligible = {}, {}, {}, set()
    for row in roster:
        if {"score", "usable", "reason", "model_sha256"}.intersection(row):
            raise ValueError("unblinded reference")
        key = interval_key(row)
        person, session, fingerprint, *_ = key
        if (key in planned or sessions.setdefault(session, (person, fingerprint)) != (person, fingerprint)
                or hashes.setdefault(fingerprint, (person, session)) != (person, session)):
            raise ValueError("ambiguous reference or repeated interval")
        planned[key] = dict(row)
        if covers(row):
            eligible.add(key)

    received, reasons = set(), Counter()
    for row in outputs:
        if set(row) != {*IDENTITY, "model_sha256", "score", "reason"} or row["model_sha256"] != model_sha256:
            raise ValueError("unexpected result fields or model mismatch")
        key = interval_key(row)
        if key not in eligible or key in received:
            raise ValueError("unmatched, repeated or ineligible score")
        received.add(key)
        p, reason = row["score"], row["reason"]
        if p is None:
            if not isinstance(reason, str) or reason not in ABSTENTIONS:
                raise ValueError("unexplained abstention")
            reasons[reason] += 1
        elif not number(p) or not 0 <= p <= 1 or reason is not None:
            raise ValueError("invalid output")
        planned[key].update(usable=p is not None, score=p)
    if received != eligible:
        raise ValueError("missing reference outcomes, include explicit abstentions")

    result = primary(planned.values(), threshold, persistence)
    any_error = result["any_false_label"]
    fraction = result["scored"] / result["eligible"] if result["eligible"] else None
    sufficient = bool(result["scored"] and min(fraction, result["coverage"]) >= min_coverage)
    return dict(planned_participants=len({key[0] for key in planned}), planned_intervals=len(planned),
                planned_seconds=sum(k[4]-k[3] for k in planned), eligible_intervals=len(eligible),
                excluded_intervals=result["rejected_intervals"], eligible_people=result["eligible"],
                scored_people=result["scored"], person_coverage=fraction, time_coverage=result["coverage"],
                usable_seconds=result["scored_s"], eligible_seconds=result["eligible_s"],
                fully_abstained_people=result["eligible"] - result["scored"],
                abstention_intervals=dict(reasons), observed_any_errors=any_error["events"] if result["scored"] else None,
                coverage_met=sufficient, primary_rate=any_error["rate"] if sufficient else None,
                primary_exact95=any_error["interval"] if sufficient else None,
                persistent_people=result["events"] if result["scored"] else None,
                persistent_episodes=result["episode_count"] if result["scored"] else None,
                persistent_seconds=result["total_episode_s"] if result["scored"] else None,
                clinical_use=False)
