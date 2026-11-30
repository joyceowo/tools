"""Single persistent decision master. CSV and website JSON are derived outputs."""
import hashlib
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from copy import deepcopy
from collections import Counter

STATES = {'qualified', 'pending', 'confirmed_unqualified'}
LABELS = {'qualified':'符合', 'pending':'待確認', 'confirmed_unqualified':'已確認不符合'}


def valid_negative(record):
    proof = record.get('negative_confirmation') or {}
    try:
        checked = date.fromisoformat(proof.get('checked_at', ''))
        sources = proof.get('sources', [])
        return (proof.get('basis') in ('owner_statement', 'official_notice')
                and bool(proof.get('evidence')) and bool(sources)
                and checked.isoformat() == proof['checked_at']
                and all(urlsplit(u).scheme == 'https' and urlsplit(u).hostname
                        and not urlsplit(u).username and not urlsplit(u).password for u in sources))
    except (ValueError, TypeError):
        return False


def snapshot(record):
    fields = ('id','name','branch','address','qualification_status','reason','checked_at',
              'known_urls','sources','line_account_review','ordering','scope')
    return hashlib.sha256(json.dumps({k:record.get(k) for k in fields}, ensure_ascii=False,
                                    sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def transition(record, state, reason, checked_at, basis):
    if state not in STATES:
        raise ValueError(f'Unknown qualification status: {state}')
    history = record.setdefault('decision_history', [])
    previous = record.get('qualification_status')
    if not history or previous != state or record.get('reason') != reason:
        history.append(dict(from_status=previous, from_reason=record.get('reason',''), status=state, reason=reason,
                            checked_at=checked_at, basis=basis))
    record.update(qualification_status=state, reason=reason,
                  decision_checked_at=checked_at)


def reconcile(previous, incoming):
    """Import evidence without replacing manual decisions or forgetting absent IDs."""
    old_by_id = {}
    for record in previous.get('records', []):
        if record['id'] in old_by_id:
            raise ValueError(f"Duplicate master ID: {record['id']}")
        old_by_id[record['id']] = deepcopy(record)
    if len({r['id'] for r in incoming}) != len(incoming):
        raise ValueError('Duplicate incoming registry IDs')
    merged = []
    for proposal in incoming:
        proposal = dict(proposal)
        proposed = 'qualified' if proposal.get('qualification_status') == 'qualified' else 'pending'
        proposal['qualification_status'] = proposed
        fingerprint = snapshot(proposal)
        old = old_by_id.pop(proposal['id'], None)
        if not old or previous.get('schema_version', 1) < 2:
            record = {**(old or {}), **proposal, 'decision_mode':'source_evidence'}
            record['decision_history'] = list((old or {}).get('decision_history', []))
            if old and old.get('qualification_status') not in STATES:
                record['qualification_status'] = old['qualification_status']
            transition(record, proposed, proposal['reason'], proposal.get('checked_at', ''),
                       'legacy_unknown_migrated_to_pending' if old and proposed == 'pending' else 'imported_evidence')
        else:
            # Descriptive/source fields refresh; the stored decision remains authoritative.
            record = {**old, **proposal}
            history = list(old.get('decision_history', []))
            manual = old.get('decision_mode') == 'manual_review'
            if history and old.get('qualification_status') != history[-1]['status']:
                manual = True  # Also preserve deliberate edits to the master itself.
            record.update(decision_history=history, decision_mode='manual_review' if manual else 'source_evidence')
            for field in ('qualification_status','reason','decision_checked_at','negative_confirmation'):
                if field in old:
                    record[field] = old[field]
            if record['qualification_status'] not in STATES:
                raise ValueError(f"Invalid master status: {record['id']}")
            if record['qualification_status'] == 'confirmed_unqualified' and not valid_negative(record):
                raise ValueError(f"Confirmed negative needs an explicit official statement: {record['id']}")
            new_urls = set(proposal.get('known_urls', []))-set(old.get('known_urls', []))
            if record['qualification_status'] == 'confirmed_unqualified' and new_urls:
                transition(record, 'pending', '發現新的候選入口，重新開啟查核。', proposal.get('checked_at', ''), 'new_entrance_evidence')
                record.pop('negative_confirmation', None)
                record['decision_mode'] = 'source_evidence'
            elif not manual and old.get('source_fingerprint') != fingerprint:
                transition(record, proposed, proposal['reason'], proposal.get('checked_at', ''), 'updated_source_evidence')
        record['source_fingerprint'] = fingerprint
        record['known_urls'] = sorted(set(record.get('known_urls', [])) | set((old or {}).get('known_urls', [])))
        record['sources'] = list(dict.fromkeys([*record.get('sources', []), *(old or {}).get('sources', [])]))
        old_flow = (old or {}).get('workflow', {})
        record['workflow'] = {**old_flow, **proposal.get('workflow', {})} if not old_flow.get('manual') else {**proposal.get('workflow', {}), **old_flow}
        record['recheck_policy'] = {'qualified':'monitor_entry_changes', 'pending':'resume_unfinished_steps',
                                    'confirmed_unqualified':'only_new_evidence_or_explicit_recheck'}[record['qualification_status']]
        merged.append(record)
    # Evidence imports cannot delete a known shop or its history.
    for old in old_by_id.values():
        record = dict(old)
        if record.get('qualification_status') not in STATES:
            transition(record, 'pending', '舊判定缺少明確否定證據，待補查。', record.get('checked_at', ''), 'legacy_unknown_migrated_to_pending')
        if record['qualification_status'] == 'confirmed_unqualified' and not valid_negative(record):
            raise ValueError(f"Invalid retained negative: {record['id']}")
        merged.append(record)
    return sorted(merged, key=lambda r:(r.get('name',''), r.get('address',''), r['id']))


def save(path, data):
    path = Path(path)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    temp.replace(path)


def set_decision(path, record_id, state, reason, checked_at, sources, negative_basis=None):
    """The supported manual update API; it updates one ID and appends history."""
    data = json.loads(Path(path).read_text('utf-8'))
    if data.get('schema_version') != 2 or not reason or not sources:
        raise ValueError('A schema-2 master, reason and source URLs are required')
    if date.fromisoformat(checked_at).isoformat() != checked_at:
        raise ValueError('Use a canonical check date')
    record = next(r for r in data['records'] if r['id'] == record_id)
    if state == 'confirmed_unqualified':
        record['negative_confirmation'] = dict(basis=negative_basis, evidence=reason,
                                               checked_at=checked_at, sources=sources)
        if not valid_negative(record):
            raise ValueError('Negative decisions require an owner statement or official notice')
    else:
        record.pop('negative_confirmation', None)
    transition(record, state, reason, checked_at, 'manual_review')
    record['decision_mode'] = 'manual_review'
    record['sources'] = list(dict.fromkeys([*record.get('sources', []), *sources]))
    record['recheck_policy'] = 'only_new_evidence_or_explicit_recheck' if state == 'confirmed_unqualified' else 'resume_unfinished_steps' if state == 'pending' else 'monitor_entry_changes'
    data['qualification_counts'] = {state:sum(r['qualification_status']==state for r in data['records']) for state in LABELS}
    save(path, data)
