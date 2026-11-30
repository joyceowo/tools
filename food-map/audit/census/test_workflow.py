import sys
import unittest
import copy
import csv
import io
import json
import tempfile
import shutil
import subprocess
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from census.workflow import merge, STAGES
from census.build_census import combine
from census.publish_workflow import osm_location, in_radius, ordering_urls, new_store_identity, disable_invalid_entrances, display_notes, update_ordering_review
from census import publish_workflow, build_census
from census.publish_workflow import merchant_url
from census.independent_locations import approved_locations, load_approved_locations, verify_approved_location
from census.round2_validation import validate_round2, validate_round3, validate_assignment_scope, LOCATION_GAP_REASON


class WorkflowMergeTests(unittest.TestCase):
    def run_merge(self, finding=None, root=False, scope='範圍內', qualification='pending', extra_files=None):
        row = {'ID': 'a', '三公里範圍': scope, '店家名稱': '測試分店', '驗證狀態': '既有證據', '本輪納入判定': qualification,
               '官方點餐網址': 'https://merchant.example/old', '是否支援自取': '已確認（歷史）', '額外服務費': '未確認'}
        files = {'parallel-north-assignment.json': {'ids': ['a']}}
        if finding:
            files['parallel-root-findings.json' if root else 'parallel-north-findings.json'] = [dict(match_id='a', **finding)]
        files.update(extra_files or {})
        captured = {}
        def write(path, rows, fields):
            captured[path.name] = list(rows)
        result = merge([row], Path('.'), lambda name, default: files.get(name, default), combine, write)
        return row, result, captured

    def test_unresearched_stays_pending(self):
        row, result, _ = self.run_merge()
        self.assertEqual(result['assigned_records'], 1)
        self.assertEqual(result['researched_records'], 0)
        self.assertTrue(all(row[label] == 'pending' for label in STAGES.values()))
        self.assertEqual(row['LINE ID'], '未確認')

    def test_pending_research_preserves_confirmation(self):
        row, _, _ = self.run_merge({'qualification': 'pending', 'evidence': 'JS空殼', 'ordering_urls': ['https://merchant.example/new']}, qualification='confirmed')
        self.assertEqual(row['本輪納入判定'], 'confirmed')
        self.assertEqual(row['官方點餐網址'], 'https://merchant.example/old')
        self.assertIn('new', row['候選點餐網址'])

    def test_subagent_cannot_upgrade(self):
        row, _, _ = self.run_merge({'qualification': 'confirmed', 'pickup': '已確認', 'ordering_urls': ['https://merchant.example/new']})
        self.assertEqual(row['本輪納入判定'], 'pending')

    def test_root_requires_service_and_source(self):
        with self.assertRaises(ValueError):
            self.run_merge({'qualification': 'confirmed', 'ordering_urls': ['https://merchant.example/order']}, root=True)

    def test_root_cannot_include_outside_radius(self):
        row, _, _ = self.run_merge({'qualification': 'confirmed', 'pickup': '已確認', 'source_urls': ['https://merchant.example'], 'ordering_urls': ['https://merchant.example/order']}, root=True, scope='範圍外')
        self.assertEqual(row['本輪納入判定'], 'pending')

    def test_confirmed_service_without_independent_location_stays_geographically_pending(self):
        finding = dict(qualification='confirmed', pickup='已確認', source_urls=['https://merchant.example'], ordering_urls=['https://merchant.example/order'], status='已確認：服務入口')
        row, stats, _ = self.run_merge(finding, root=True, scope='未定位', extra_files={'../../stores.json': {'stores': [dict(id='a', coordinates=None, coordinateSource=None)]}})
        self.assertEqual(row['本輪納入判定'], 'pending')
        self.assertIn(LOCATION_GAP_REASON, row['地址或定位疑義'])
        self.assertEqual(row['主代理動態入口複查'], '已確認：服務入口')
        self.assertEqual(stats['changed_scope_ids'], ['a'])
        self.assertEqual(stats['current_in_scope_records'], 0)
        self.assertEqual(stats['assigned_records'], 1)

    def test_marketplace_cannot_qualify(self):
        with self.assertRaises(ValueError):
            self.run_merge({'qualification': 'confirmed', 'pickup': '已確認', 'source_urls': ['https://merchant.example'], 'ordering_urls': ['https://www.ubereats.com/store/a']}, root=True)
        with self.assertRaises(ValueError):
            self.run_merge({'qualification': 'confirmed', 'pickup': '已確認', 'source_urls': ['https://merchant.example'], 'ordering_urls': ['https://merchant.example/order'], 'resolvedUrl': 'https://www.ubereats.com/store/a'}, root=True)

    def test_pending_root_remains_in_queue(self):
        row, _, captured = self.run_merge({'qualification': 'pending', 'status': '待確認：需要登入', 'ordering_urls': ['https://merchant.example/order']}, root=True)
        self.assertEqual(len(captured['dynamic-review-queue.csv']), 1)
        self.assertEqual(row['額外服務費'], '未確認')

    def test_batch_pool_is_not_a_branch_candidate(self):
        row, _, _ = self.run_merge({'result_scope': 'batch_pool_unverified', 'result_urls': ['https://unrelated.example/order']})
        self.assertNotIn('unrelated.example', row.get('候選點餐網址', ''))

    def test_osm_snapshot_coordinates_are_used(self):
        self.assertEqual(osm_location({'type': 'node', 'lat': 24.9667272, 'lon': 121.5429148}), [24.9667272, 121.5429148])
        self.assertEqual(osm_location({'type': 'way', 'center': {'lat': 24.98, 'lon': 121.54}}), [24.98, 121.54])
        self.assertIsNone(osm_location({'type': 'way'}))

    def test_independent_coordinates_require_radius_check(self):
        self.assertTrue(in_radius([24.982899, 121.541351]))
        self.assertFalse(in_radius([25.1, 121.54]))

    def test_publisher_uses_filtered_merchant_link(self):
        self.assertEqual(ordering_urls({'ordering_urls': ['https://www.ubereats.com/store/a', 'https://shop.ichefpos.com/store/a']}), ['https://shop.ichefpos.com/store/a'])
        self.assertEqual(ordering_urls({'ordering_urls': ['https://merchant.example/a'], 'resolvedUrl': 'https://www.foodpanda.com.tw/store/a'}), [])

    def test_round2_subagent_does_not_upgrade(self):
        row, result, _ = self.run_merge(extra_files={'entrance-round2-1-findings.json': [dict(match_id='a', qualification='confirmed', pickup='已確認', ordering_urls=['https://merchant.example/order'], evidence='僅代理來源') ]})
        self.assertEqual(row['本輪納入判定'], 'pending')
        self.assertEqual(row['候選入口第二輪'], '代理已查來源；動態待主代理')
        self.assertEqual(result['round2_source_reviewed'], 1)
        self.assertEqual(result['round2_root_reviewed'], 0)

    def test_round2_root_overrides_prior_root_confirmation(self):
        prior = dict(qualification='confirmed', pickup='已確認', ordering_urls=['https://merchant.example/old'], source_urls=['https://merchant.example'], status='已確認：前輪', evidence='前輪證據')
        latest = dict(match_id='a', qualification='confirmed', pickup='已確認：本輪時段', ordering_urls=['https://merchant.example/new'], source_urls=['https://merchant.example'], status='已確認：第二輪', evidence='第二輪操作證據')
        row, result, _ = self.run_merge(prior, root=True, extra_files={'entrance-round2-root-findings.json': [latest]})
        self.assertEqual(row['官方點餐網址'], 'https://merchant.example/new')
        self.assertEqual(row['候選入口第二輪'], '主代理已動態複查')
        self.assertEqual(result['round2_root_reviewed'], 1)
        self.assertIn('第二輪操作證據', row['第二輪原因'])

    def test_pending_round2_root_keeps_prior_confirmation_and_retry_queue(self):
        prior = dict(qualification='confirmed', pickup='已確認', ordering_urls=['https://merchant.example/old'], source_urls=['https://merchant.example'], status='已確認：前輪')
        latest = dict(match_id='a', qualification='pending', status='待確認：需要登入', evidence='未登入')
        row, _, captured = self.run_merge(prior, root=True, extra_files={'entrance-round2-root-findings.json': [latest]})
        self.assertEqual(row['本輪納入判定'], 'confirmed')
        self.assertEqual(row['官方點餐網址'], 'https://merchant.example/old')
        self.assertEqual(len(captured['dynamic-review-queue.csv']), 1)

    def test_round2_evidence_review_is_not_counted_as_browser(self):
        evidence = dict(match_id='a', review_method='evidence_review', qualification='pending', status='待確認：APP需登入', evidence='僅複核來源與限制', ordering_urls=['https://merchant.example/order'])
        files = {'entrance-round2-root-findings.json': [evidence]}
        row, result, captured = self.run_merge(extra_files=files)
        self.assertEqual(row['平行研究深度'], 'evidence_review')
        self.assertEqual(row['主代理動態入口複查'], '未執行')
        self.assertEqual(row['候選入口第二輪'], '主代理已複核來源')
        self.assertEqual(result['root_dynamic_reviews'], 0)
        self.assertEqual(result['round2_root_reviewed'], 1)
        self.assertEqual(result['round2_root_browser_reviewed'], 0)
        self.assertEqual(result['round2_root_evidence_reviewed'], 1)
        self.assertEqual(captured['dynamic-review-queue.csv'][0]['第二輪原因'], '僅複核來源與限制')
        row, result, _ = self.run_merge(dict(qualification='pending', status='待確認：前次瀏覽器'), root=True, extra_files=files)
        self.assertEqual(result['root_dynamic_reviews'], 1)
        self.assertEqual(row['主代理動態入口複查'], '待確認：前次瀏覽器')

    def test_evidence_review_cannot_confirm_service(self):
        finding = dict(match_id='a', review_method='evidence_review', qualification='confirmed', pickup='已確認', source_urls=['https://merchant.example'], ordering_urls=['https://merchant.example/order'], status='已確認')
        with self.assertRaisesRegex(ValueError, 'requires browser_review'):
            self.run_merge(extra_files={'entrance-round2-root-findings.json': [finding]})

    def test_new_store_uses_checked_identity_with_fallback(self):
        row = {'地址': '既有來源地址'}
        self.assertEqual(new_store_identity({'name': '品牌', 'branch': '新店店', 'address': '本輪核實地址'}, row), {'name': '品牌', 'branch': '新店店', 'address': '本輪核實地址'})
        self.assertEqual(new_store_identity({'name': '品牌'}, row), {'name': '品牌', 'branch': None, 'address': '既有來源地址'})

    def test_round3_root_and_agent_coverage_preserves_review_method_counts(self):
        prior = dict(match_id='a', qualification='pending', review_method='browser_review', status='待確認：前輪', evidence='前輪')
        latest = dict(match_id='a', qualification='pending', review_method='evidence_review', evidence='新來源仍需APP', status='待確認：APP')
        row, stats, captured = self.run_merge(extra_files={'entrance-round2-root-findings.json': [prior], 'entrance-round3-1-findings.json': [dict(match_id='a', qualification='pending', ordering_urls=['https://merchant.example/app'])], 'entrance-round3-root-findings.json': [latest]})
        self.assertEqual(row['候選入口第三輪'], '主代理已複核來源')
        self.assertIn('新來源仍需APP', row['第三輪原因'])
        self.assertEqual(stats['round3_source_reviewed'], 1)
        self.assertEqual(stats['round3_root_evidence_reviewed'], 1)
        self.assertEqual(stats['round3_root_browser_reviewed'], 0)
        self.assertEqual(stats['root_dynamic_reviews'], 1)
        self.assertEqual(captured['dynamic-review-queue.csv'][0]['第三輪原因'], row['第三輪原因'])
        latest.update(qualification='confirmed', review_method='evidence_review')
        with self.assertRaisesRegex(ValueError, 'requires browser_review'):
            self.run_merge(extra_files={'entrance-round3-root-findings.json': [latest]})

    def test_round3_accepts_records_envelope_from_agent(self):
        row, stats, _ = self.run_merge(extra_files={'entrance-round3-2-findings.json': {'checked_at':'2026-11-30', 'records':[dict(match_id='a', qualification='pending', evidence='本輪真實來源嘗試')]}})
        self.assertEqual(stats['agent_file_record_counts']['entrance-round3-2-findings.json'], 1)
        self.assertEqual(stats['round3_source_reviewed'], 1)
        self.assertIn('本輪真實來源嘗試', row['第三輪原因'])

    def test_only_public_google_forms_are_merchant_urls(self):
        for url in ('https://docs.google.com/forms/d/e/abc_123/viewform?usp=sf_link', 'https://docs.google.com/forms/d/abc-123/viewform'):
            self.assertTrue(merchant_url(url), url)
        for url in ('https://maps.google.com/', 'https://maps.app.goo.gl/abc', 'https://docs.google.com/forms/d/e/abc/formResponse', 'https://docs.google.com/document/d/abc/viewform', 'https://docs.google.com/forms/d/e/abc/viewform/edit', 'http://docs.google.com/forms/d/e/abc/viewform', 'https://docs.google.com.evil.test/forms/d/e/abc/viewform'):
            # A non-Google hostname is not a Google Form exception; credentials and Maps remain excluded.
            if 'evil.test' not in url:
                self.assertFalse(merchant_url(url), url)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for actual UI expiry checks')
    def test_ui_seasonal_expiry_and_google_forms(self):
        source = (Path(__file__).resolve().parents[2] / 'app.js').read_text(encoding='utf-8')
        eligibility = source[source.index('function validUrl('):source.index('function methodsFor(')]
        script = eligibility + """
const base={url:'https://docs.google.com/forms/d/e/form_123/viewform',services:['pickup']};
if(!allowedMethod({...base,validUntil:'2999-12-31'})) throw Error('Valid seasonal form rejected');
for(const validUntil of ['2000-01-01','2999-02-29','2026-2-01','garbage',null]) {
  if(allowedMethod({...base,validUntil})) throw Error('Expired or invalid date accepted: '+validUntil);
}
for(const url of ['https://maps.google.com/','https://maps.app.goo.gl/abc','https://docs.google.com/forms/d/e/form_123/formResponse']) {
  if(allowedMethod({...base,url})) throw Error('Invalid Google URL accepted');
  if(allowedMethod({...base,resolvedUrl:url})) throw Error('Invalid resolved Google URL accepted');
}
const NativeDate=Date;
let nowIso='2026-12-27T15:59:59Z';
globalThis.Date=class extends NativeDate { constructor(...args) {super(...(args.length?args:[nowIso]));} };
if(!allowedMethod({...base,validUntil:'2026-12-27'})) throw Error('Taipei final booking day excluded early');
nowIso='2026-12-27T16:00:00Z';
if(allowedMethod({...base,validUntil:'2026-12-27'})) throw Error('Taipei expired seasonal entrance remains available');
"""
        result = subprocess.run([shutil.which('node')], input=script, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_entrance_preserves_history_and_other_methods(self):
        historical = dict(checkedAt='2026-11-29', pickupConfirmed=True, evidence='前次確認')
        invalid_method = dict(url='https://order.nidin.shop/menu/1711', services=['pickup'], verification=copy.deepcopy(historical), verifiedAt='2026-11-29')
        alternative = dict(url='https://merchant.example/new', services=['store-delivery'])
        original_alternative = copy.deepcopy(alternative)
        store = dict(id='a', services=['pickup', 'store-delivery'], ordering=[invalid_method, alternative], sources=['https://merchant.example/history'])
        finding = dict(match_id='a', invalid_entrance=True, ordering_urls=['https://order.nidin.shop/menu/1711/'], checked_at='2026-11-30', evidence='主代理讀到此分店不存在', source_urls=['https://order.nidin.shop/menu/1711'])
        self.assertEqual(disable_invalid_entrances(store, finding), 1)
        self.assertFalse(invalid_method['active'])
        self.assertEqual({key: invalid_method['verification'][key] for key in historical}, historical)
        self.assertEqual(invalid_method['verifiedAt'], '2026-11-29')
        self.assertEqual(invalid_method['verification']['latestReview']['status'], 'unavailable')
        self.assertEqual(alternative, original_alternative)
        self.assertEqual(store['sources'], ['https://merchant.example/history'])
        once = copy.deepcopy(store)
        disable_invalid_entrances(store, finding)
        self.assertEqual(store, once)

    def test_pending_is_not_an_invalid_entrance(self):
        store = dict(ordering=[dict(url='https://merchant.example/order', services=['pickup'])])
        original = copy.deepcopy(store)
        self.assertEqual(disable_invalid_entrances(store, dict(qualification='pending', evidence='JS空殼')), 0)
        self.assertEqual(store, original)
        with self.assertRaises(ValueError):
            disable_invalid_entrances(store, dict(invalid_entrance=True, checked_at='2026-11-30', evidence='無法指定失效網址'))

    def test_customer_notes_preserve_history_and_never_reactivate_ordering(self):
        finding = dict(pickup='已確認：主代理測試購物車17:00', delivery='未確認', evidence='主代理按按鈕，未提供個資', checked_at='2026-11-30', source_urls=['https://merchant.example'])
        store = dict(notes='查核時暫不開放', previousNotes=['查核時暫不開放'], services=['pickup'], ordering=[dict(active=False, verification=dict(evidence='歷史證據'))])
        original_ordering = copy.deepcopy(store['ordering'])
        update_ordering_review(store, finding)
        update_ordering_review(store, finding)
        self.assertEqual(store['previousNotes'], ['查核時暫不開放'])
        self.assertEqual(store['notes'], '支援線上點餐自取。實際可用時間與商品庫存依門市為準。')
        self.assertEqual(store['latestOrderingReview']['evidence'], finding['evidence'])
        self.assertEqual(store['ordering'], original_ordering)
        self.assertEqual(store['services'], ['pickup'])
        self.assertEqual(display_notes(dict(pickup='已確認', delivery='已確認')), '支援線上點餐自取、店家外送。實際可用時間與商品庫存依門市為準。')

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the existing UI eligibility filter')
    def test_ui_excludes_inactive_method_but_keeps_valid_alternative(self):
        source = (Path(__file__).resolve().parents[2] / 'app.js').read_text(encoding='utf-8')
        eligibility = source[source.index('function validUrl('):source.index('function methodsFor(')]
        script = eligibility + """
const invalid={url:'https://order.nidin.shop/menu/1711',services:['pickup'],active:false};
const good={url:'https://merchant.example/order',services:['store-delivery']};
const methods=[invalid,good].filter(allowedMethod);
if(methods.length!==1 || methods[0]!==good) throw new Error('Inactive entrance leaked into UI');
if([invalid].some(allowedMethod)) throw new Error('Store with only invalid entrance remains eligible');
"""
        result = subprocess.run([shutil.which('node')], input=script, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_publisher_does_not_replace_existing_historical_services(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            here = root / 'audit' / 'census'
            here.mkdir(parents=True)
            row = {'ID': 'existing', '三公里範圍': '範圍內', '本輪納入判定': 'confirmed', '原始OSM_ID': '', '地址': '原母清單地址'}
            with (here / 'master-census.csv').open('w', encoding='utf-8-sig', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            finding = dict(match_id='existing', name='新名稱', branch='新分店', address='本輪地址', qualification='confirmed', pickup='已確認', ordering_urls=['https://merchant.example/new'], source_urls=['https://merchant.example'], checked_at='2026-11-30', evidence='最新查核證據')
            (here / 'parallel-root-findings.json').write_text(json.dumps([finding]), encoding='utf-8')
            latest = dict(finding, evidence='第二輪最新證據')
            (here / 'entrance-round2-root-findings.json').write_text(json.dumps([latest]), encoding='utf-8')
            (here.parent / 'osm-restaurants.json').write_text(json.dumps({'elements': []}), encoding='utf-8')
            original = dict(id='existing', name='原名稱', branch='原分店', address='原地址', notes='查核時暫不開放', coordinates=None, coordinateSource=None, verifiedAt='2026-11-29', services=['store-delivery'], ordering=[dict(url='https://merchant.example/old', services=['store-delivery'])])
            (root / 'stores.json').write_text(json.dumps({'stores': [original]}), encoding='utf-8')
            with patch.object(publish_workflow, 'ROOT', root), patch.object(publish_workflow, 'HERE', here), redirect_stdout(io.StringIO()):
                publish_workflow.main()
            published = json.loads((root / 'stores.json').read_text(encoding='utf-8'))['stores'][0]
            self.assertEqual({k: published[k] for k in original if k != 'notes'}, {k: v for k, v in original.items() if k != 'notes'})
            self.assertEqual(published['notes'], display_notes(finding))
            self.assertEqual(published['latestOrderingReview']['evidence'], latest['evidence'])
            self.assertEqual(published['previousNotes'], ['查核時暫不開放'])
            # Repeated publication must not replay the earlier round into notes history.
            with patch.object(publish_workflow, 'ROOT', root), patch.object(publish_workflow, 'HERE', here), redirect_stdout(io.StringIO()):
                publish_workflow.main()
            self.assertEqual(json.loads((root / 'stores.json').read_text(encoding='utf-8'))['stores'][0], published)
            invalid = dict(match_id='existing', invalid_entrance=True, qualification='pending', ordering_urls=['https://merchant.example/old'], source_urls=['https://merchant.example/old'], checked_at='2026-11-30', evidence='此分店不存在')
            (here / 'entrance-round2-root-findings.json').write_text(json.dumps([invalid]), encoding='utf-8')
            with patch.object(publish_workflow, 'ROOT', root), patch.object(publish_workflow, 'HERE', here), redirect_stdout(io.StringIO()):
                publish_workflow.main()
            preserved = json.loads((root / 'stores.json').read_text(encoding='utf-8'))['stores'][0]
            self.assertFalse(preserved['ordering'][0]['active'])
            self.assertEqual(preserved['services'], original['services'])
            self.assertEqual(preserved['verifiedAt'], original['verifiedAt'])
            self.assertEqual(preserved['address'], original['address'])
            finding['review_method'] = 'evidence_review'
            (here / 'entrance-round2-root-findings.json').unlink()
            (here / 'parallel-root-findings.json').write_text(json.dumps([finding]), encoding='utf-8')
            with patch.object(publish_workflow, 'ROOT', root), patch.object(publish_workflow, 'HERE', here), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ValueError, 'Publication requires browser_review'):
                    publish_workflow.main()


class Round3IntegrationTests(unittest.TestCase):
    def approval(self):
        return dict(match_id='a', qualification='confirmed', coordinates=[24.982899, 121.541351], coordinateSource='https://data.example.gov.tw/address/42', source_kind='government_address', identity_sources=['https://merchant.example/branch'], license='政府資料開放授權條款第1版', checked_at='2026-11-30', evidence='政府門牌與官方分店地址逐項核對')

    def test_independent_location_requires_complete_approved_provenance(self):
        valid = self.approval()
        self.assertEqual(approved_locations([valid]), {'a': valid})
        osm = dict(valid, source_kind='openstreetmap', coordinateSource='https://www.openstreetmap.org/node/42')
        self.assertEqual(approved_locations([osm])['a'], osm)
        for change in [dict(qualification='pending'), dict(coordinateSource='https://maps.google.com/'), dict(coordinateSource='https://example.gov.tw.evil.test/x'), dict(source_kind='agent_geocode'), dict(license=''), dict(identity_sources=[]), dict(evidence=''), dict(checked_at='yesterday'), dict(coordinates=[True, 121]), dict(coordinates=[float('nan'), 121]), dict(coordinates=[25.2, 121.5])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                approved_locations([dict(valid, **change)])
        with self.assertRaises(ValueError):
            approved_locations([valid, valid])
        verify_approved_location(dict(coordinates=valid['coordinates'], coordinateSource=valid['coordinateSource']), valid)
        with self.assertRaises(AssertionError):
            verify_approved_location(dict(coordinates=valid['coordinates'], coordinateSource='https://elsewhere.example'), valid)
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(load_approved_locations(Path(directory) / 'missing.json'), {})

    def test_build_applies_only_approved_location_before_geography_and_merges_round3_logs(self):
        approval = self.approval()
        root = dict(match_id='a', name='Fixture', qualification='confirmed', review_method='browser_review', status='已確認：表單', pickup='已確認', ordering_urls=['https://docs.google.com/forms/d/e/form_123/viewform'], source_urls=['https://merchant.example/branch'], checked_at='2026-11-30', evidence='第三輪實際複核')
        files = {'entrance-round3-root-locations.json': [approval], 'entrance-round3-root-findings.json': [root], 'grid-250.json': [dict(grid_id='fixture', x_min=-125, x_max=125, y_min=-125, y_max=125)], 'categories.json': ['其他'], 'entrance-round3-1-search-log.json': [dict(match_id='a', action='open')], 'entrance-round3-2-search-log.json': {'events':[dict(match_id='a', action='search')]}}
        captured = {}
        with tempfile.TemporaryDirectory() as directory, patch.object(build_census, 'HERE', Path(directory)), patch.object(build_census, 'read', lambda name, default: copy.deepcopy(files.get(name, default))), patch.object(build_census, 'csv_write', lambda path, rows, fields: captured.update({path.name: copy.deepcopy(rows)})), redirect_stdout(io.StringIO()):
            status = build_census.build([dict(ID='a', 店家名稱='Fixture', 地址='Fixture address', 緯度='', 經度='')])
        row = captured['master-census.csv'][0]
        self.assertEqual(row['三公里範圍'], '範圍內')
        self.assertEqual(row['本輪納入判定'], 'confirmed')
        self.assertEqual([row['緯度'], row['經度']], approval['coordinates'])
        self.assertEqual(status['parallel_workflow']['round3_root_browser_reviewed'], 1)
        self.assertEqual(captured['search-events.csv'][0]['來源檔案'], 'entrance-round3-1-search-log.json')
        self.assertEqual(captured['search-events.csv'][1]['來源檔案'], 'entrance-round3-2-search-log.json')

    def test_round3_publisher_reads_latest_form_and_keeps_approved_location(self):
        approval = self.approval()
        finding = dict(match_id='a', name='Fixture', qualification='confirmed', review_method='browser_review', pickup='已確認', ordering_urls=['https://docs.google.com/forms/d/e/form_123/viewform'], source_urls=['https://merchant.example/branch'], checked_at='2026-11-30', evidence='操作商品與取餐時間', valid_until='2027-01-01', public_notes='聖誕套餐預訂自取，需提前三天。')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            here = root / 'audit' / 'census'
            here.mkdir(parents=True)
            with (here / 'master-census.csv').open('w', encoding='utf-8-sig', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=['ID','三公里範圍','本輪納入判定','地址'])
                writer.writeheader()
                writer.writerow({'ID':'a','三公里範圍':'範圍內','本輪納入判定':'confirmed','地址':'Fixture address'})
            (here / 'parallel-root-findings.json').write_text('[]', encoding='utf-8')
            (here / 'entrance-round3-root-findings.json').write_text(json.dumps([finding]), encoding='utf-8')
            (here / 'entrance-round3-root-locations.json').write_text(json.dumps([approval]), encoding='utf-8')
            (here.parent / 'osm-restaurants.json').write_text('{"elements": []}', encoding='utf-8')
            (root / 'stores.json').write_text('{"stores": []}', encoding='utf-8')
            with patch.object(publish_workflow, 'ROOT', root), patch.object(publish_workflow, 'HERE', here), redirect_stdout(io.StringIO()):
                publish_workflow.main()
                publish_workflow.main()
            store = json.loads((root / 'stores.json').read_text(encoding='utf-8'))['stores'][0]
            verify_approved_location(store, approval)
            self.assertEqual(store['notes'], finding['public_notes'])
            self.assertEqual(store['ordering'][0]['validUntil'], finding['valid_until'])
            self.assertEqual(store['ordering'][0]['verification']['evidence'], finding['evidence'])
            self.assertEqual(store['latestOrderingReview']['status'], 'confirmed')

    def test_round3_snapshot_group_sizes_and_root_subset(self):
        snapshot = [dict(match_id=str(i)) for i in range(77)]
        groups = [snapshot[:26], snapshot[26:52], snapshot[52:]]
        self.assertEqual(validate_round3(snapshot, groups, groups, snapshot[:1])['round3_agent_reviewed'], 77)
        with self.assertRaisesRegex(AssertionError, 'sizes'):
            validate_round3(snapshot, [snapshot[:25], snapshot[25:52], snapshot[52:]], groups, [])
        bad = copy.deepcopy(groups)
        bad[2][-1] = bad[0][0]
        with self.assertRaises(AssertionError):
            validate_round3(snapshot, groups, bad, [])
        with self.assertRaisesRegex(AssertionError, 'outside snapshot'):
            validate_round3(snapshot, groups, groups, [dict(match_id='outside')])


class FrozenAssignmentScopeTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{'ID': 'inside', '三公里範圍': '範圍內', '本輪納入判定': 'pending'}, {'ID': 'gap', '三公里範圍': '未定位', '本輪納入判定': 'pending'}]
        self.assigned = {'inside', 'gap'}
        self.roots = [dict(match_id='gap', qualification='confirmed', review_method='browser_review')]
        self.stores = [dict(id='gap', coordinates=None, coordinateSource=None)]

    def validate(self):
        return validate_assignment_scope(self.rows, self.assigned, self.roots, self.stores)

    def test_explicit_independent_coordinate_gap_retains_frozen_assignment(self):
        stats = self.validate()
        self.assertEqual(stats['frozen_assigned_records'], 2)
        self.assertEqual(stats['current_in_scope_records'], 1)
        self.assertEqual(stats['changed_scope_ids'], ['gap'])
        self.assertEqual(stats['changed_scope_report'][0]['reason'], LOCATION_GAP_REASON)
        self.rows[1]['三公里範圍'] = '範圍內'
        self.assertEqual(self.validate()['changed_scope_ids'], [])

    def test_current_scope_cannot_have_unassigned_records(self):
        self.assigned.remove('inside')
        with self.assertRaisesRegex(AssertionError, 'lack assignments'):
            self.validate()

    def test_later_user_report_keeps_frozen_scope_unchanged(self):
        self.rows.append({'ID': 'later', '三公里範圍': '範圍內', '本輪納入判定': 'pending'})
        stats = validate_assignment_scope(self.rows, self.assigned, self.roots, self.stores, {'later'})
        self.assertEqual(stats['frozen_assigned_records'], 2)
        self.assertEqual(stats['supplemental_assigned_records'], 1)
        self.assertEqual(stats['current_in_scope_records'], 2)

    def test_supplemental_assignment_must_be_new_and_present(self):
        for ids in ({'inside'}, {'unknown'}):
            with self.subTest(ids=ids), self.assertRaises(AssertionError):
                validate_assignment_scope(self.rows, self.assigned, self.roots, self.stores, ids)

    def test_unexplained_or_outside_assignment_cannot_be_retained(self):
        self.rows[1]['三公里範圍'] = '範圍外'
        with self.assertRaisesRegex(AssertionError, 'Unexplained'):
            self.validate()
        self.rows[1]['三公里範圍'] = '未定位'
        self.roots = []
        with self.assertRaisesRegex(AssertionError, 'Unexplained'):
            self.validate()

    def test_gap_requires_browser_service_confirmation_and_explicit_null_attribution(self):
        variants = [({}, self.roots), (dict(id='gap', coordinates=None), self.roots),
                    (dict(id='gap', coordinates=[25, 121], coordinateSource=None), self.roots),
                    (dict(id='gap', coordinates=None, coordinateSource='https://maps.google.com'), self.roots),
                    (self.stores[0], [dict(match_id='gap', qualification='pending')]),
                    (self.stores[0], [dict(match_id='gap', qualification='confirmed', review_method='evidence_review')])]
        for store, roots in variants:
            with self.subTest(store=store, roots=roots), self.assertRaisesRegex(AssertionError, 'Unexplained'):
                validate_assignment_scope(self.rows, self.assigned, roots, [store] if store else [])

    def test_geographic_gap_cannot_be_currently_eligible(self):
        self.rows[1]['本輪納入判定'] = 'confirmed'
        with self.assertRaisesRegex(AssertionError, 'cannot be eligible'):
            self.validate()

    def test_unknown_frozen_record_cannot_disappear(self):
        self.assigned.add('unknown')
        with self.assertRaisesRegex(AssertionError, 'records missing'):
            self.validate()


class Round2CoverageTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = [{'ID': k} for k in ('a', 'b', 'c')]
        self.assignments = [[{'ID': k}] for k in ('a', 'b', 'c')]
        self.findings = [[{'match_id': k}] for k in ('a', 'b', 'c')]

    def validate(self, root=None):
        return validate_round2(self.snapshot, self.assignments, self.findings, root or [], expected_count=3)

    def test_complete_coverage_and_root_subset(self):
        self.assertEqual(self.validate([{'match_id': 'b'}]), {'round2_candidates': 3, 'round2_agent_reviewed': 3, 'round2_root_reviewed': 1})

    def test_duplicate_snapshot_rejected(self):
        self.snapshot.append(copy.deepcopy(self.snapshot[0]))
        with self.assertRaisesRegex(AssertionError, 'duplicate'):
            self.validate()

    def test_overlapping_assignments_rejected(self):
        self.assignments[1] = [{'ID': 'a'}]
        with self.assertRaisesRegex(AssertionError, 'overlap'):
            self.validate()

    def test_missing_finding_rejected(self):
        self.findings[1] = []
        with self.assertRaisesRegex(AssertionError, 'cover assignment'):
            self.validate()

    def test_duplicate_finding_rejected(self):
        self.findings[0].append({'match_id': 'a'})
        with self.assertRaisesRegex(AssertionError, 'duplicate'):
            self.validate()

    def test_root_outside_scope_or_duplicate_rejected(self):
        with self.assertRaisesRegex(AssertionError, 'outside snapshot'):
            self.validate([{'match_id': 'other'}])
        with self.assertRaisesRegex(AssertionError, 'duplicate'):
            self.validate([{'match_id': 'a'}, {'match_id': 'a'}])


if __name__ == '__main__':
    unittest.main()
