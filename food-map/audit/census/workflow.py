"""Explicit five-stage progress; missing evidence is never a completed check."""
import json
import re
from collections import Counter

STAGES = {
    'website_api': '官網API查核', 'maps_ordering': 'Maps訂餐入口查核',
    'official_social': '官方社群查核', 'platform_reverse': '平台反查',
    'reviews_photos': '評論公告照片查核',
}
AREAS = ('north', 'south', 'west', 'north-help')
FIELDS = ['LINE ID', 'LINE ID用途', '點餐模式', '存取限制', '後續查核工作', '平行查核代理',
          'LINE ID線索', '平行研究深度', '五階段查核紀錄', '主代理動態入口複查', '候選入口第二輪', '第二輪原因', '候選入口第三輪', '第三輪原因', *STAGES.values()]


def merge(rows, here, read, combine, csv_write):
    index = {r['ID']: r for r in rows}
    progress, events, assigned = {}, [], set()
    root_browser_ids, round2_browser_ids, round2_evidence_ids = set(), set(), set()
    round3_browser_ids, round3_evidence_ids = set(), set()
    root_findings = []
    file_counts = {}
    context = read('parallel-run-context.json', {})
    for r in rows:
        for field in FIELDS:
            r[field] = '未確認' if field in ('LINE ID', '點餐模式') else ''
        r['主代理動態入口複查'] = '未執行'
        progress[r['ID']] = {s: {'status': 'pending', 'reason': '尚未執行本次五階段查核', 'sources': [], 'checked_at': ''} for s in STAGES}
        if r.get('三公里範圍') == '範圍內' and context.get('website_api_blocked'):
            progress[r['ID']]['website_api'] = {'status': 'blocked', 'reason': context['website_api_blocked'], 'sources': [], 'checked_at': context.get('checked_at', '')}
    for area in AREAS:
        assignment = read(f'parallel-{area}-assignment.json', {})
        entries = assignment if isinstance(assignment, list) else assignment.get('records', assignment.get('assignments', assignment.get('ids', [])))
        for item in entries:
            key = item if isinstance(item, str) else item.get('id', item.get('ID', item.get('match_id')))
            if key in index:
                assigned.add(key)
                index[key]['平行查核代理'] = combine(index[key]['平行查核代理'], area)
    root_files = ('parallel-root-findings.json', 'entrance-round2-root-findings.json', 'entrance-round3-root-findings.json', 'user-followup-findings.json')
    for filename in [f'parallel-{a}-findings.json' for a in AREAS] + [f'entrance-round{round_no}-{n}-findings.json' for round_no in (2, 3) for n in (1, 2, 3)] + list(root_files):
        raw = read(filename, [])
        findings = raw if isinstance(raw, list) else raw.get('findings', raw.get('records', []))
        file_counts[filename] = len(findings)
        for f in findings:
            key = f.get('match_id', f.get('id'))
            if key not in index:
                raise ValueError(f'Unknown workflow ID {key} in {filename}')
            r = index[key]
            for stage, observation in f.get('stages', {}).items():
                if stage not in STAGES or observation.get('status') not in ('pending', 'checked', 'blocked', 'not_applicable'):
                    raise ValueError(f'Invalid stage in {filename}: {stage}')
                if stage == 'website_api' and context.get('website_api_blocked'):
                    observation = dict(observation, reason=context['website_api_blocked'])
                progress[key][stage] = observation
                events.append({'ID': key, '階段': stage, '來源檔案': filename, '紀錄': json.dumps(observation, ensure_ascii=False)})
            for source, target in [('line_id', 'LINE ID'), ('ordering_mode', '點餐模式'), ('access_limits', '存取限制'), ('next_step', '後續查核工作')]:
                value = f.get(source)
                if value:
                    if isinstance(value, list):
                        value = ' | '.join(map(str, value))
                    if source == 'line_id' and value != '未確認':
                        match = re.match(r'@[A-Za-z0-9_.-]+', str(value))
                        if match:
                            if match.group() != value:
                                r['LINE ID用途'] = combine(r['LINE ID用途'], value)
                            value = match.group()
                    r[target] = combine('' if r[target] == '未確認' else r[target], value)
            if f.get('line_id_candidate'):
                r['LINE ID線索'] = combine(r['LINE ID線索'], f['line_id_candidate'])
            r['候選點餐網址'] = combine(r.get('候選點餐網址'), *f.get('ordering_urls', []), f.get('line_url', ''))
            for clue_field in ('candidate_urls', 'returned_candidate_urls', 'result_urls'):
                if f.get('result_scope') == 'batch_pool_unverified':
                    continue  # A batch search pool cannot be assigned to this branch.
                clues = f.get(clue_field, [])
                if isinstance(clues, list):
                    r['候選點餐網址'] = combine(r['候選點餐網址'], *[u for u in clues if isinstance(u, str) and u.startswith(('https://', 'http://'))])
            r['驗證來源'] = combine(r.get('驗證來源'), *f.get('source_urls', []))
            r['本輪查核證據'] = combine(r.get('本輪查核證據'), f.get('evidence', ''))
            r['本輪查核日期'] = combine(r.get('本輪查核日期'), f.get('checked_at', ''))
            r['本輪證據檔案'] = combine(r.get('本輪證據檔案'), filename)
            r['本輪查核代理'] = combine(r.get('本輪查核代理'), filename.removesuffix('-findings.json'))
            depth = f.get('review_method', 'browser_review') if filename in root_files else f.get('research_depth', 'mixed_partial')
            if filename in root_files:
                root_findings.append(f)
                if depth not in ('browser_review', 'evidence_review'):
                    raise ValueError(f'Invalid root review method: {key}: {depth}')
                if f.get('qualification') == 'confirmed' and depth != 'browser_review':
                    raise ValueError(f'Root confirmation requires browser_review: {key}')
                if depth == 'browser_review':
                    root_browser_ids.add(key)
                if filename == 'entrance-round2-root-findings.json':
                    (round2_browser_ids if depth == 'browser_review' else round2_evidence_ids).add(key)
                if filename == 'entrance-round3-root-findings.json':
                    (round3_browser_ids if depth == 'browser_review' else round3_evidence_ids).add(key)
            r['平行研究深度'] = combine(r['平行研究深度'], depth)
            if depth not in ('search_results_only', 'search_failed'):
                r['本輪處理'] = '已查核（結果可能待確認）'
            elif r.get('本輪處理') != '已查核（結果可能待確認）':
                r['本輪處理'] = '已初搜（未完成逐店驗證）'
            # Research alone cannot upgrade or erase a historical service determination.
            if filename.startswith('entrance-round2-'):
                r['候選入口第二輪'] = ('主代理已動態複查' if depth == 'browser_review' else '主代理已複核來源') if filename in root_files else '代理已查來源；動態待主代理'
                r['第二輪原因'] = combine(r.get('第二輪原因'), f.get('evidence', ''), f.get('next_step', ''))
            if filename.startswith('entrance-round3-'):
                r['候選入口第三輪'] = ('主代理已動態複查' if depth == 'browser_review' else '主代理已複核來源') if filename in root_files else '代理已查來源；動態待主代理'
                r['第三輪原因'] = combine(r.get('第三輪原因'), f.get('evidence', ''), f.get('next_step', ''))
            if filename in root_files:
                if depth == 'browser_review':
                    r['主代理動態入口複查'] = f.get('status', '待確認')
                if f.get('qualification') == 'confirmed' and r.get('三公里範圍') == '範圍內':
                    from .build_census import is_line
                    from .publish_workflow import ordering_urls
                    ordering = ordering_urls(f)
                    if not ordering or not f.get('source_urls') or not any(str(f.get(s, '')).startswith('已確認') for s in ('pickup', 'delivery')):
                        raise ValueError(f'Insufficient root evidence: {key}')
                    r['本輪納入判定'] = 'confirmed'
                    r['驗證狀態'] = f['status']
                    r['官方點餐網址'] = combine(*[u for u in ordering if not is_line(u)])
                    r['LINE 點餐網址'] = combine(*[u for u in ordering if is_line(u)])
                    for source, target in [('pickup', '是否支援自取'), ('delivery', '是否支援店家外送'), ('system', '點餐系統名稱'), ('service_fee', '額外服務費'), ('delivery_fee', '外送費'), ('min_order', '最低消費')]:
                        if f.get(source):
                            r[target] = f[source]
    from .round2_validation import independent_location_gaps, LOCATION_GAP_REASON
    location_gaps = independent_location_gaps(rows, assigned, root_findings, read('../../stores.json', {}).get('stores', []))
    for r in rows:
        if r['ID'] in location_gaps:
            r['地址或定位疑義'] = combine(r.get('地址或定位疑義'), LOCATION_GAP_REASON)
            r['本輪納入判定'] = 'pending'
            r['驗證狀態'] = combine(r.get('驗證狀態'), '待確認範圍：' + LOCATION_GAP_REASON)
        stages = progress[r['ID']]
        for key, label in STAGES.items():
            r[label] = stages[key]['status']
        r['五階段查核紀錄'] = json.dumps(stages, ensure_ascii=False)
        if not r['後續查核工作']:
            r['後續查核工作'] = '按五階段順序逐店查核；無法存取記錄限制後續查其他來源'
        r['查核狀態'] = r['驗證狀態']
        r['線上自取'] = r.get('是否支援自取', '未確認')
        r['店家外送'] = r.get('是否支援店家外送', '未確認')
    csv_write(here / 'workflow-stage-events.csv', events, ['ID', '階段', '來源檔案', '紀錄'])
    queue = [r for r in rows if r.get('三公里範圍') == '範圍內' and r.get('候選點餐網址') and (r['主代理動態入口複查'] == '未執行' or not r['主代理動態入口複查'].startswith('已確認'))]
    csv_write(here / 'dynamic-review-queue.csv', queue, ['ID', '店家名稱', '地址', '候選點餐網址', '平行查核代理', '主代理動態入口複查', '候選入口第二輪', '第二輪原因', '候選入口第三輪', '第三輪原因', '後續查核工作', '本輪納入判定'])
    scope = [r for r in rows if r.get('三公里範圍') == '範圍內']
    researched = sum('parallel-' in r.get('本輪證據檔案', '') for r in scope)
    return {'assigned_records': len(assigned), 'current_in_scope_records': len(scope),
            'changed_scope_ids': sorted(location_gaps),
            'changed_scope_report': [{'id': key, 'previous_scope': '範圍內（凍結分派）', 'current_scope': '未定位', 'reason': LOCATION_GAP_REASON} for key in sorted(location_gaps)],
            'frozen_assigned_researched_records': sum(r['ID'] in assigned and 'parallel-' in r.get('本輪證據檔案', '') for r in rows),
            'researched_records': researched, 'not_researched_records': len(scope)-researched,
            'research_is_partial': True, 'google_api_available_this_run': not bool(context.get('website_api_blocked')),
            'agent_file_record_counts': file_counts,
            'root_dynamic_reviews': len(root_browser_ids),
            'root_dynamic_confirmed': sum(r['主代理動態入口複查'].startswith('已確認') for r in rows),
            'dynamic_candidate_queue_records': len(queue),
            'round2_source_reviewed': sum(bool(r.get('候選入口第二輪')) for r in rows),
            'round2_root_reviewed': len(round2_browser_ids | round2_evidence_ids),
            'round2_root_browser_reviewed': len(round2_browser_ids),
            'round2_root_evidence_reviewed': len(round2_evidence_ids),
            'round3_source_reviewed': sum(bool(r.get('候選入口第三輪')) for r in rows),
            'round3_root_reviewed': len(round3_browser_ids | round3_evidence_ids),
            'round3_root_browser_reviewed': len(round3_browser_ids),
            'round3_root_evidence_reviewed': len(round3_evidence_ids),
            'stage_status_counts': {s: dict(Counter(v[s]['status'] for v in progress.values())) for s in STAGES}}
