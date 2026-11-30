"""Regression checks for the public projection, without rebuilding the master."""
import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from build_public_audit import build, project, map_candidates, apply_line_review, apply_saved_store


class PublicAuditTests(unittest.TestCase):
    def test_qualification_keeps_existing_direct_methods_and_rejects_marketplaces_or_expired_links(self):
        base=project({'ID':'store','本輪納入判定':'pending'})
        self.assertEqual(base['qualification_status'],'pending')
        direct={'url':'https://official.example/order','services':['pickup']}
        accepted=apply_saved_store(base,{'ordering':[direct]})
        self.assertEqual(accepted['qualification_status'],'qualified')
        self.assertEqual(accepted['status'],'confirmed')
        expired=apply_saved_store(project({'ID':'store','本輪納入判定':'confirmed'}),{'ordering':[dict(direct,validUntil='2000-01-01')]})
        self.assertEqual(expired['qualification_status'],'pending')
        for change in ({'url':'https://www.ubereats.com/store/example'},
                       {'url':'https://www.foodpanda.com.tw/restaurant/example'},
                       {'resolvedUrl':'https://www.ubereats.com/store/example'},
                       {'validUntil':'2000-01-01'},{'active':False}):
            self.assertEqual(apply_saved_store(base,{'ordering':[dict(direct,**change)]})['qualification_status'],'pending')
        excluded=project({'ID':'store','本輪納入判定':'excluded'})
        self.assertEqual(apply_saved_store(excluded,{'ordering':[direct]})['qualification_status'],'qualified')

    def test_valid_official_line_is_confirmed_contact_without_forging_self_checkout(self):
        base=project({'ID':'hotel','店家名稱':'飯店','本輪納入判定':'pending'})
        review=dict(status='confirmed',review_method='browser_review',account_exists=True,
                    identity_matched=True,public_profile_visible=True,line_id='@hotel',
                    url='https://page.line.me/hotel',checked_at='2026-11-30',sources=['https://page.line.me/hotel'],evidence='公開店名地址與分店相符')
        result=apply_line_review(base,review)
        self.assertEqual(result['status'],'confirmed')
        self.assertEqual(result['autonomous_ordering_status'],'pending')
        self.assertTrue(result['line_entry_confirmed'])
        self.assertIn('尚未驗證',result['reason'])
        for field in ('identity_matched','account_exists','public_profile_visible'):
            with self.assertRaises(ValueError):
                apply_line_review(base,dict(review,**{field:False}))
        qr=apply_line_review(base,dict(review,status='pending',account_exists=None,reason='只有通用QR頁'))
        self.assertEqual(qr['status'],'pending')
        self.assertNotIn('line_entry_confirmed',qr)

    def test_owner_reply_id_is_confirmed_without_claiming_account_validity(self):
        base=project({'ID':'hakka','本輪納入判定':'pending'})
        review=dict(status='confirmed',review_method='browser_review',account_exists=None,
                    identity_matched=None,public_profile_visible=False,line_id='@025idbdc',
                    owner_reply_provided_id=True,owner_reply_source='https://www.google.com/search?q=review',
                    url='https://line.me/R/ti/p/@025idbdc',checked_at='2026-11-30',
                    sources=['https://www.google.com/search?q=review'],evidence='業主回覆提供ID')
        result=apply_line_review(base,review)
        self.assertEqual(result['status'],'confirmed')
        self.assertEqual(result['line_entry_basis'],'owner_reply')
        self.assertIsNone(result['line_account_review']['account_exists'])
        self.assertEqual(result['autonomous_ordering_status'],'pending')
        with self.assertRaises(ValueError):
            apply_line_review(base,dict(review,owner_reply_source=''))

    def test_map_projection_uses_exact_original_osm_and_never_csv_google_pin(self):
        rows=[{'ID':'osm-node-1','店家名稱':'客家小舖','緯度':'1','經度':'2'},
              {'ID':'maps-hakka','店家名稱':'客家滷味','緯度':'24.96','經度':'121.54','疑似重複ID':'osm-node-1'}]
        result=map_candidates(rows,{'elements':[{'type':'node','id':1,'lat':24.967,'lon':121.541}]},[])
        self.assertEqual(result[0]['coordinates'],[24.967,121.541])
        self.assertIsNone(result[1]['coordinates'])
        self.assertEqual(result[1]['possibleDuplicateIds'],['osm-node-1'])
        self.assertEqual(len(result),2)  # Possible same business is never auto-merged.

    def test_map_projection_requires_root_approval_for_government_coordinates(self):
        approval={'match_id':'maps-hakka','qualification':'confirmed','coordinates':[24.9677,121.541],
                  'coordinateSource':'https://data.ntpc.gov.tw/open.csv','source_kind':'government_address',
                  'identity_sources':['https://official.example/branch'],'license':'政府資料開放授權1版',
                  'evidence':'Fixture: exact full house-number match','checked_at':'2026-11-30'}
        result=map_candidates([{'ID':'maps-hakka','店家名稱':'客家滷味'}],{},[[approval]])
        self.assertEqual(result[0]['coordinates'],approval['coordinates'])
        self.assertNotIn('ordering',result[0])
        with self.assertRaises(ValueError):
            map_candidates([{'ID':'maps-hakka'}],{},[[dict(approval,coordinateSource='https://maps.google.com/pin')]])

    def test_pending_owner_line_stays_searchable_without_service_promotion(self):
        row = {'ID': 'hakka', '店家名稱': '客家滷味', '本輪納入判定': 'pending',
               'LINE ID': "'@025idbdc", '候選點餐網址': 'https://line.me/R/ti/p/@025idbdc',
               '官方點餐網址': 'https://shop.example/old', '緯度': '24.96', '經度': '121.54',
               '後續查核工作': '商品及自取時間待驗', '驗證來源': 'https://www.facebook.com/1024love0126/',
               '本輪查核日期': '2026-11-29 | 2026-11-30'}
        result = project(row)
        self.assertEqual(result['line_id'], '@025idbdc')
        self.assertEqual(result['status'], 'pending')
        self.assertEqual(result['official_sources'], [])
        self.assertEqual(result['checked_at'], '2026-11-30')
        self.assertTrue(result['line_links'])
        self.assertFalse(any(k in result for k in ('coordinates', '緯度', '經度')))

    def test_safe_sources_unknown_reason_and_excluded_are_preserved(self):
        r = project({'ID': 'x', '本輪納入判定': 'excluded', '驗證來源': 'javascript:alert(1) | https://user:pass@example.com | https://official.example/store', '驗證狀態': '排除：範圍外'})
        self.assertEqual(r['status'], 'excluded')
        self.assertEqual(r['sources'], ['https://official.example/store'])
        self.assertTrue(r['reason'])
        self.assertEqual(r['checked_at'], '')

    def test_alias_projection_keeps_the_original_id(self):
        r = project({'ID':'original-fengwu','店家名稱':'豐舞','店家別名':'Fun Food| 豐舞早午餐 |Fun Food'})
        self.assertEqual(r['id'], 'original-fengwu')
        self.assertEqual(r['aliases'], ['Fun Food', '豐舞早午餐'])

    def test_rebuild_replaces_all_records_and_tracks_exact_input_hash(self):
        with tempfile.TemporaryDirectory() as folder:
            src=Path(folder)/'audit.csv';dest=Path(folder)/'public.json'
            def write(rows):
                with src.open('w',encoding='utf-8-sig',newline='') as f:
                    w=csv.DictWriter(f,fieldnames=['ID','店家名稱','本輪納入判定']);w.writeheader();w.writerows(rows)
            write([{'ID':'a','店家名稱':'初始店','本輪納入判定':'pending'}])
            build(src,dest)
            write([{'ID':'b','店家名稱':'後續補漏店','本輪納入判定':'confirmed'}, {'ID':'c','店家名稱':'待核店','本輪納入判定':'pending'}])
            result=build(src,dest)
            self.assertEqual({r['id'] for r in result['records']},{'b','c'})
            self.assertEqual(result['count'],2)
            self.assertEqual(result['source_sha256'],hashlib.sha256(src.read_bytes()).hexdigest())
            self.assertEqual(json.loads(dest.read_text('utf-8')),result)

    def test_duplicate_ids_fail_instead_of_dropping_mother_records(self):
        with tempfile.TemporaryDirectory() as folder:
            src=Path(folder)/'audit.csv';src.write_text('ID,店家名稱\na,甲\na,乙\n',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Duplicate'):
                build(src,Path(folder)/'public.json')


if __name__=='__main__':
    unittest.main()
