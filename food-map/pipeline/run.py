"""Free-first discovery and merchant verification. Standard library only.

Google payloads stay in memory; only Place IDs and job state are persisted.
Website/CSV exports contain independently sourced merchant data, never Google
names, addresses, coordinates, reviews or photos copied from API responses.
"""
from __future__ import annotations
import argparse
import csv
import datetime as dt
import hashlib
import html.parser
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse as up
import urllib.request as ur
import urllib.robotparser
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT.parent / ".food-map-private"
CONFIG = Path(__file__).with_name("config.json")
TZ = dt.timezone(dt.timedelta(hours=8))
MARKETS = ("ubereats.com", "foodpanda.com", "foodpanda.com.tw", "uber.com")
SYSTEMS = {"nidin.shop":"你訂", "iding.tw":"微碧", "weiby.tw":"微碧", "ichefpos.com":"iCHEF", "quickclick.cc":"快一點", "oddle.me":"Oddle", "inline.app":"inline", "8way.com.tw":"八方官方", "ocard.co":"Ocard", "line.me":"LINE", "lin.ee":"LINE"}


def now():
    return dt.datetime.now(TZ).isoformat(timespec="seconds")


def read(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    temporary.replace(path)


def norm(value):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", str(value)).lower())


def host_is(host, domain):
    return host == domain or host.endswith("." + domain)


def merchant_url(url):
    try:
        p = up.urlsplit(url)
        if p.hostname in ("page.line.me", "line.me") and (p.path.endswith("/report") or p.path.endswith("/profile/img")):
            return False
        return p.scheme in ("https", "http") and bool(p.hostname) and not p.username and not p.password and not any(host_is(p.hostname, x) for x in MARKETS + ("google.com", "google.com.tw")) and not (p.hostname == "inline.app" and p.path.startswith("/booking"))
    except ValueError:
        return False


def platform(url):
    host = up.urlsplit(url).hostname or ""
    return next((label for domain, label in SYSTEMS.items() if host_is(host, domain)), "店家官網")


def split_urls(value):
    return [u.strip() for u in str(value or "").split(" | ") if u.strip().startswith(("http://", "https://"))]


def public_url(url):
    p = up.urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        raise ValueError("URL must be public HTTP(S)")
    if p.port not in (None, 80, 443):
        raise ValueError("Nonstandard port")
    for address in socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80)):
        if not ipaddress.ip_address(address[4][0]).is_global:
            raise ValueError("Private destination")
    return url


class Redirect(ur.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Web:
    def __init__(self, config):
        self.config = config
        self.opener = ur.build_opener(Redirect)
        self.robots, self.last = {}, {}

    def raw(self, url):
        public_url(url)
        host = up.urlsplit(url).netloc
        gap = self.config["host_interval_seconds"] - (time.monotonic()-self.last.get(host, 0))
        if gap > 0:
            time.sleep(gap)
        self.last[host] = time.monotonic()
        req = ur.Request(url, headers={"User-Agent":"FoodMapVerifier/1.0", "Accept":"text/html,text/plain,application/json"})
        with self.opener.open(req, timeout=self.config["http_timeout_seconds"]) as response:
            body = response.read(self.config["max_page_bytes"] + 1)
            clipped = len(body) > self.config["max_page_bytes"]
            return {"url":response.url, "http_status":response.status, "body":body[:self.config["max_page_bytes"]].decode(response.headers.get_content_charset() or "utf-8", errors="replace"), "clipped":clipped}

    def get(self, url):
        try:
            public_url(url)
            p = up.urlsplit(url)
            origin = f"{p.scheme}://{p.netloc}"
            if origin not in self.robots:
                try:
                    content = self.raw(origin + "/robots.txt")
                    robot = urllib.robotparser.RobotFileParser()
                    robot.parse(content["body"].splitlines())
                    self.robots[origin] = robot
                except urllib.error.HTTPError as error:
                    self.robots[origin] = error.code in (404, 410)
                except Exception:
                    self.robots[origin] = False
            permission = self.robots[origin]
            allowed = permission if isinstance(permission, bool) else permission.can_fetch("FoodMapVerifier", url)
            if not allowed:
                return {"url":url, "http_status":None, "error":"robots_unavailable_or_disallowed", "body":""}
            result = self.raw(url)
            # Redirect destinations must permit this agent as well.
            final = up.urlsplit(result["url"])
            if (final.scheme, final.netloc) != (p.scheme, p.netloc):
                # Do not treat a redirect to an unverified host as ordering proof.
                result["redirect_needs_review"] = True
            return result
        except urllib.error.HTTPError as error:
            return {"url":url, "http_status":error.code, "error":"http_error", "body":""}
        except Exception as error:
            # Never persist exception/request representations containing credentials.
            return {"url":url, "http_status":None, "error":type(error).__name__, "body":""}


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.text, self.forms, self.jsonld = [], [], [], []
        self.form = None
        self.select = None
        self.option = None
        self.script = None
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag == "script":
            self.script = [] if a.get("type") == "application/ld+json" else None
            self.hidden += 1
        if tag == "style":
            self.hidden += 1
        if tag == "form":
            self.form = {"action":a.get("action", ""), "method":a.get("method", "get").lower(), "fields":[], "inputs":{}, "selects":{}, "text":[], "submit":False}
            self.forms.append(self.form)
        if self.form is not None:
            if tag in ("input", "select", "textarea") and "disabled" not in a:
                self.form["fields"].append(a.get("name", ""))
            if tag == "input" and "disabled" not in a:
                self.form["inputs"][a.get("name", "")] = a
            if tag == "select":
                self.select = a.get("name", "")
                self.form["selects"][self.select] = []
            if tag == "option" and self.select is not None:
                self.option = {"value":a.get("value"), "disabled":"disabled" in a, "text":""}
                self.form["selects"][self.select].append(self.option)
            if tag in ("button", "input") and a.get("type", "submit" if tag == "button" else "") == "submit" and "disabled" not in a:
                self.form["submit"] = True

    def handle_endtag(self, tag):
        if tag == "script":
            if self.script is not None:
                try:
                    self.jsonld.append(json.loads("".join(self.script)))
                except ValueError:
                    pass
            self.script = None
            self.hidden = max(0, self.hidden-1)
        if tag == "style":
            self.hidden = max(0, self.hidden-1)
        if tag == "form":
            self.form = None
        if tag == "select":
            self.select = None
        if tag == "option":
            self.option = None

    def handle_data(self, data):
        if self.script is not None:
            self.script.append(data)
        if not self.hidden:
            self.text.append(data)
            if self.form is not None:
                self.form["text"].append(data)
            if self.option is not None:
                self.option["text"] += data


def parse(body):
    page = Page()
    page.feed(body)
    return page


def verify(page_result, seed):
    """Only a branch-matched actionable static ordering form can auto-pass.

    Dynamic menus, app downloads, LINE friend pages, service prose and HTTP 200
    alone always remain pending. No form is submitted by this program.
    """
    result = {"qualification":"pending", "services":[], "reason":"尚未取得可操作分店訂餐表單", "url":page_result.get("url", ""), "http_status":page_result.get("http_status")}
    if page_result.get("error") or page_result.get("http_status") != 200:
        result["reason"] = "網址未通過連線檢查：" + str(page_result.get("error") or page_result.get("http_status"))
        return result
    if page_result.get("clipped") or page_result.get("redirect_needs_review"):
        result["reason"] = "內容截斷或跨站重新導向，需瀏覽器複查"
        return result
    if not merchant_url(result["url"]):
        result["reason"] = "第三方媒合平台或訂位頁，不符合點餐入口"
        return result
    p = parse(page_result.get("body", ""))
    visible = " ".join(p.text)
    if re.search(r"暫停.*點餐|無法提供點餐|今日沒有營業|目前不接受訂單|找不到.*頁面|page not found|temporarily unavailable", visible, re.I):
        result["reason"] = "頁面明示暫停、無法訂餐或找不到頁面"
        return result
    identity = norm(seed.get("name", ""))
    branch = norm(seed.get("branch", ""))
    address = re.sub(r"^\d{3,6}", "", norm(seed.get("address", "")))
    # Exact independent address & branch, not just a chain's brand name.
    if not identity or not address or identity not in norm(visible) or (branch and branch not in norm(visible)) or address not in norm(visible):
        result["reason"] = "尚未核對獨立來源的分店名稱與完整地址"
        return result
    for form in p.forms:
        target = up.urljoin(result["url"], form["action"])
        if not merchant_url(target) or form["method"] != "post" or not form["submit"]:
            continue
        if up.urlsplit(target).hostname != up.urlsplit(result["url"]).hostname or not re.search(r"order|cart|checkout|purchase", up.urlsplit(target).path, re.I):
            continue
        fields = set(form["fields"])
        product_fields = fields.intersection({"product_id", "menu_item_id", "item_id"})
        if not any(form["inputs"].get(k, {}).get("value") or any(not x["disabled"] and x["value"] for x in form["selects"].get(k, [])) for k in product_fields):
            continue
        content = " ".join(form["text"])
        if not re.search(r"送出訂單|確認訂餐|加入購物車|下一步", content):
            continue
        services = []
        for prefix, label, service in (("pickup","自取","pickup"),("delivery","外送","store-delivery")):
            if not {prefix+"_time", prefix+"_date"} <= fields:
                continue
            slots = form["selects"].get(prefix+"_time", [])
            dates = [x.get("value", "") for x in form["selects"].get(prefix+"_date", []) if not x["disabled"]]
            dates.append(form["inputs"].get(prefix+"_date", {}).get("value", ""))
            valid_dates = []
            for value in dates:
                try:
                    d = dt.date.fromisoformat(value or "")
                    if d >= dt.datetime.now(TZ).date():
                        valid_dates.append(d)
                except ValueError:
                    pass
            usable = []
            for slot in slots:
                match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", slot["text"])
                if slot["disabled"] or not slot["value"] or not match:
                    continue
                hour, minute = map(int,match.groups())
                if any(dt.datetime.combine(d,dt.time(hour,minute),tzinfo=TZ) > dt.datetime.now(TZ) for d in valid_dates):
                    usable.append(slot)
            if usable and label in content and (prefix != "delivery" or "delivery_address" in fields):
                services.append(service)
        if services:
            result.update(qualification="confirmed", services=services, reason="已核對分店與獨立地址；同站POST訂餐表單含商品、未過期日期、可選取餐時段及可用送出控制（未送出，費用未確認）")
            return result
    return result


class Budget:
    def __init__(self, config, state, persist):
        self.config, self.state, self.persist = config, state, persist
        self.run_count = 0

    def reserve(self):
        today = now()[:10]
        counts = self.state.setdefault("google_daily_calls", {})
        if self.run_count >= self.config["max_google_calls_per_run"] or counts.get(today, 0) >= self.config["max_google_calls_per_day"]:
            raise StopIteration("本機Google呼叫上限，保留進度待下次執行")
        # Reserve and persist BEFORE sending, including errors/timeouts.
        counts[today] = counts.get(today, 0) + 1
        self.run_count += 1
        self.persist()


class Places:
    def __init__(self, mode, budget, transport=None):
        self.key = os.environ.get("GOOGLE_PLACES_API_KEY", "")
        if not self.key:
            raise ValueError("缺少GOOGLE_PLACES_API_KEY；沒有執行Google請求")
        if mode not in ("demo", "ids-only"):
            raise ValueError("Google mode is disabled")
        if mode == "demo" and os.environ.get("FOOD_MAP_KEY_KIND") != "demo":
            raise ValueError("請僅對真正的Demo Key設定FOOD_MAP_KEY_KIND=demo；程式無法辨識Key是否綁定計費")
        self.mode, self.budget = mode, budget
        self.transport = transport or self._http

    def _http(self, req):
        with ur.urlopen(req, timeout=15) as response:
            return json.load(response)

    def request(self, endpoint, mask, body=None):
        self.budget.reserve()
        req = ur.Request("https://places.googleapis.com/v1/"+endpoint, data=json.dumps(body).encode() if body is not None else None, headers={"X-Goog-Api-Key":self.key, "X-Goog-FieldMask":mask, "Content-Type":"application/json"}, method="POST" if body is not None else "GET")
        try:
            return self.transport(req)
        except urllib.error.HTTPError as error:
            if error.code in (403, 429):
                raise StopIteration("Google拒絕或配額不足；本次停止，不自動切換付費Key") from None
            raise RuntimeError(f"Google HTTP {error.code}；未保存回應內容") from None
        except Exception:
            raise RuntimeError("Google請求失敗；未輸出Key或回應內容") from None

    def search(self, job):
        body = {"textQuery":job["category"]+" 餐飲", "pageSize":20, "languageCode":"zh-TW", "regionCode":"TW", "locationRestriction":{"rectangle":{"low":{"latitude":job["south"],"longitude":job["west"]}, "high":{"latitude":job["north"],"longitude":job["east"]}}}}
        if job.get("page_token"):
            body["pageToken"] = job["page_token"]
        # IDs-only fixed mask: never silently adds paid displayName/website fields.
        return self.request("places:searchText", "places.id,nextPageToken", body)

    def website(self, place_id):
        if self.mode != "demo":
            raise ValueError("ids-only模式禁止可能計費的websiteUri查詢")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", place_id):
            raise ValueError("Invalid Place ID")
        return self.request("places/"+place_id, "id,websiteUri").get("websiteUri")


def seed_jobs(grids, categories):
    # Prioritize the district office area; every other grid remains queued.
    ordered = sorted(grids, key=lambda g:(g["center_lat"]-24.96725)**2+(g["center_lon"]-121.54194)**2)
    return [{**{k:g[k] for k in ("grid_id", "south", "west", "north", "east")}, "category":cat, "level":250, "status":"pending", "count":0} for g in ordered for cat in categories]


def advance(job, payload):
    ids = [x["id"] for x in payload.get("places", []) if x.get("id")]
    job["count"] += len(ids)
    job["page_token"] = payload.get("nextPageToken", "")
    if not job["page_token"]:
        job["status"] = "needs_subdivision" if job["count"] >= 60 else "query_returned_not_census_complete"
    return ids


def children(job):
    south, west, north, east = (job[k] for k in ("south","west","north","east"))
    midlat, midlon = (south+north)/2, (west+east)/2
    result = []
    for i, (s,n) in enumerate(((south,midlat),(midlat,north))):
        for j, (w,e) in enumerate(((west,midlon),(midlon,east))):
            result.append({"grid_id":job["grid_id"]+f"-S{i}{j}","category":job["category"],"south":s,"north":n,"west":w,"east":e,"level":job["level"]/2,"status":"pending","count":0})
    return result


@contextmanager
def lock():
    PRIVATE.mkdir(parents=True, exist_ok=True)
    if PRIVATE.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Private runtime must be outside the served website")
    path = PRIVATE / "pipeline.lock"
    try:
        f = path.open("x", encoding="utf-8")
    except FileExistsError:
        raise RuntimeError("另一個流程執行中；如前次異常結束，確認沒有程序後刪除private/pipeline.lock") from None
    try:
        with f:
            f.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def csv_write(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({k:"'"+str(v) if str(v).lstrip().startswith(("=","+","-","@")) else v for k,v in r.items()})


def existing_seeds():
    with (ROOT / "audit/restaurant-audit.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    result = []
    managed = {r["id"] for r in read(ROOT / "audit/pipeline-verified.json", [])}
    registry = {r['id']:r for r in read(ROOT / 'audit/qualification-registry.json', {}).get('records', [])}
    raw_osm = {f"osm-{e['type']}-{e['id']}":e for e in read(ROOT / "audit/osm-restaurants.json", {}).get("elements", [])}
    for r in rows:
        decision = registry.get(r['ID'], {})
        known_positive = decision.get('qualification_status') == 'qualified' if decision else r.get('本輪納入判定') == 'confirmed'
        if r.get("三公里範圍") != "範圍內" or (known_positive and r["ID"] not in managed):
            continue
        if decision:
            r = dict(r, 店家名稱=decision['name'], 分店=decision.get('branch',''), 地址=decision.get('address',''))
        # Never use a Google response as stored restaurant identity or coordinates.
        sources = [u for u in split_urls(r.get("來源網址")) if not (up.urlsplit(u).hostname or "").endswith(("google.com", "google.com.tw"))]
        urls = list(dict.fromkeys(split_urls(r.get("官方網站線索"))+split_urls(r.get("候選點餐網址"))))
        urls = list(dict.fromkeys(urls+decision.get('known_urls', [])))
        urls = [u for u in urls if merchant_url(u)]
        if not urls:
            continue
        try:
            coords = [float(r["緯度"]), float(r["經度"])]
        except (ValueError, KeyError):
            coords = None
        independent = False
        # A merged CSV may contain later Google corrections. Check the actual
        # independent snapshot rather than treating any OSM citation as proof.
        for source_id in r.get("原始OSM_ID", "").split(" | "):
            element = raw_osm.get(source_id)
            if not element:
                continue
            tags = element.get("tags", {})
            original_name = tags.get("name:zh") or tags.get("name", "")
            original_address = tags.get("addr:full") or "".join(tags.get(k, "") for k in ("addr:city","addr:district","addr:subdistrict","addr:street","addr:place")) + (tags["addr:housenumber"]+"號" if tags.get("addr:housenumber") else "")
            original_coords = [element.get("lat"),element.get("lon")] if "lat" in element else [element.get("center", {}).get("lat"),element.get("center", {}).get("lon")]
            address_key = lambda a:re.sub(r"^\d{3,6}", "", norm(a))
            if original_name and original_address and norm(original_name) == norm(r["店家名稱"]) and address_key(original_address) == address_key(r["地址"]) and all(isinstance(x,(float,int)) for x in original_coords):
                independent = True
                coords = original_coords
                break
        result.append({"id":r["ID"], "name":r["店家名稱"], "branch":r.get("分店", ""), "address":r["地址"], "coordinates":coords, "category":r.get("餐飲類型", "其他餐飲類別"), "urls":urls, "identity_sources":sources, "independent_identity":independent})
    seen = {s["id"] for s in result}
    result.extend(s for s in read(ROOT / "audit/pipeline-candidates.json", []) if s["id"] not in seen)
    seen = {s['id'] for s in result}
    for record in registry.values():
        if record['id'] in seen or record.get('qualification_status') == 'qualified' or record.get('scope_excluded'):
            continue
        urls = [u for u in dict.fromkeys([*record.get('known_urls', []), *record.get('sources', [])]) if merchant_url(u)]
        if urls:
            result.append(dict(id=record['id'],name=record['name'],branch=record.get('branch',''),address=record.get('address',''),
                               coordinates=None,category=record.get('category','其他'),urls=urls,
                               identity_sources=record.get('sources',[]),independent_identity=False))
    return result


def json_objects(data):
    if isinstance(data, dict):
        yield data
        for value in data.values():
            yield from json_objects(value)
    elif isinstance(data,list):
        for value in data:
            yield from json_objects(value)


def merchant_seeds(page):
    """Identity must be self-published by merchant JSON-LD, not Google fields."""
    if page.get("http_status") != 200 or page.get("clipped") or page.get("error") or page.get("redirect_needs_review") or not merchant_url(page.get("url", "")):
        return []
    p = parse(page.get("body", ""))
    results = []
    for obj in json_objects(p.jsonld):
        types = obj.get("@type", [])
        types = [types] if isinstance(types,str) else types
        if not set(types).intersection({"Restaurant","CafeOrCoffeeShop","Bakery","FastFoodRestaurant","FoodEstablishment"}):
            continue
        address, geo = obj.get("address"), obj.get("geo")
        if not isinstance(address,dict) or not isinstance(geo,dict) or not obj.get("name"):
            continue
        try:
            coordinates = [float(geo["latitude"]),float(geo["longitude"])]
        except (ValueError,TypeError,KeyError):
            continue
        if not (-90 <= coordinates[0] <= 90 and -180 <= coordinates[1] <= 180):
            continue
        addr = "".join(str(address.get(k,"")) for k in ("addressRegion","addressLocality","streetAddress"))
        if not addr:
            continue
        own_url = up.urljoin(page["url"], obj.get("url") or page["url"])
        if up.urlsplit(own_url).hostname != up.urlsplit(page["url"]).hostname:
            continue
        key = "merchant-" + hashlib.sha256((norm(obj["name"])+norm(addr)).encode()).hexdigest()[:16]
        links = [up.urljoin(page["url"], u) for u in p.links]
        candidates = [page["url"]]+[u for u in links if merchant_url(u) and (platform(u) != "店家官網" or re.search("order|訂餐|點餐",u,re.I))]
        results.append({"id":key,"name":obj["name"],"branch":"","address":addr,"coordinates":coordinates,"category":"其他餐飲類別","urls":list(dict.fromkeys(candidates)),"identity_sources":[page["url"]],"independent_identity":True,"identity_source_type":"merchant_self_published_jsonld","checked_at":now()})
    return results


def store_merchant_seeds(page):
    candidates = read(ROOT / "audit/pipeline-candidates.json", [])
    seen = {s["id"] for s in candidates}
    seeds = merchant_seeds(page)
    added = 0
    for seed in seeds:
        if seed["id"] not in seen:
            candidates.append(seed)
            seen.add(seed["id"])
            added += 1
    save(ROOT / "audit/pipeline-candidates.json", candidates)
    return {"found":len(seeds), "added":added}


def drain_google_details(places, state, web, persist):
    """Resume older unfinished IDs before searching more grids.

    Older versions stored checked IDs without outcomes; backfill their outcomes
    once, after IDs that were never checked. No Google business fields persist.
    """
    outcomes = state.setdefault("detail_outcomes", {})
    checked = set(state.setdefault("detail_checked_ids", []))
    queued = sorted(state.get("place_ids", []), key=lambda pid:pid in checked)
    for place_id in queued:
        if place_id in outcomes:
            continue
        url = places.website(place_id)
        state["google_last_success"] = now()
        status, reason = "no_website", "Google未回傳官網，需從Maps商家追查官方入口"
        if url and merchant_url(url):
            page = web.get(url)
            imported = store_merchant_seeds(page)
            if imported["found"]:
                status, reason = "independent_candidates_ready", "已從店家網頁取得獨立候選資料，仍須驗證實際訂餐服務"
            elif page.get("error") or page.get("http_status") != 200:
                status, reason = "website_unreadable", "官網受限或連線失敗："+str(page.get("error") or page.get("http_status"))
            else:
                status, reason = "merchant_identity_missing", "官網已讀，但未取得含名稱、完整地址與座標的店家JSON-LD；需瀏覽器複查"
        elif url:
            status, reason = "website_not_eligible", "回傳連結不適合直接作為店家自主訂餐來源，需另查"
        outcomes[place_id] = {"status":status,"reason":reason,"checked_at":now()}
        if place_id not in checked:
            state["detail_checked_ids"].append(place_id)
            checked.add(place_id)
        persist()
        print("Google候選後續查核："+status, flush=True)


def export_google_queue(state):
    outcomes = state.get("detail_outcomes", {})
    checked = set(state.get("detail_checked_ids", []))
    browser_reviews = {r["place_id"]:r for r in read(ROOT / "audit/pipeline-browser-reviews.json", []) if r.get("place_id")}
    rows = []
    for place_id in state.get("place_ids", []):
        result = outcomes.get(place_id, {})
        status = result.get("status") or ("legacy_details_need_backfill" if place_id in checked else "details_pending")
        reason = result.get("reason") or ("舊版已查但未保存具體原因；下次補查" if place_id in checked else "已找到Place ID，達單次上限前尚未查官網；下次優先續查")
        rows.append({"Place ID":place_id,"處理階段":status,"待查原因":reason,"Google Maps查核入口":"https://www.google.com/maps/search/?"+up.urlencode({"api":"1","query":"place","query_place_id":place_id}),"查核時間":result.get("checked_at", "")})
        review = browser_reviews.get(place_id)
        if review:
            rows[-1].update({"瀏覽器確認店名":review["name"],"母清單ID":review["match_id"],"瀏覽器驗證狀態":review["status"],"瀏覽器納入判定":review["qualification"],"瀏覽器驗證來源":" | ".join(review["source_urls"]),"瀏覽器查核日期":review["checked_at"]})
    csv_write(ROOT / "audit/pipeline-google-review.csv",rows,["Place ID","處理階段","待查原因","Google Maps查核入口","查核時間","瀏覽器確認店名","母清單ID","瀏覽器驗證狀態","瀏覽器納入判定","瀏覽器驗證來源","瀏覽器查核日期"])
    return rows


def progress_summary(state, mode):
    outcomes = state.get("detail_outcomes", {})
    checks = read(ROOT / "audit/pipeline-checks.json", {})
    return {"checked_at":now(),"google_mode":mode,"google_last_success":state.get("google_last_success"),"jobs":len(state["jobs"]),"pending_queries":sum(j["status"] == "pending" for j in state["jobs"]),"stored_place_ids":len(state["place_ids"]),"details_pending":sum(pid not in outcomes for pid in state["place_ids"]),"details_never_attempted":sum(pid not in state.get("detail_checked_ids", []) for pid in state["place_ids"]),"independent_merchant_candidates":len(read(ROOT / "audit/pipeline-candidates.json", [])),"skipped_known_unqualified":state.get("skipped_known_unqualified",0),"ordering_pending":sum(r.get("qualification") == "pending" for r in checks.values()),"ordering_confirmed":sum(r.get("qualification") == "confirmed" for r in checks.values()),"website_stores":len(read(ROOT / "stores.json", {}).get("stores", [])),"google_calls_today":state["google_daily_calls"].get(now()[:10],0),"last_google_stop_reason":state.get("google_stop_reason"),"full_census_complete":False,"key_saved_to_website":False}


def check_seeds(config, state, web):
    try:
        from .review_registry import skip_known_unqualified
    except ImportError:
        from review_registry import skip_known_unqualified
    results = read(ROOT / "audit/pipeline-checks.json", {})
    seed_list = existing_seeds()
    registry = read(ROOT / 'audit/qualification-registry.json', {})
    state['skipped_known_unqualified'] = 0
    if not config.get('recheck_known_unqualified', False):
        original_count = len(seed_list)
        seed_list = [s for s in seed_list if not skip_known_unqualified(s, registry, results.get(s['id'], {}).get('candidate_urls', []))]
        state['skipped_known_unqualified'] = original_count-len(seed_list)
        if state['skipped_known_unqualified']:
            print(f"略過 {state['skipped_known_unqualified']} 筆已查核且無新入口的不符合店家", flush=True)
    # Oldest first; repeated invocations advance rather than checking the same URLs.
    seed_list.sort(key=lambda s:results.get(s["id"], {}).get("checked_at", ""))
    published = read(ROOT / "audit/pipeline-verified.json", [])
    published_by_id = {r["id"]:r for r in published}
    for seed in seed_list[:config["website_checks_per_run"]]:
        previous = results.get(seed["id"], {})
        visits = []
        candidates = list(dict.fromkeys(seed["urls"]+previous.get("candidate_urls", [])))
        last_checked = {v["url"]:v["checked_at"] for v in previous.get("visits", [])}
        candidates.sort(key=lambda u:last_checked.get(u,""))
        confirmed = None
        cursor = 0
        while cursor < len(candidates) and len(visits) < config["links_per_site"]:
            url = candidates[cursor]
            cursor += 1
            page = web.get(url)
            store_merchant_seeds(page)
            verdict = verify(page, seed)
            visits.append({"url":url,"final_url":page.get("url"),"http_status":page.get("http_status"),"result":verdict["reason"],"services":verdict["services"],"checked_at":now()})
            if verdict["qualification"] == "confirmed" and seed["independent_identity"]:
                confirmed = {**seed,"ordering_url":verdict["url"],"services":verdict["services"],"evidence":verdict["reason"],"checked_at":now(),"system":platform(verdict["url"])}
                break
            if page.get("http_status") == 200:
                for link in parse(page.get("body", "")).links:
                    resolved = up.urljoin(page["url"], link)
                    if merchant_url(resolved) and (platform(resolved) != "店家官網" or re.search(r"order|ordering|訂餐|點餐", resolved, re.I)) and resolved not in candidates:
                        candidates.append(resolved)
        # Remaining links are retained for a later bounded run, not discarded.
        results[seed["id"]] = {"id":seed["id"],"name":seed["name"],"checked_at":now(),"qualification":"confirmed" if confirmed else "pending", "visits":visits, "candidate_urls":candidates, "reason":confirmed["evidence"] if confirmed else "需瀏覽器確認分店、取餐方式與可選時段；未知不排除"}
        if confirmed:
            published_by_id[seed["id"]] = confirmed
        elif seed["id"] in published_by_id:
            published_by_id[seed["id"]]["last_recheck_pending"] = now()
        save(ROOT / "audit/pipeline-checks.json", results)
        save(ROOT / "audit/pipeline-verified.json", list(published_by_id.values()))
        print(f"已檢查 {seed['id']}：{results[seed['id']]['qualification']}", flush=True)
    return results


def publish_verified():
    data = read(ROOT / "stores.json", {})
    seen = {s["id"] for s in data["stores"]}
    checks = read(ROOT / "audit/pipeline-checks.json", {})
    approved = {r["id"]:r for r in read(ROOT / "audit/pipeline-verified.json", [])}
    def identity(row):
        name, branch = norm(row.get("name", "")), norm(row.get("branch", ""))
        return (name if name.endswith(branch) else name+branch, re.sub(r"^\d{3,6}","",norm(row.get("address", ""))))
    identities = {identity(s) for s in data["stores"]}
    for store in data["stores"]:
        check = checks.get(store["id"])
        for method in store.get("ordering", []):
            if check and method.get("verification", {}).get("method") == "static-merchant-form":
                method["active"] = check["qualification"] == "confirmed"
                method["verification"]["lastRecheck"] = check["checked_at"]
                current = approved.get(store["id"])
                if method["active"] and current and merchant_url(current["ordering_url"]):
                    method["url"] = current["ordering_url"]
                    method["services"] = current["services"]
                    method["verification"]["evidence"] = current["evidence"]
                    method["verification"]["checkedAt"] = current["checked_at"]
    for r in read(ROOT / "audit/pipeline-verified.json", []):
        if r["id"] in seen or identity(r) in identities or r.get("last_recheck_pending") or not r.get("independent_identity") or not r.get("coordinates") or not r.get("services") or not merchant_url(r.get("ordering_url", "")):
            continue
        lat, lon = r["coordinates"]
        a, b = map(math.radians, (lat-24.982899,lon-121.541351))
        h = math.sin(a/2)**2+math.cos(math.radians(lat))*math.cos(math.radians(24.982899))*math.sin(b/2)**2
        if 6371008.8*2*math.atan2(math.sqrt(h), math.sqrt(max(0,1-h))) > 3000:
            continue
        category = next((c for c in ("早餐","便當","麵食","漢堡","飲料") if c in r["category"]), "麵食" if "麵店" in r["category"] else "其他餐飲")
        data["stores"].append({"id":r["id"],"name":r["name"],"branch":r.get("branch", ""),"category":category,"categories":[category],"address":r["address"],"coordinates":r["coordinates"],"sources":r["identity_sources"]+[r["ordering_url"]],"verifiedAt":r["checked_at"][:10],"services":r["services"],"ordering":[{"label":"官方線上點餐","type":"website","url":r["ordering_url"],"services":r["services"],"verification":{"method":"static-merchant-form","checkedAt":r["checked_at"],"evidence":r["evidence"],"scope":"store"}}],"notes":"自動確認分店訂餐表單與取餐時段；未送出訂單。費用依店家系統。"})
        seen.add(r["id"])
        identities.add(identity(r))
    save(ROOT / "stores.json", data)


def export_checks():
    checks = read(ROOT / "audit/pipeline-checks.json", {})
    reviews = {r["match_id"]:r for r in read(ROOT / "audit/pipeline-browser-reviews.json", [])}
    queue = [{"ID":r["id"],"店家名稱":r["name"],"驗證狀態":r["qualification"],"候選點餐網址":" | ".join(r["candidate_urls"]),"原因":r["reason"],"檢查日期":r["checked_at"]} for r in checks.values()]
    for row in queue:
        review = reviews.get(row["ID"])
        if review:
            row.update({"瀏覽器納入判定":review["qualification"],"瀏覽器驗證狀態":review["status"],"瀏覽器確認點餐網址":" | ".join(review.get("ordering_urls", [])),"瀏覽器查核日期":review["checked_at"]})
    csv_write(ROOT / "audit/pipeline-review-queue.csv", queue, ["ID","店家名稱","驗證狀態","候選點餐網址","原因","檢查日期","瀏覽器納入判定","瀏覽器驗證狀態","瀏覽器確認點餐網址","瀏覽器查核日期"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["plan","discover","check","publish","run","status"])
    parser.add_argument("--mode", choices=["off","ids-only","demo"], default=None)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--details-demo", action="store_true", help="僅Demo Key：在記憶體讀官網，不能匯出Google商家資料")
    args = parser.parse_args(argv)
    config = read(CONFIG, {})
    if args.limit is not None:
        if not 1 <= args.limit <= 50:
            parser.error("limit必須1–50")
        config["website_checks_per_run"] = args.limit
        config["max_google_calls_per_run"] = min(args.limit, config["max_google_calls_per_run"])
    with lock():
        state_path = PRIVATE / "state.json"
        state = read(state_path, {"jobs":[],"place_ids":[],"google_daily_calls":{},"detail_checked_ids":[]})
        persist = lambda:save(state_path,state)
        if args.command in ("plan","discover","run") and not state["jobs"]:
            state["jobs"] = seed_jobs(read(ROOT / "audit/census/grid-250.json", []),read(ROOT / "audit/census/categories.json", []))
            persist()
        mode = args.mode or config["google_mode"]
        if args.details_demo and mode != "demo":
            raise ValueError("--details-demo必須搭配--mode demo；未送出Google請求")
        web = Web(config)
        if args.command in ("discover","run") and mode != "off":
            places = Places(mode, Budget(config,state,persist))
            try:
                if args.details_demo:
                    drain_google_details(places,state,web,persist)
                for job in list(state["jobs"]):
                    if job["status"] != "pending":
                        continue
                    try:
                        payload = places.search(job)
                    except RuntimeError:
                        if job.get("page_token"):
                            job.pop("page_token",None)
                            job["count"] = 0
                            job["last_error"] = "分頁請求失敗；下輪從本查詢第一頁重查"
                            persist()
                        raise
                    state["google_last_success"] = now()
                    ids = advance(job,payload)
                    state["place_ids"] = list(dict.fromkeys(state["place_ids"]+ids))
                    if job["status"] == "needs_subdivision" and job["level"] > 31.25:
                        state["jobs"].extend(children(job))
                        job["status"] = "subdivided_pending_children"
                    persist()
                    if args.details_demo:
                        drain_google_details(places,state,web,persist)
                    print(f"Google查詢 {job['grid_id']} {job['category']}：{job['status']}",flush=True)
            except StopIteration as error:
                state["google_stop_reason"] = str(error)
                print(str(error))
                persist()
        elif args.command == "discover":
            print("Google預設關閉；使用--mode demo或--mode ids-only，Key僅從環境變數讀取")
        if args.command in ("check","run"):
            check_seeds(config,state,web)
            export_checks()
        if args.command in ("publish","run"):
            save(ROOT / "audit/pipeline-status.json", progress_summary(state, mode))
            publish_verified()
            export_checks()
            subprocess.run([sys.executable,"-X","utf8",str(ROOT / "audit/build_audit.py")],check=True,stdout=subprocess.DEVNULL)
        state["last_run"] = now()
        persist()
        export_google_queue(state)
        summary = progress_summary(state, mode)
        save(ROOT / "audit/pipeline-status.json",summary)
        print(json.dumps(summary,ensure_ascii=False))
        print(f"搜尋找到{summary['stored_place_ids']}個Place ID；獨立店家資料{summary['independent_merchant_candidates']}筆；訂餐待確認{summary['ordering_pending']}筆；自動通過{summary['ordering_confirmed']}筆；網站{summary['website_stores']}家。")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError) as error:
        print(str(error),file=sys.stderr)
        raise SystemExit(2)
