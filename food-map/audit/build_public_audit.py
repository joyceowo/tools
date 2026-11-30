"""Publish a compact, coordinate-free search index from the final audit CSV.

This projection never edits the census or promotes a candidate ordering service.
Run after build_census/workflow have finished merging the evidence.
"""
import csv
import hashlib
import json
import re
import math
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime, timezone, timedelta, date


def clean(value):
    value = str(value or '').strip()
    # CSV formula protection is a transport escape, not part of a LINE ID.
    return value[1:] if value.startswith("'@") else value


def links(*values):
    result = []
    for value in values:
        for item in clean(value).split(' | '):
            try:
                url = urlsplit(item)
                if url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password:
                    continue
            except ValueError:
                continue
            if item not in result:
                result.append(item)
    return result


def project(row):
    status = row.get('本輪納入判定', 'pending')
    if status not in ('confirmed', 'pending', 'excluded'):
        status = 'pending'
    reason = clean(row.get('後續查核工作') or row.get('存取限制') or row.get('地址或定位疑義') or row.get('下一步'))
    if not reason or reason == '未確認':
        reason = '尚未取得可核對本分店商品、取餐方式及有效日期時間的完整證據。' if status == 'pending' else '詳細判定依下列查核來源；未記錄額外說明。'
    date = re.findall(r'\d{4}-\d{2}-\d{2}', row.get('本輪查核日期') or row.get('查核日期', ''))
    line_id = clean(row.get('LINE ID'))
    if line_id == '未確認':
        line_id = ''
    line_candidates = clean(row.get('LINE ID線索'))
    sources = links(row.get('驗證來源'), row.get('來源網址'))
    # Only fields explicitly reserved for approved ordering sources get this label.
    approved = links(row.get('官方點餐網址'), row.get('LINE 點餐網址')) if status == 'confirmed' else []
    candidates = links(row.get('候選點餐網址'))
    line_links = [u for u in links(row.get('LINE 點餐網址'), *candidates) if urlsplit(u).hostname in ('line.me', 'page.line.me', 'lin.ee', 'liff.line.me')]
    return {
        'id': row['ID'], 'name': clean(row.get('店家名稱')) or '未命名餐飲點',
        'aliases': list(dict.fromkeys(part.strip() for part in clean(row.get('店家別名')).split('|') if part.strip())),
        'branch': clean(row.get('分店')), 'address': clean(row.get('地址')),
        'shared_address_ids': [v.strip() for v in clean(row.get('同址待核ID')).split('|') if v.strip()],
        'status': status, 'status_detail': clean(row.get('驗證狀態') or row.get('查核狀態')) or '待確認',
        'qualification_status': 'qualified' if status == 'confirmed' else 'pending',
        'qualification_reason': '尚未取得足夠證據確認店家直接訂餐入口，保留待確認並接續查核。' if status == 'pending' else '',
        'line_id': line_id, 'line_id_clue': line_candidates,
        'reason': reason, 'checked_at': max(date) if date else '',
        'scope': clean(row.get('三公里範圍')) or '未定位',
        'website_listed': status == 'confirmed' and row.get('網站收錄') == '是',
        'official_sources': approved, 'sources': sources,
        'line_links': line_links,
    }


def apply_line_review(record, review):
    """Apply the user's LINE-contact criterion without asserting autonomous checkout."""
    if not review or record['status'] == 'excluded':
        return record
    result = dict(record, line_account_review=review)
    if review.get('status') == 'confirmed':
        u = urlsplit(review.get('url', ''))
        owner_reply = review.get('owner_reply_provided_id') is True and bool(links(review.get('owner_reply_source')))
        public_profile = all(review.get(k) is True for k in ('account_exists', 'identity_matched', 'public_profile_visible'))
        if not (review.get('review_method') == 'browser_review'
                and (owner_reply or public_profile)
                and re.fullmatch(r'@[a-zA-Z0-9._-]+', review.get('line_id', ''))
                and re.fullmatch(r'\d{4}-\d{2}-\d{2}', review.get('checked_at', ''))
                and u.scheme == 'https' and u.hostname in ('page.line.me', 'line.me', 'lin.ee')
                and not u.username and not u.password and review.get('sources') and review.get('evidence')):
            raise ValueError(f"Incomplete LINE account review: {record['id']}")
        result.update(autonomous_ordering_status=record['status'], status='confirmed',
                      qualification_status='qualified', qualification_reason='',
                      line_entry_confirmed=True, line_id=review['line_id'],
                      line_entry_basis='owner_reply' if owner_reply else 'public_profile',
                      status_detail='已確認訂餐入口（店家回覆提供LINE ID）' if owner_reply else '已確認LINE訂餐入口（帳號及店家身分已核實）',
                      reason=('依使用者指定標準：店家回覆提供LINE ID即列已確認訂餐入口；未另確認帳號目前有效性。' if owner_reply else '依使用者指定標準收錄有效官方LINE入口。')+'訂單、取餐方式與費用需由店家回覆確認，自助功能尚未驗證。',
                      checked_at=review['checked_at'], website_listed=True,
                      official_sources=list(dict.fromkeys([*record['official_sources'], review['url']])))
    elif review.get('reason'):
        result.update(reason=review['reason'], checked_at=review['checked_at'])
    return result


def apply_saved_store(record, store):
    """Keep public qualification aligned with already accepted direct entrances."""
    if not store:
        return record
    def safe_direct(url):
        try:
            u = urlsplit(url)
            if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password:
                return False
            blocked = ('ubereats.com', 'uber.com', 'foodpanda.com', 'foodpanda.com.tw', 'google.com', 'google.com.tw', 'goo.gl')
            form = u.scheme == 'https' and u.hostname == 'docs.google.com' and re.fullmatch(r'/forms/d/(?:e/)?[A-Za-z0-9_-]+/viewform', u.path)
            return bool(form or not any(u.hostname == h or u.hostname.endswith('.'+h) for h in blocked))
        except (TypeError, ValueError):
            return False
    today = datetime.now(timezone(timedelta(hours=8))).date()
    accepted = []
    for method in store.get('ordering', []):
        if method.get('active') is False or not any(s in ('pickup', 'store-delivery') for s in method.get('services', [])):
            continue
        if 'validUntil' in method:
            try:
                expiry = date.fromisoformat(method['validUntil'])
                if expiry.isoformat() != method['validUntil'] or expiry < today:
                    continue
            except (ValueError, TypeError):
                continue
        if not safe_direct(method.get('url')) or method.get('resolvedUrl') and not safe_direct(method['resolvedUrl']):
            continue
        if re.search(r'foodpanda|ubereats|uber\s*eats|熊貓', method.get('label', ''), re.I):
            continue
        accepted.append(method['url'])
    if not accepted:
        if record['qualification_status'] == 'qualified':
            return dict(record, status='pending', qualification_status='pending', ordering=[], website_listed=False,
                        qualification_reason='既有入口已停用、到期或不符合直接訂餐條件，需重新查核。')
        return record
    return dict(record, status='confirmed', qualification_status='qualified', qualification_reason='',
                ordering=[m for m in store.get('ordering', []) if m.get('url') in accepted],
                status_detail='符合：已有店家直接受理的自取／外送訂餐入口',
                reason='沿用網站已收錄且仍有效的店家直接訂餐入口；排除Uber Eats、foodpanda。費用與可訂時段依店家頁面確認。',
                official_sources=list(dict.fromkeys([*record['official_sources'], *accepted])), website_listed=True)


def write_registry(records, rows, here, provenance):
    """Reconcile evidence into the persistent master, then derive its CSV export."""
    from qualification_registry import reconcile, save, LABELS
    raw = {r['ID']: r for r in rows}
    def identity_key(name, branch, address):
        norm = lambda v: re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', str(v or '')).lower())
        address = re.sub(r'^\d{3,6}', '', str(address or '').strip())
        return '|'.join(map(norm, (name, branch, address))) if norm(name) and norm(address) else ''
    incoming = []
    for r in records:
        original = raw[r['id']]
        stage = original.get('本輪處理', '')
        try:
            stages = json.loads(original.get('五階段查核紀錄') or '{}')
        except (TypeError, ValueError):
            stages = {}
        urls = links(original.get('官方網站線索'), original.get('候選點餐網址'), original.get('官方點餐網址'), original.get('LINE 點餐網址'), *r['official_sources'], *r['line_links'])
        keys = [identity_key(n, r['branch'], r['address']) for n in [r['name'], *r['aliases']]]
        incoming.append(dict(r, category=clean(original.get('餐飲類型')) or '其他',
                             reason=r['qualification_reason'] or r['reason'], review_reason=r['reason'],
                             reviewed=stage.startswith(('已查核','已初搜')) and bool(original.get('本輪查核日期')),
                             review_stage=stage, known_urls=urls, identity_keys=list(dict.fromkeys(k for k in keys if k)),
                             scope_excluded=r['scope']=='範圍外',
                             workflow={'source_stage':stage, 'stages':stages,
                                       'completed_steps':[key for key,value in stages.items() if value.get('status') in ('checked','not_applicable')],
                                       'next_step':clean(original.get('後續查核工作')) or '接續查核官方點餐入口、店家回覆LINE ID及尚缺證據。'}))
    path = here / 'qualification-registry.json'
    previous = json.loads(path.read_text('utf-8')) if path.exists() else {}
    registry = reconcile(previous, incoming)
    for r in registry:
        q = r['qualification_status']
        r['status'] = {'qualified':'confirmed','pending':'pending','confirmed_unqualified':'confirmed_unqualified'}[q]
        r['qualification_reason'] = r['reason']
        r['website_listed'] = q == 'qualified'
        if q == 'pending':
            r['status_detail'] = '待確認：證據不足或查核未完成，尚不能判定不符合。'
        elif q == 'confirmed_unqualified':
            r['status_detail'] = '已確認不符合：有店家聲明或官方公告作為依據。'
    payload = dict(schema_version=2, role='authoritative_qualification_master',
                   evidence_csv_sha256=provenance['source_sha256'],
                   line_review_sha256=provenance['line_review_sha256'], stores_source_sha256=provenance['stores_source_sha256'],
                   count=len(registry), qualification_counts={state:sum(r['qualification_status']==state for r in registry) for state in LABELS}, records=registry)
    save(path, payload)
    with (here / 'qualification-registry.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['店家ID','店名','分店','地址','判定','原因','最後查核日期','查核階段','下一步','後續規則','來源'])
        for r in registry:
            values = [r['id'],r['name'],r.get('branch',''),r.get('address',''),LABELS[r['qualification_status']],r['reason'],r.get('decision_checked_at') or r.get('checked_at',''),r.get('review_stage',''),r.get('workflow',{}).get('next_step',''),r['recheck_policy'],' | '.join(r.get('sources',[]))]
            writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in values])
    return registry


def map_candidates(rows, osm, approval_groups, line_reviews=None, saved_stores=None, canonical_records=None):
    """Coordinates come only from the original exact OSM ID or root approvals.

    Master CSV latitude/longitude and Google pins are deliberately never read.
    Identity-similar nodes remain separate IDs until a root review resolves them.
    """
    from census.independent_locations import approved_locations
    approvals = {}
    for group in approval_groups:
        for key, item in approved_locations(group).items():
            if key in approvals and approvals[key]['coordinates'] != item['coordinates']:
                raise ValueError(f'Conflicting approved coordinates: {key}')
            approvals[key] = item
    points = {}
    for item in osm.get('elements', []):
        point = item.get('center', item)
        c = [point.get('lat'), point.get('lon')]
        if all(type(v) in (int, float) and math.isfinite(v) for v in c) and abs(c[0]) <= 90 and abs(c[1]) <= 180:
            key = f"osm-{item['type']}-{item['id']}"
            points[key] = (c, f"https://www.openstreetmap.org/{item['type']}/{item['id']}")
    result = []
    canonical = {r['id']:r for r in canonical_records} if canonical_records is not None else {}
    known_ids = {r['ID'] for r in rows}
    projection_rows = [*rows, *({'ID':key} for key in canonical if key not in known_ids)]
    for row in projection_rows:
        r = canonical.get(row['ID']) or apply_line_review(apply_saved_store(project(row), (saved_stores or {}).get(row['ID'])), (line_reviews or {}).get(row['ID']))
        if canonical_records is None and r['status'] == 'excluded':
            continue
        c, source, kind = None, None, None
        if r['id'] in approvals:
            item = approvals[r['id']]
            c, source, kind = item['coordinates'], item['coordinateSource'], item['source_kind']
        elif r['id'] in points:
            c, source = points[r['id']]
            kind = 'openstreetmap'
        categories = clean(row.get('餐飲分類') or row.get('餐飲類型') or r.get('category')).split(' | ')
        categories = [{'麵店':'麵食','飲料店':'飲料'}.get(v,v) for v in categories if v]
        result.append(dict(r, coordinates=c, coordinateSource=source, coordinateSourceKind=kind,
                           categories=categories, category=categories[0] if categories else '其他',
                           possibleDuplicateIds=[v.strip() for v in clean(row.get('疑似重複ID')).split('|') if v.strip()]))
    return result


def build(source=None, destination=None):
    here = Path(__file__).resolve().parent
    source = Path(source) if source else here / 'restaurant-audit.csv'
    destination = Path(destination) if destination else here.parent / 'audit-records.json'
    content = source.read_bytes()
    review_path = here / 'census/line-account-reviews.json'
    review_bytes = review_path.read_bytes() if source.resolve() == (here / 'restaurant-audit.csv').resolve() and review_path.exists() else b''
    reviews = {r['id']: r for r in json.loads(review_bytes).get('reviews', [])} if review_bytes else {}
    store_path = here.parent / 'stores.json'
    store_bytes = store_path.read_bytes() if source.resolve() == (here / 'restaurant-audit.csv').resolve() and store_path.exists() else b''
    stores = {s['id']: s for s in json.loads(store_bytes).get('stores', [])} if store_bytes else {}
    with source.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
        records = [apply_line_review(apply_saved_store(project(row), stores.get(row['ID'])), reviews.get(row['ID'])) for row in rows]
    if len({r['id'] for r in records}) != len(records):
        raise ValueError('Duplicate public audit IDs')
    records.sort(key=lambda r: (r['name'], r['address'], r['id']))
    data = {'schema_version': 1, 'source': 'audit/restaurant-audit.csv',
            'source_sha256': hashlib.sha256(content).hexdigest(),
            'line_review_sha256': hashlib.sha256(review_bytes).hexdigest() if review_bytes else None,
            'stores_source_sha256': hashlib.sha256(store_bytes).hexdigest() if store_bytes else None,
            'count': len(records), 'status_counts': dict(Counter(r['status'] for r in records)),
            'checked_at': max((r['checked_at'] for r in records), default=''),
            'records': records}
    production = source.resolve() == (here / 'restaurant-audit.csv').resolve()
    if production:
        records = write_registry(records, rows, here, data)
        data.update(source='audit/qualification-registry.json', evidence_csv_sha256=data['source_sha256'],
                    source_sha256=hashlib.sha256((here/'qualification-registry.json').read_bytes()).hexdigest(),
                    records=records, count=len(records),
                    status_counts=dict(Counter(r['status'] for r in records)),
                    qualification_counts={state:sum(r['qualification_status']==state for r in records) for state in ('qualified','pending','confirmed_unqualified')})
    temporary = destination.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    temporary.replace(destination)
    # Only the default production build emits the independent map projection.
    if source.resolve() == (here / 'restaurant-audit.csv').resolve():
        def read(path, default):
            return json.loads(path.read_text('utf-8-sig')) if path.exists() else default
        candidates = map_candidates(rows, read(here / 'osm-restaurants.json', {}), [
            read(here / 'census/entrance-round3-root-locations.json', []),
            read(here / 'census/user-followup-root-locations.json', []),
        ], reviews, stores, records)
        path = here.parent / 'map-candidates.json'
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps({'schema_version':1, 'source_sha256':data['source_sha256'], 'line_review_sha256':data['line_review_sha256'], 'stores_source_sha256':data['stores_source_sha256'], 'count':len(candidates), 'records':candidates}, ensure_ascii=False, separators=(',', ':'))+'\n', encoding='utf-8')
        temp.replace(path)
    return data


if __name__ == '__main__':
    data = build()
    print(json.dumps({k: v for k, v in data.items() if k != 'records'}, ensure_ascii=False))
