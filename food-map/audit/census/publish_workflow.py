"""Publish only main-agent verified merchant services; preserve unrelated stores."""
import csv
import json
import math
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def merchant_url(url):
    if not isinstance(url, str):
        return False
    p = urlparse(url)
    if (p.scheme == 'https' and p.hostname == 'docs.google.com' and not p.username and not p.password
            and re.fullmatch(r'/forms/d/(?:e/)?[A-Za-z0-9_-]+/viewform', p.path)):
        return True
    blocked = ('ubereats.com', 'foodpanda.com', 'foodpanda.com.tw', 'google.com', 'google.com.tw', 'goo.gl')
    return p.scheme == 'https' and bool(p.hostname) and not p.username and not p.password and not any(p.hostname == h or p.hostname.endswith('.'+h) for h in blocked)


def ordering_urls(finding):
    resolved = finding.get('resolvedUrl') or finding.get('resolved_url')
    if resolved and not merchant_url(resolved):
        return []
    return [u for u in finding.get('ordering_urls', []) if merchant_url(u)]


def osm_location(element):
    location = element.get('center', element)
    if all(isinstance(location.get(k), (int, float)) for k in ('lat', 'lon')):
        return [location['lat'], location['lon']]
    return None


def in_radius(coords):
    a, b, x, y = map(math.radians, (24.982899, 121.541351, *coords))
    h = math.sin((x-a)/2)**2 + math.cos(a)*math.cos(x)*math.sin((y-b)/2)**2
    return 6371008.8*2*math.atan2(math.sqrt(h), math.sqrt(max(0, 1-h))) <= 3000


def new_store_identity(finding, row):
    """Use explicitly checked branch/address only for a newly published store."""
    return dict(name=finding['name'], branch=finding.get('branch') or None,
                address=finding.get('address') or row['地址'])


def entrance_key(url):
    """Compare the reviewed endpoint without its non-routing fragment."""
    if not isinstance(url, str):
        return None
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ('https', 'http') or not parsed.hostname:
            return None
        return (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip('/'), parsed.query)
    except ValueError:
        return None


def disable_invalid_entrances(store, finding):
    """Suspend only specifically reviewed URLs while retaining dated history."""
    if finding.get('invalid_entrance') is not True:
        return 0
    invalid = {key for url in finding.get('ordering_urls', []) if (key := entrance_key(url))}
    if not invalid or not finding.get('checked_at') or not finding.get('evidence'):
        raise ValueError(f"Incomplete invalid-entrance evidence: {finding.get('match_id')}")
    count = 0
    for method in store.get('ordering', []):
        if not any(entrance_key(method.get(field)) in invalid for field in ('url', 'resolvedUrl')):
            continue
        method['active'] = False
        # The earlier evidence/date and service claims remain a historical record.
        verification = method.setdefault('verification', {})
        verification['latestReview'] = dict(status='unavailable', checkedAt=finding['checked_at'],
            evidence=finding['evidence'], sources=finding.get('source_urls', []))
        count += 1
    return count


def display_notes(finding):
    """Keep customer notes useful without exposing transient audit interactions."""
    if isinstance(finding.get('public_notes'), str) and finding['public_notes'].strip():
        return finding['public_notes'].strip()
    services = [label for field, label in [('pickup', '線上點餐自取'), ('delivery', '店家外送')]
                if finding.get(field, '').startswith('已確認')]
    return '支援' + '、'.join(services) + '。實際可用時間與商品庫存依門市為準。'


def update_ordering_review(store, finding):
    """Refresh present-tense notes without changing service or entrance history."""
    previous = store.get('notes')
    notes = display_notes(finding)
    if previous and previous != notes:
        history = store.setdefault('previousNotes', [])
        if previous not in history:
            history.append(previous)
    store['notes'] = notes
    store['latestOrderingReview'] = dict(status='confirmed', checkedAt=finding['checked_at'],
        evidence=finding['evidence'], sources=finding['source_urls'])
    if 'valid_until' in finding:
        reviewed = {entrance_key(url) for url in ordering_urls(finding)}
        for method in store.get('ordering', []):
            if entrance_key(method.get('url')) in reviewed:
                method['validUntil'] = finding['valid_until']


def main():
    with (HERE / 'master-census.csv').open(encoding='utf-8-sig') as stream:
        rows = {r['ID']: r for r in csv.DictReader(stream)}
    findings = json.loads((HERE / 'parallel-root-findings.json').read_text(encoding='utf-8'))
    for name in ('entrance-round2-root-findings.json', 'entrance-round3-root-findings.json', 'user-followup-findings.json'):
        extra = HERE / name
        if extra.exists():
            findings += json.loads(extra.read_text(encoding='utf-8'))
    # Later rounds supersede earlier findings for the same store, including pending.
    findings = list({f['match_id']: f for f in findings}.values())
    path = ROOT / 'stores.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    osm = json.loads((HERE.parent / 'osm-restaurants.json').read_text(encoding='utf-8'))
    locations = {f"osm-{e['type']}-{e['id']}": osm_location(e) for e in osm['elements']}
    existing = {s['id']: s for s in data['stores']}
    try:
        from .independent_locations import approved_locations
    except ImportError:
        from independent_locations import approved_locations
    location_records = []
    for location_name in ('entrance-round3-root-locations.json', 'user-followup-root-locations.json'):
        location_path = HERE / location_name
        if location_path.exists():
            location_records += json.loads(location_path.read_text(encoding='utf-8-sig'))
    approved = approved_locations(location_records)
    for key, location in approved.items():
        if key in existing:
            existing[key].update(coordinates=location['coordinates'], coordinateSource=location['coordinateSource'])
    ids = {s['id'] for s in data['stores']}
    added, disabled = [], []
    for f in findings:
        key = f['match_id']
        if f.get('qualification') == 'confirmed' and f.get('review_method', 'browser_review') != 'browser_review':
            raise ValueError(f'Publication requires browser_review: {key}')
        if f.get('invalid_entrance') is True:
            if key in existing:
                count = disable_invalid_entrances(existing[key], f)
                if count:
                    disabled.append(dict(id=key, entrances=count))
            continue
        if f.get('qualification') != 'confirmed':
            continue
        row = rows[key]
        services = [service for field, service in [('pickup', 'pickup'), ('delivery', 'store-delivery')] if f.get(field, '').startswith('已確認')]
        safe_ordering = ordering_urls(f)
        if not services or not safe_ordering or not f.get('source_urls') or not f.get('evidence') or not f.get('checked_at'):
            raise ValueError(f'Missing verification: {key}')
        if 'valid_until' in f:
            try:
                valid_until = date.fromisoformat(f['valid_until'])
                if valid_until.isoformat() != f['valid_until']:
                    raise ValueError('Noncanonical date')
            except (TypeError, ValueError):
                raise ValueError(f'Invalid seasonal entrance expiry: {key}')
        if key in existing:
            update_ordering_review(existing[key], f)
        if row['三公里範圍'] != '範圍內' or row['本輪納入判定'] != 'confirmed':
            continue
        # Existing OSM identifiers give an independent coordinate source.
        osm_id = next((v for v in row.get('原始OSM_ID', '').split(' | ') if v.startswith('osm-')), None)
        if not osm_id and key.startswith('osm-'):
            osm_id = key
        # Census coordinates may have been revised from a different source.
        # Read the actual OSM snapshot instead of relabeling those numbers.
        coords = approved[key]['coordinates'] if key in approved else locations.get(osm_id)
        if coords and not in_radius(coords):
            raise ValueError(f'Independent coordinates outside radius: {key}')
        coordinate_source = approved[key]['coordinateSource'] if key in approved else ('https://www.openstreetmap.org/' + osm_id.removeprefix('osm-').replace('-', '/', 1) if coords else None)
        if key in ids:
            existing[key]['coordinates'] = coords
            existing[key]['coordinateSource'] = coordinate_source
            continue
        category = row.get('餐飲類型') or '其他餐飲'
        data['stores'].append(dict(
            id=key, **new_store_identity(f, row), category=category, categories=[category],
            coordinates=coords, coordinateSource=coordinate_source, sources=f['source_urls'], verifiedAt=f['checked_at'],
            services=services, notes=display_notes(f), deliveryNotes=f.get('delivery_fee', '未確認'),
            ordering=[dict(label='官方線上點餐', type='website', url=safe_ordering[0], services=services,
                serviceScope='store', source=f['source_urls'][0], verifiedAt=f['checked_at'],
                **({'validUntil': f['valid_until']} if 'valid_until' in f else {}),
                verification=dict(method='browser', checkedAt=f['checked_at'], scope='store', pageExists=True, evidence=f['evidence']))]))
        ids.add(key)
        added.append(key)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'added': added, 'disabled': disabled, 'website_stores': len(data['stores'])}, ensure_ascii=False))


if __name__ == '__main__':
    main()
