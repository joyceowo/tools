"""Only the designated main-agent approval file can supply new independent locations."""
import json
import math
import re
from datetime import date
from urllib.parse import urlparse


def approved_locations(records):
    if not isinstance(records, list):
        raise ValueError('Main-agent location approvals must be a list')
    approved = {}
    for item in records:
        key = item.get('match_id')
        coords = item.get('coordinates')
        source = urlparse(item.get('coordinateSource', ''))
        kind = item.get('source_kind')
        valid_source = (kind == 'government_address' and (source.hostname or '').endswith('.gov.tw')) or (
            kind == 'openstreetmap' and source.hostname == 'www.openstreetmap.org'
            and re.fullmatch(r'/(node|way|relation)/[1-9][0-9]*', source.path))
        identities = item.get('identity_sources')
        try:
            valid_date = date.fromisoformat(item.get('checked_at', '')).isoformat() == item['checked_at']
        except (TypeError, ValueError, KeyError):
            valid_date = False
        if (not isinstance(key, str) or not key or key in approved or item.get('qualification') != 'confirmed'
                or not isinstance(coords, list) or len(coords) != 2
                or not all(type(v) in (int, float) and math.isfinite(v) for v in coords)
                or abs(coords[0]) > 90 or abs(coords[1]) > 180
                or source.scheme != 'https' or source.username or source.password or not valid_source
                or not isinstance(identities, list) or not identities
                or not all(isinstance(u, str) and urlparse(u).scheme == 'https' and urlparse(u).hostname for u in identities)
                or not isinstance(item.get('license'), str) or not item['license'].strip()
                or not isinstance(item.get('evidence'), str) or not item['evidence'].strip() or not valid_date):
            raise ValueError(f'Invalid main-agent independent location evidence: {key}')
        a, b, x, y = map(math.radians, (24.982899, 121.541351, *coords))
        h = math.sin((x-a)/2)**2 + math.cos(a)*math.cos(x)*math.sin((y-b)/2)**2
        if 6371008.8*2*math.atan2(math.sqrt(h), math.sqrt(max(0, 1-h))) > 3000:
            raise ValueError(f'Approved independent location outside radius: {key}')
        approved[key] = item
    return approved


def load_approved_locations(path):
    return approved_locations(json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else [])


def verify_approved_location(store, approval):
    assert store['coordinates'] == approval['coordinates'], 'Approved coordinate mismatch'
    assert store['coordinateSource'] == approval['coordinateSource'], 'Approved coordinate attribution mismatch'
