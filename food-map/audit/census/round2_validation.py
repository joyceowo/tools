"""Validate the frozen candidate scope without treating pending as confirmed."""


def unique_ids(records, label):
    keys = [r.get('match_id') or r.get('ID') or r.get('id') for r in records]
    assert all(isinstance(k, str) and k for k in keys), f'{label}: missing ID'
    assert len(keys) == len(set(keys)), f'{label}: duplicate ID'
    return set(keys)


LOCATION_GAP_REASON = '網站缺獨立座標，原分派保留／範圍待重新定位'


def independent_location_gaps(rows, assigned_ids, root_findings, stores):
    """Identify only explicit, source-attributed losses of an old assigned location."""
    confirmed = {f.get('match_id', f.get('id')) for f in root_findings
                 if f.get('qualification') == 'confirmed' and f.get('review_method', 'browser_review') == 'browser_review'}
    websites = {store['id']: store for store in stores}
    gaps = set()
    for row in rows:
        key = row['ID']
        store = websites.get(key)
        if (key in assigned_ids and key in confirmed and row.get('三公里範圍') == '未定位'
                and store is not None and 'coordinates' in store and store['coordinates'] is None
                and 'coordinateSource' in store and store['coordinateSource'] is None):
            gaps.add(key)
    return gaps


def validate_assignment_scope(rows, assigned_ids, root_findings, stores, supplemental_ids=()):
    """Frozen assignments may retain only proven independent-coordinate gaps."""
    index = {row['ID']: row for row in rows}
    assigned_ids = set(assigned_ids)
    supplemental_ids = set(supplemental_ids)
    current = {key for key, row in index.items() if row.get('三公里範圍') == '範圍內'}
    assert not supplemental_ids.intersection(assigned_ids), 'Supplemental assignments overlap frozen scope'
    assert supplemental_ids <= set(index), 'Supplemental assignment records missing'
    assert current <= assigned_ids | supplemental_ids, f'Current in-scope candidates lack assignments: {sorted(current-assigned_ids-supplemental_ids)}'
    assert assigned_ids <= set(index), f'Frozen assignment records missing: {sorted(assigned_ids-set(index))}'
    changed = assigned_ids - current
    gaps = independent_location_gaps(rows, assigned_ids, root_findings, stores)
    assert changed == gaps, f'Unexplained frozen assignment scope changes: {sorted(changed-gaps)}'
    for key in changed:
        assert index[key].get('本輪納入判定') == 'pending', f'Location gap cannot be eligible: {key}'
    return {'frozen_assigned_records': len(assigned_ids), 'supplemental_assigned_records': len(supplemental_ids), 'current_in_scope_records': len(current),
            'changed_scope_ids': sorted(changed),
            'changed_scope_report': [{'id': key, 'previous_scope': '範圍內（凍結分派）',
                                      'current_scope': '未定位', 'reason': LOCATION_GAP_REASON}
                                     for key in sorted(changed)]}


def validate_round2(snapshot, assignments, findings, root_findings, expected_count=95):
    scope = unique_ids(snapshot, 'round2 snapshot')
    assert len(scope) == expected_count, 'round2 snapshot count changed'
    assert len(assignments) == len(findings) == 3, 'round2 requires all three agent groups'
    all_assigned, all_reviewed = set(), set()
    for group, (assigned, reviewed) in enumerate(zip(assignments, findings), 1):
        assigned_ids = unique_ids(assigned, f'round2 group {group} assignment')
        reviewed_ids = unique_ids(reviewed, f'round2 group {group} findings')
        assert not all_assigned.intersection(assigned_ids), 'round2 assignments overlap'
        assert not all_reviewed.intersection(reviewed_ids), 'round2 findings overlap'
        assert assigned_ids == reviewed_ids, f'round2 group {group} findings do not cover assignment'
        all_assigned.update(assigned_ids)
        all_reviewed.update(reviewed_ids)
    assert all_assigned == scope == all_reviewed, 'round2 candidates lost or outside snapshot'
    root_ids = unique_ids(root_findings, 'round2 root findings')
    assert root_ids <= scope, 'round2 root findings outside snapshot'
    return {'round2_candidates': len(scope), 'round2_agent_reviewed': len(all_reviewed),
            'round2_root_reviewed': len(root_ids)}


def validate_round3(snapshot, assignments, findings, root_findings):
    assert [len(group) for group in assignments] == [26, 26, 25], 'round3 assignment sizes must be 26/26/25'
    stats = validate_round2(snapshot, assignments, findings, root_findings, expected_count=77)
    return {key.replace('round2_', 'round3_'): value for key, value in stats.items()}
