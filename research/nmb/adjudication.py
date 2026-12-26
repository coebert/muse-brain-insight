"""Aggregate only pre-adjudicated evidence. No access to EEG, identities or models.
Design check for the existing independent protocol draft. No command-line data reader.
"""
import re
import numpy as np
from statistics_nmb import awake_audit,detection_delay

def covers(row):
    fields=('start','stop','evidence_start','evidence_end','block_from','block_to',
            'clock_uncertainty_s','command_s','positive_response_s','evidence_checked_s','expires_s')
    if any(type(row.get(k)) not in (int,float) or not np.isfinite(row[k]) for k in fields):return False
    if any(row.get(k) is not True for k in ('adjudicated','aligned','motor_assessable',
              'timing_verified','blinded','reference_checked','native','independent',
              'synchronised','command_link_verified','block_verified','reviewers_agree')):return False
    if any(row.get(k) is not False for k in ('conflict','clock_gap','mixed','reversal_uncertain','stale')):return False
    if not (row.get('blockade')=='confirmed' and row.get('method')=='isolated-forearm'
            and row.get('response')=='positive-command'):return False
    digest=row.get('recording_sha256')
    if not (isinstance(digest,str) and re.fullmatch('[a-f0-9]{64}',digest)
            and digest==row.get('linked_sha256')):return False
    margin=row['clock_uncertainty_s']
    a,b=row['start']-margin,row['stop']+margin
    # For the primary analysis the positive response belongs to this EEG interval.
    # A longer assessment interval must not lend its command to neighbouring crops.
    if (min(row['block_from'], row['evidence_start'], row['evidence_checked_s']) < 0
            or row['command_s'] - margin < row['start']
            or row['positive_response_s'] + margin >= row['stop']
            or row['command_s'] + margin >= row['positive_response_s'] - margin):
        return False
    return (margin>=0 and row['start']<row['stop'] and
            0<=max(row['block_from'],row['evidence_start'],row['evidence_checked_s'])<=a<b<=
            min(row['block_to'],row['evidence_end'],row['expires_s']) and
            row['evidence_start']<=row['command_s']<row['positive_response_s']<=row['evidence_end'] and
            row['block_from']<=row['command_s'] and row['positive_response_s']<=row['block_to'])

def primary(rows,threshold,persistence):
    """Require an independently supplied, locked threshold. Never infer a denominator from windows."""
    seen={};studies={};checks=[]
    for r in rows:
        person=r['subject'];rec=r['recording']
        if any(not isinstance(v, str) or not v.strip() or v != v.strip() for v in (person, rec)):
            raise ValueError('missing or ambiguous pseudonym or recording')
        if covers(r):
            d=r['recording_sha256']
            if seen.setdefault(d,(person,rec))!=(person,rec) or studies.setdefault(rec,d)!=d:
                raise ValueError('ambiguous recording ownership')
            checks.append(r)
        else:checks.append({**r,'adjudicated':False})
    out=awake_audit(checks,threshold,persistence)
    # Count any single false low-response label even when persistence is required
    # for the separate episode analysis. An always-abstaining system has no rate.
    any_label = awake_audit(checks, threshold, 1)
    out['any_false_label'] = {k: any_label[k] for k in
                              ('eligible', 'scored', 'events', 'rate', 'interval', 'abstention')}
    out.update(eligible_hours=out['eligible_s']/3600,observed_hours=out['scored_s']/3600,
       episode_count=len(out['episodes_s']),total_episode_s=sum(out['episodes_s']),
       median_episode_s=float(np.median(out['episodes_s'])) if out['episodes_s'] else None,
       coverage=out['scored_s']/out['eligible_s'] if out['eligible_s'] else None,
       unconditional_fraction=sum(out['episodes_s'])/out['eligible_s'] if out['eligible_s'] else None)
    return out

def stable_transition(evidence,series,transition,deadline,threshold,persistence):
    """Independent panel must confirm both the response transition and uninterrupted stable block."""
    if any(evidence.get(x) is not True for x in ('motor_assessable','loss_confirmed','timing_verified',
            'constant_block','blinded','independent','recording_matched','adjudicated')):
        return None
    if any(evidence.get(x) is not False for x in ('bolus','reversal','infusion_change','gap','conflict')):return None
    if evidence.get('method')!='isolated-forearm' or evidence.get('blockade')!='confirmed':return None
    a,b=evidence.get('verified_from'),evidence.get('verified_until')
    if not all(type(v) in (float,int) and np.isfinite(v) for v in (a,b,transition,deadline)):return None
    if not 0<=a<=transition-300<transition<deadline<=b:return None
    return detection_delay(series,transition,deadline,threshold,persistence)
