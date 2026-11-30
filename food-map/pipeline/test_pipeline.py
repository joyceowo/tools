import datetime as dt
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

spec = importlib.util.spec_from_file_location("food_pipeline", Path(__file__).with_name("run.py"))
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def form(service="pickup", disabled="", day=None):
    day = day or (dt.datetime.now(p.TZ).date()+dt.timedelta(days=1)).isoformat()
    label = "自取" if service == "pickup" else "店家外送"
    extra = '<input name="delivery_address">' if service == "delivery" else ""
    return f'''<h1>測試店 北新分店</h1><p>新北市新店區北新路1號</p>
    <form method="post" action="/orders"><input name="product_id" value="noodle-1">
    <label>{label}</label><input name="{service}_date" value="{day}">{extra}
    <select name="{service}_time" {disabled}><option value="">請選擇</option><option value="12:00">12:00</option></select>
    <button type="submit">確認訂餐</button></form>'''


class VerificationTests(unittest.TestCase):
    def test_reviewed_unqualified_seed_skips_network_when_no_new_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'audit').mkdir()
            seed=dict(id='known',name='已查核店',urls=['https://official.example'])
            registry=dict(records=[dict(id='known',qualification_status='confirmed_unqualified',reviewed=True,known_urls=seed['urls'],negative_confirmation=dict(basis='owner_statement',evidence='店家明示不接受直接訂餐',sources=['https://official.example/notice'],checked_at='2026-11-30'))])
            (root/'audit/qualification-registry.json').write_text(json.dumps(registry),'utf-8')
            class NoNetwork:
                def get(self,url):
                    raise AssertionError('Known unchanged store must not be requested again')
            state={}
            with patch.object(p,'ROOT',root),patch.object(p,'existing_seeds',return_value=[seed]):
                self.assertEqual(p.check_seeds({'website_checks_per_run':1},state,NoNetwork()),{})
            self.assertEqual(state['skipped_known_unqualified'],1)

    def setUp(self):
        self.seed = {"name":"測試店","branch":"北新分店","address":"新北市新店區北新路1號"}

    def check(self, body, **kw):
        return p.verify({"body":body,"url":"https://merchant.example/order","http_status":200,**kw},self.seed)

    def test_actionable_pickup(self):
        self.assertEqual(self.check(form())["services"],["pickup"])

    def test_delivery(self):
        self.assertEqual(self.check(form("delivery"))["services"],["store-delivery"])

    def test_http_menu_line_are_pending(self):
        for body in ("<h1>菜單 自取 外送</h1>","掃描加入LINE好友",'<script>"自取"</script>'):
            self.assertEqual(self.check(body)["qualification"],"pending")

    def test_wrong_branch_and_address(self):
        for body in (form().replace("北新分店","別的分店"),form().replace("北新路1號","北新路2號")):
            self.assertEqual(self.check(body)["qualification"],"pending")

    def test_disabled_stale_and_closed(self):
        for body in (form(disabled="disabled"), form(day="2000-01-01"), form()+"今日沒有營業", form().replace('value="noodle-1"','value=""')):
            self.assertEqual(self.check(body)["qualification"],"pending")

    def test_marketplace_redirect_booking_and_truncation(self):
        for url in ("https://www.ubereats.com/tw/foo", "https://www.foodpanda.com.tw/foo", "https://inline.app/booking/foo"):
            self.assertEqual(self.check(form(),url=url)["qualification"],"pending")
        for flags in ({"clipped":True},{"redirect_needs_review":True},{"http_status":404}):
            self.assertEqual(self.check(form(),**flags)["qualification"],"pending")

    def test_cross_site_action_is_not_confirmed(self):
        self.assertEqual(self.check(form().replace('action="/orders"','action="https://other.example/orders"'))["qualification"],"pending")

    def test_merchant_identity_not_invented(self):
        page = {"http_status":200,"url":"https://merchant.example/","body":'<script type="application/ld+json">'+json.dumps({"@type":"Restaurant","name":"店家自行公開名稱","address":{"addressLocality":"新店區","streetAddress":"北新路1號"},"geo":{"latitude":24.98,"longitude":121.54}})+'</script>'}
        seeds = p.merchant_seeds(page)
        self.assertEqual(seeds[0]["name"],"店家自行公開名稱")
        self.assertEqual(seeds[0]["coordinates"],[24.98,121.54])
        self.assertEqual(p.merchant_seeds({**page,"body":"只有Google搜尋名稱，無商家結構資料"}),[])

    def test_private_destination_rejected(self):
        with patch.object(p.socket,"getaddrinfo",return_value=[(None,None,None,None,("127.0.0.1",80))]):
            with self.assertRaises(ValueError):
                p.public_url("http://public.example/")


class GoogleTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ,{"GOOGLE_PLACES_API_KEY":"FAKE-TEST-KEY","FOOD_MAP_KEY_KIND":"demo"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.state = {}
        self.config = {"max_google_calls_per_run":2,"max_google_calls_per_day":3}
        self.persisted = []
        self.budget = p.Budget(self.config,self.state,lambda:self.persisted.append(json.loads(json.dumps(self.state))))

    def test_budget_reserves_errors_and_across_runs(self):
        self.budget.reserve()
        self.budget.reserve()
        with self.assertRaises(StopIteration):
            self.budget.reserve()
        next_run = p.Budget(self.config,self.state,lambda:None)
        next_run.reserve()
        with self.assertRaises(StopIteration):
            next_run.reserve()
        self.assertEqual(len(self.persisted),2)

    def test_fixed_free_mask_and_pagination(self):
        requests = []
        def transport(req):
            requests.append(req)
            self.assertEqual(self.budget.run_count,1)
            return {"places":[{"id":"abc","displayName":"DO-NOT-STORE"}],"nextPageToken":"opaque"}
        api = p.Places("ids-only",self.budget,transport)
        job = {"category":"早餐","south":24.9,"north":25,"west":121.5,"east":121.6,"count":0,"status":"pending"}
        ids = p.advance(job,api.search(job))
        self.assertEqual(ids,["abc"])
        headers = {k.lower():v for k,v in requests[0].header_items()}
        self.assertEqual(headers["x-goog-fieldmask"],"places.id,nextPageToken")
        self.assertNotIn("FAKE",requests[0].full_url)
        self.assertNotIn("DO-NOT-STORE",json.dumps(job))
        self.assertEqual(job["page_token"],"opaque")
        with self.assertRaises(ValueError):
            api.website("abc")

    def test_quota_error_not_retried(self):
        calls = []
        def fail(req):
            calls.append(req)
            raise urllib.error.HTTPError(req.full_url,429,"quota",{},io.BytesIO())
        api = p.Places("demo",self.budget,fail)
        with self.assertRaises(StopIteration):
            api.website("abc")
        self.assertEqual(len(calls),1)
        self.assertEqual(self.budget.run_count,1)

    def test_no_key_no_request(self):
        with patch.dict(os.environ,{"GOOGLE_PLACES_API_KEY":""}):
            with self.assertRaises(ValueError):
                p.Places("demo",self.budget)
        self.assertEqual(self.budget.run_count,0)

    def test_saturation_subdivides_without_completing_census(self):
        job = {"grid_id":"G","south":0,"north":2,"west":0,"east":2,"category":"早餐","level":250,"count":40,"status":"pending"}
        p.advance(job,{"places":[{"id":str(i)} for i in range(20)]})
        self.assertEqual(job["status"],"needs_subdivision")
        sub = p.children(job)
        self.assertEqual(len(sub),4)
        self.assertTrue(all(x["status"] == "pending" and x["level"] == 125 for x in sub))

    def test_details_resume_before_legacy_backfill_and_preserve_partial_work(self):
        state = {"place_ids":["old","never_checked"],"detail_checked_ids":["old"]}
        calls = []
        class API:
            def website(self, place_id):
                calls.append(place_id)
                if len(calls) == 2:
                    raise StopIteration("limit")
                return None
        with self.assertRaises(StopIteration):
            p.drain_google_details(API(),state,None,lambda:None)
        self.assertEqual(calls,["never_checked","old"])
        self.assertEqual(state["detail_outcomes"]["never_checked"]["status"],"no_website")
        self.assertNotIn("old",state["detail_outcomes"])
        class NextAPI:
            def website(self, place_id):
                calls.append(place_id)
                return None
        p.drain_google_details(NextAPI(),state,None,lambda:None)
        self.assertEqual(calls,["never_checked","old","old"])
        self.assertEqual(len(state["detail_outcomes"]),2)

    def test_google_queue_exports_ids_and_pending_stages_not_invented_names(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"audit").mkdir()
            with patch.object(p,"ROOT",root):
                rows = p.export_google_queue({"place_ids":["old","new"],"detail_checked_ids":["old"]})
            self.assertEqual(rows[0]["處理階段"],"legacy_details_need_backfill")
            self.assertEqual(rows[1]["處理階段"],"details_pending")
            self.assertIn("query_place_id=new",rows[1]["Google Maps查核入口"])
            self.assertNotIn("店家名稱",rows[0])


class PublishingTests(unittest.TestCase):
    def test_browser_reviews_survive_generated_queue_refresh(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"audit").mkdir()
            review = {"place_id":"p1","match_id":"store1","name":"人工確認店家","status":"已確認分店自取","qualification":"confirmed","source_urls":["https://merchant.example/order"],"ordering_urls":["https://merchant.example/order"],"checked_at":"2026-11-30"}
            p.save(root/"audit/pipeline-browser-reviews.json",[review])
            p.save(root/"audit/pipeline-checks.json",{"store1":{"id":"store1","name":"店家","qualification":"pending","candidate_urls":[],"reason":"動態頁待查","checked_at":"2026-11-30"}})
            with patch.object(p,"ROOT",root):
                for _ in range(2):
                    rows = p.export_google_queue({"place_ids":["p1"],"detail_checked_ids":["p1"],"detail_outcomes":{"p1":{"status":"no_website"}}})
                    p.export_checks()
                self.assertEqual(rows[0]["處理階段"],"no_website")
                self.assertEqual(rows[0]["瀏覽器納入判定"],"confirmed")
                self.assertEqual(rows[0]["母清單ID"],"store1")
                import csv
                with (root/"audit/pipeline-review-queue.csv").open(encoding="utf-8-sig",newline="") as f:
                    row = next(csv.DictReader(f))
                self.assertEqual(row["驗證狀態"],"pending")
                self.assertEqual(row["瀏覽器納入判定"],"confirmed")
                self.assertEqual(p.read(root/"audit/pipeline-browser-reviews.json",[]),[review])

    def test_independent_coordinates_come_from_actual_osm_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"audit").mkdir()
            row = {"ID":"osm-node-1","原始OSM_ID":"osm-node-1","店家名稱":"測試店","地址":"新北市新店區北新路1號","來源網址":"https://www.openstreetmap.org/node/1","三公里範圍":"範圍內","本輪納入判定":"pending","官方網站線索":"https://merchant.example/","緯度":25.01,"經度":121.58}
            p.csv_write(root/"audit/restaurant-audit.csv",[row],list(row))
            p.save(root/"audit/osm-restaurants.json",{"elements":[{"type":"node","id":1,"lat":24.98,"lon":121.54,"tags":{"name":"測試店","addr:full":"新北市新店區北新路1號"}}]})
            with patch.object(p,"ROOT",root):
                seed = p.existing_seeds()[0]
                self.assertEqual(seed["coordinates"],[24.98,121.54])
                self.assertTrue(seed["independent_identity"])
                row["地址"] = "Google後來改寫的地址"
                p.csv_write(root/"audit/restaurant-audit.csv",[row],list(row))
                self.assertFalse(p.existing_seeds()[0]["independent_identity"])

    def test_only_independent_confirmed_in_range_and_idempotent(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"audit").mkdir()
            p.save(root/"stores.json",{"stores":[]})
            good = {"id":"one","name":"測試店","category":"早餐","address":"新店","branch":"","coordinates":[24.98,121.54],"independent_identity":True,"identity_sources":["https://merchant.example"],"ordering_url":"https://merchant.example/order","services":["pickup"],"checked_at":"2026-11-30","evidence":"fixture"}
            p.save(root/"audit/pipeline-verified.json",[good,{**good,"id":"duplicate"},{**good,"id":"outside","name":"外圍店","coordinates":[0,0]},{**good,"id":"market","name":"平台店","ordering_url":"https://ubereats.com/foo"},{**good,"id":"unconfirmed","name":"未確認店","independent_identity":False}])
            with patch.object(p,"ROOT",root):
                p.publish_verified()
                p.publish_verified()
            self.assertEqual([r["id"] for r in p.read(root/"stores.json",{})["stores"]],["one"])

    def test_failed_recheck_hides_only_automated_method(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"audit").mkdir()
            p.save(root/"stores.json",{"stores":[{"id":"one","name":"店家","ordering":[{"url":"https://merchant.example/order","verification":{"method":"static-merchant-form"}},{"url":"https://merchant.example/manual","verification":{"method":"browser"}}]}]})
            p.save(root/"audit/pipeline-checks.json",{"one":{"qualification":"pending","checked_at":"2026-11-30"}})
            with patch.object(p,"ROOT",root):
                p.publish_verified()
            methods = p.read(root/"stores.json",{})["stores"][0]["ordering"]
            self.assertFalse(methods[0]["active"])
            self.assertNotIn("active",methods[1])


if __name__ == "__main__":
    unittest.main()
