"""Check source preservation, qualification, geography, and the served CSV."""
import csv
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_csv(path):
    return list(csv.DictReader(path.open(encoding="utf-8-sig")))


rows = load_csv(ROOT.parent / "restaurant-audit.csv")
eligible = load_csv(ROOT / "eligible-restaurants.csv")
status = json.loads((ROOT / "census-status.json").read_text())
raw = json.loads((ROOT.parent / "osm-restaurants.json").read_text())
source_ids = {"osm-{}-{}".format(e["type"], e["id"]) for e in raw["elements"]}
output_ids = {v for r in rows for v in r.get("原始OSM_ID", "").split(" | ") if v}
assert source_ids == output_ids, "Lost original source records"
assert rows == load_csv(ROOT / "master-census.csv"), "Downloads are inconsistent"
assert len({r["ID"] for r in rows}) == len(rows) == status["mother_list_count"]
assert all(r["250公尺網格"] for r in rows if r["三公里範圍"] == "範圍內")
assert all(r["三公里範圍"] == "範圍內" and r["官方點餐網址"] and r["本輪納入判定"] == "confirmed" for r in eligible)
assert all("ubereats" not in r["官方點餐網址"] and "foodpanda" not in r["官方點餐網址"] for r in eligible)
assert all(r[k] not in ("", "0") for r in rows for k in ["額外服務費", "外送費", "最低消費"]), "Unknown fees must not become zero"
matrix = load_csv(ROOT / "grid-category-coverage.csv")
assert len(matrix) == 484 * 34 and all(r["Google Maps 完成"] == "否" for r in matrix)
assert not status["temporarily_converged"] and status["audit_new_rates"] == []
content = (ROOT.parent / "restaurant-audit.csv").read_bytes()
assert content.startswith(bytes([239, 187, 191]))
from workflow import STAGES, FIELDS
assert all(field in rows[0] for field in FIELDS)
for r in rows:
    stages = json.loads(r['五階段查核紀錄'])
    assert set(stages) == set(STAGES)
    for key, label in STAGES.items():
        assert stages[key]['status'] == r[label]
        assert r[label] in ('pending', 'checked', 'blocked', 'not_applicable')
        if r[label] == 'checked':
            assert stages[key].get('checked_at') and stages[key].get('reason')
assigned_ids = set()
for area in ('north', 'south', 'west', 'north-help'):
    p = ROOT / f'parallel-{area}-assignment.json'
    if not p.exists():
        continue
    raw_assignment = json.loads(p.read_text(encoding='utf-8'))
    assignments = raw_assignment.get('ids', raw_assignment.get('assignments', []))
    assigned_ids.update(x if isinstance(x, str) else x['match_id'] for x in assignments)
stores = json.loads((ROOT.parents[1] / 'stores.json').read_text(encoding='utf-8'))['stores']
raw_osm = {f"osm-{e['type']}-{e['id']}": e for e in raw['elements']}
from publish_workflow import osm_location, in_radius, merchant_url, entrance_key
root_reviews = json.loads((ROOT / 'parallel-root-findings.json').read_text(encoding='utf-8'))
user_followups_path = ROOT / 'user-followup-findings.json'
if user_followups_path.exists():
    root_reviews += json.loads(user_followups_path.read_text(encoding='utf-8'))
round2_stats = {}
round3_stats = {}
round2_path = ROOT / 'entrance-round2-snapshot.json'
if round2_path.exists():
    from round2_validation import validate_round2
    snapshot = json.loads(round2_path.read_text(encoding='utf-8'))
    round2_assignments, round2_findings = [], []
    for group in (1, 2, 3):
        assignment = json.loads((ROOT / f'entrance-round2-{group}-assignment.json').read_text(encoding='utf-8'))
        records = assignment['records']
        assert assignment.get('count') == len(records), f'round2 group {group} assignment count mismatch'
        round2_assignments.append(records)
        finding_data = json.loads((ROOT / f'entrance-round2-{group}-findings.json').read_text(encoding='utf-8'))
        round2_findings.append(finding_data if isinstance(finding_data, list) else finding_data['findings'])
    root_path = ROOT / 'entrance-round2-root-findings.json'
    round2_root = json.loads(root_path.read_text(encoding='utf-8')) if root_path.exists() else []
    round2_stats = validate_round2(snapshot, round2_assignments, round2_findings, round2_root)
    assert {r['ID'] for r in snapshot} <= {r['ID'] for r in rows}, 'round2 snapshot lost from mother list'
    root_reviews += round2_root
round3_path = ROOT / 'entrance-round3-snapshot.json'
if round3_path.exists():
    from round2_validation import validate_round3, unique_ids
    snapshot = json.loads(round3_path.read_text(encoding='utf-8'))
    assignments, findings = [], []
    for group in (1, 2, 3):
        assignment = json.loads((ROOT / f'entrance-round3-{group}-assignment.json').read_text(encoding='utf-8'))
        records = assignment['records']
        assert assignment.get('count') == len(records), 'round3 assignment count mismatch'
        assignments.append(records)
        data = json.loads((ROOT / f'entrance-round3-{group}-findings.json').read_text(encoding='utf-8'))
        findings.append(data if isinstance(data, list) else data.get('findings', data.get('records', [])))
    root_path = ROOT / 'entrance-round3-root-findings.json'
    latest = json.loads(root_path.read_text(encoding='utf-8')) if root_path.exists() else []
    round3_stats = validate_round3(snapshot, assignments, findings, latest)
    workflow_status = status['parallel_workflow']
    for group, group_findings in enumerate(findings, 1):
        filename = f'entrance-round3-{group}-findings.json'
        assert workflow_status['agent_file_record_counts'].get(filename) == len(group_findings), f'Built census omitted source records: {filename}; rebuild required'
    assert workflow_status['round3_root_browser_reviewed'] == sum(f.get('review_method', 'browser_review') == 'browser_review' for f in latest), 'Built browser-review count is stale'
    assert workflow_status['round3_root_evidence_reviewed'] == sum(f.get('review_method', 'browser_review') == 'evidence_review' for f in latest), 'Built evidence-review count is stale'
    assert unique_ids(snapshot, 'round3 snapshot') <= {r['ID'] for r in rows}, 'round3 snapshot lost from mother list'
    root_reviews += latest
from independent_locations import load_approved_locations, verify_approved_location
approved_locations = load_approved_locations(ROOT / 'entrance-round3-root-locations.json')
from round2_validation import validate_assignment_scope
supplemental_path = ROOT / 'user-followup-assignment.json'
supplemental_assignments = json.loads(supplemental_path.read_text(encoding='utf-8')) if supplemental_path.exists() else []
assert all(r.get('assigned_to') == 'root' and r.get('checked_at') for r in supplemental_assignments)
supplemental_ids = [r['match_id'] for r in supplemental_assignments]
assert len(supplemental_ids) == len(set(supplemental_ids)), 'Duplicate supplemental assignments'
scope_stats = validate_assignment_scope(rows, assigned_ids, root_reviews, stores, supplemental_ids)
store_index = {s['id']: s for s in stores}
row_index = {r['ID']: r for r in rows}
for key, approval in approved_locations.items():
    assert key in store_index and key in row_index, 'Approved location absent from website or mother list'
    verify_approved_location(store_index[key], approval)
    assert [float(row_index[key][k]) for k in ('緯度', '經度')] == approval['coordinates'], 'Census approved coordinate mismatch'
    assert row_index[key]['三公里範圍'] == '範圍內'
for finding in root_reviews:
    if finding.get('invalid_entrance') is True and finding['match_id'] in store_index:
        invalid = {key for url in finding.get('ordering_urls', []) if (key := entrance_key(url))}
        for method in store_index[finding['match_id']].get('ordering', []):
            if any(entrance_key(method.get(field)) in invalid for field in ('url', 'resolvedUrl')):
                assert method.get('active') is False, 'Confirmed invalid entrance is still active'
                assert method.get('verification', {}).get('latestReview', {}).get('status') == 'unavailable'
    if finding.get('qualification') != 'confirmed':
        continue
    store = store_index[finding['match_id']]
    assert all(merchant_url(o['url']) and (not o.get('resolvedUrl') or merchant_url(o['resolvedUrl'])) for o in store['ordering'])
    if store['coordinates']:
        if finding['match_id'] in approved_locations:
            verify_approved_location(store, approved_locations[finding['match_id']])
        else:
            source_id = 'osm-' + store['coordinateSource'].split('openstreetmap.org/')[1].replace('/', '-')
            assert store['coordinates'] == osm_location(raw_osm[source_id]), 'Coordinate attribution mismatch'
        assert in_radius(store['coordinates'])
http_status = '未執行（--offline）'
if '--offline' not in sys.argv:
    response = urllib.request.urlopen("http://127.0.0.1:8081/audit/restaurant-audit.csv", timeout=10)
    assert response.status == 200 and response.read() == content
    http_status = response.status
print(json.dumps({"result": "PASS", "records": len(rows), "preserved_osm_ids": len(source_ids), "within_radius": status["within_radius"], "unlocated": status["unlocated"], "outside_radius": status["outside_radius"], "source_reviewed": status["current_review_count"], "eligible_this_round": len(eligible), "grid_category_tasks": len(matrix), "csv_http_status": http_status, "csv_sha256": hashlib.sha256(content).hexdigest(), **round2_stats, **round3_stats, **scope_stats, 'approved_independent_locations': len(approved_locations)}, ensure_ascii=False))
