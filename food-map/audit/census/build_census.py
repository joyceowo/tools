"""Merge attributed agent evidence into the CSV audit; never infer Maps coverage.

Called by audit/build_audit.py. No network, no restaurant scraping, no orders.
"""
import csv
import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse, quote

HERE = Path(__file__).resolve().parent
CENTER = (24.982899, 121.541351)
EARTH = 6371008.8
REQUIRED = ["店家名稱", "餐飲類型", "地址", "距離大坪林站（公尺）", "Google Maps 網址", "是否支援自取", "是否支援店家外送", "點餐系統名稱", "官方點餐網址", "LINE 點餐網址", "額外服務費", "外送費", "最低消費", "驗證狀態", "驗證來源"]
ASSIGNMENTS = {
    "G250-R11-C11": "census_south", "G250-R11-C12": "census_south",
    "G250-R12-C11": "census_north", "G250-R12-C12": "census_north",
    "G250-R18-C10": "audit_csv", "G250-R05-C17": "audit_csv",
}


def read(name, default):
    p = HERE / name
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else default


def array(value):
    return value if isinstance(value, list) else [] if value is None else [value]


def text(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return "" if value is None else str(value)


def combine(*items):
    return " | ".join(dict.fromkeys(part.strip() for item in items for part in text(item).split(" | ") if part.strip()))


def urls(value):
    return [v for v in array(value) if isinstance(v, str) and v.startswith(("https://", "http://"))]


def csv_write(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({k: "'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v for k, v in row.items()})


def coordinates(finding):
    c = finding.get("coordinates")
    if isinstance(c, dict):
        c = [c.get("latitude", c.get("lat")), c.get("longitude", c.get("lon", c.get("lng")))]
    return c if isinstance(c, list) and len(c) == 2 and all(isinstance(n, (float, int)) for n in c) else None


def distance(c):
    a, b, x, y = map(math.radians, (*CENTER, *c))
    h = math.sin((x-a)/2)**2 + math.cos(a)*math.cos(x)*math.sin((y-b)/2)**2
    return EARTH*2*math.atan2(math.sqrt(h), math.sqrt(max(0, 1-h)))


def platform(url):
    host = urlparse(url).hostname or ""
    for domain, label in [("nidin.shop", "你訂"), ("iding.tw", "微碧"), ("weiby.tw", "微碧"), ("quickclick.cc", "快一點"), ("ichefpos.com", "iCHEF"), ("oddle.me", "Oddle"), ("inline.app", "inline"), ("line.me", "LINE"), ("lin.ee", "LINE"), ("apps.apple.com", "官方APP候選")]:
        if host == domain or host.endswith("." + domain):
            return label
    return "其他（待確認）"


def is_line(url):
    return (urlparse(url).hostname or "") in ("line.me", "lin.ee")


def is_marketplace(url):
    host = urlparse(url).hostname or ""
    return any(host == d or host.endswith("." + d) for d in ("ubereats.com", "foodpanda.com", "foodpanda.com.tw"))


def normalized(value):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text(value)).lower())


def same_name_address(row, finding):
    a = re.sub(r"^\d{3,6}", "", normalized(row.get("地址")))
    b = re.sub(r"^\d{3,6}", "", normalized(finding.get("address")))
    left, right = normalized(row.get("店家名稱")), normalized(finding.get("name"))
    name_matches = left == right or (len(left) >= 3 and right == left + normalized(row.get("分店")))
    return bool(a and a == b and name_matches)


def build(base_rows):
    rows = [dict(r) for r in base_rows]
    legacy_fields = list(rows[0]) if rows else ["ID"]
    by_id = {key: r for r in rows for key in [r["ID"], *r.get("原始OSM_ID", "").split(" | ")] if key}
    original_ids = {r["ID"] for r in rows}
    for r in rows:
        candidates = [u for u in r.get("實際訂餐網址", "").split(" | ") if u.startswith("http") and not is_marketplace(u)]
        r.update({"餐飲類型": r.get("餐飲分類", ""), "距離大坪林站（公尺）": r.get("距大坪林站公尺", ""), "Google Maps 網址": r.get("GoogleMaps查找網址", ""), "是否支援自取": r.get("線上自取", "未確認"), "是否支援店家外送": r.get("店家外送", "未確認"), "點餐系統名稱": combine(*[platform(u) for u in candidates]) or "未確認", "官方點餐網址": "", "LINE 點餐網址": "", "額外服務費": "未確認", "外送費": "未確認", "最低消費": "未確認", "驗證狀態": "待確認（既有證據保留；未完成本輪分店複核）", "驗證來源": r.get("來源網址", ""), "候選點餐網址": combine(*candidates), "既有查核狀態": r.get("查核狀態", ""), "既有查核證據": r.get("查核證據", ""), "本輪查核證據": "", "本輪查核日期": "", "本輪查核代理": "", "Google Maps 來源狀態": "搜尋入口／既有來源；本輪未直接讀取", "本輪納入判定": "pending", "250公尺網格": "", "地址或定位疑義": "", "本輪處理": "未查核"})
    inputs = [("south-findings.json", "census_south"), ("north-findings.json", "census_north"), ("audit-findings.json", "audit_csv"), ("independent-verification.json", "census_verify"), ("root-findings.json", "root"), ("root-maps-candidates.json", "root"), ("suhung-independent-review.json", "census_verify"), ("district-office-findings.json", "root"), ("api-browser-findings.json", "root"), ("user-followup-findings.json", "root"), ("gap-diagnosis-20261130.json", "root"), ("../pipeline-candidates.json", "merchant-pipeline")]
    source_counts = {}
    for name, agent in inputs:
        data = read(name, [])
        data = data if isinstance(data, list) else [data] if data.get("match_id") else data.get("findings", data.get("restaurants", data.get("entries", data.get("new_candidates", []))))
        source_counts[name] = len(data)
        for f in data:
            if name == "root-maps-candidates.json":
                f = dict(f, coordinates_verified=True, google_maps_verified=True,
                         google_maps_url="https://www.google.com/maps/place/" + quote(f["name"]) + "/data=" + f["map_data"],
                         source_urls=["https://www.google.com/maps/search/大坪林站+餐廳/"],
                         checked_at="2026-11-30", qualification="pending",
                         status="待確認：本輪讀取Maps搜尋結果；尚未完成自主點餐驗證",
                         evidence="root在一般餐廳搜尋及一次顯示更多後實際讀到店名、地址與商家定位；未把Maps線上點餐入口當成已符合直接向店家訂餐。")
            key = f.get("match_id") or f.get("existing_id") or f.get("id")
            r = by_id.get(key)
            if r is None:
                # Only exact name + address is safe without an explicit source ID.
                matches = [x for x in rows if same_name_address(x, f)]
                r = matches[0] if len(matches) == 1 else None
            if name == "../pipeline-candidates.json" and r is not None:
                # Automated discovery never downgrades a prior human review.
                continue
            if r is None:
                stable = key or "census-" + hashlib.sha256((text(f.get("name")) + "|" + text(f.get("address"))).encode()).hexdigest()[:14]
                r = {"ID": stable, "店家名稱": f.get("name", "未命名"), "分店": f.get("branch", ""), "地址": f.get("address", ""), "餐飲類型": text(f.get("category", "其他餐飲類別")), "額外服務費": "未確認", "外送費": "未確認", "最低消費": "未確認", "是否支援自取": "未確認", "是否支援店家外送": "未確認", "驗證狀態": "待確認", "本輪納入判定": "pending", "網站收錄": "否", "本輪處理": "未查核", "Google Maps 來源狀態": "未直接讀取"}
                rows.append(r)
                by_id[stable] = r
                c = coordinates(f)
                if c:
                    r["緯度"], r["經度"] = c
                    r["距離大坪林站（公尺）"] = round(distance(c))
                r["Google Maps 網址"] = f.get("google_maps_url") or f.get("google_maps_lookup_url", "")
            sources = urls(f.get("sources")) + urls(f.get("source_urls")) + urls(f.get("identity_sources")) + [x["source"] for x in f.get("personally_checked", []) if x.get("source", "").startswith("https://")]
            r["驗證來源"] = combine(r.get("驗證來源"), *sources)
            if isinstance(f.get('aliases'), list):
                r['店家別名'] = combine(r.get('店家別名'), *f['aliases'])
            if f.get('possible_shared_address_ids'):
                r['同址待核ID'] = combine(r.get('同址待核ID'), *array(f['possible_shared_address_ids']))
            if f.get('possible_duplicate_of'):
                r['疑似重複ID'] = combine(r.get('疑似重複ID'), *array(f['possible_duplicate_of']))
            ordering = [u for u in urls(f.get("ordering_urls")) if not is_marketplace(u)]
            r["候選點餐網址"] = combine(r.get("候選點餐網址"), *ordering, f.get("line_url"))
            if name == "../pipeline-candidates.json":
                r["候選點餐網址"] = combine(r.get("候選點餐網址"), *urls(f.get("urls")))
            if f.get("address") and r.get("地址") and f["address"] != r["地址"]:
                if re.sub(r"^\d{3,6}", "", normalized(r["地址"])) != re.sub(r"^\d{3,6}", "", normalized(f["address"])):
                    r["地址或定位疑義"] = combine(r.get("地址或定位疑義"), "來源地址待核對：" + text(f["address"]))
            if f.get("coordinates_verified") is True and coordinates(f):
                r["緯度"], r["經度"] = coordinates(f)
            if f.get("address_verified") is True and f.get("address"):
                r["地址"] = f["address"]
            if f.get("category") and not r.get("餐飲類型"):
                r["餐飲類型"] = text(f["category"])
            if f.get("google_maps_verified") is True and f.get("google_maps_url"):
                r["Google Maps 網址"] = f["google_maps_url"]
            # Carry-forward entries are not newly reviewed just because an agent exported them.
            reviewed = bool(f.get("checked_at")) and not re.search(r"本次未逐店|尚未逐店|未本次複查", text(f.get("status")))
            if not reviewed:
                continue
            r["本輪處理"] = "已查核（結果可能待確認）"
            r["本輪證據檔案"] = combine(r.get("本輪證據檔案"), name)
            r["本輪查核代理"] = combine(r.get("本輪查核代理"), agent)
            r["本輪查核日期"] = combine(r.get("本輪查核日期"), f.get("checked_at"))
            r["本輪查核證據"] = combine(r.get("本輪查核證據"), *array(f.get("evidence")), *array(f.get("review_reason")), f.get("recommendation"))
            r["驗證狀態"] = text(f.get("status") or f.get("decision")) or "待確認"
            for source, target in [("pickup", "是否支援自取"), ("delivery", "是否支援店家外送"), ("system", "點餐系統名稱"), ("service_fee", "額外服務費"), ("delivery_fee", "外送費"), ("min_order", "最低消費")]:
                if f.get(source) is not None and f.get(source) != "":
                    r[target] = text(f[source])
            qualification = f.get("qualification", "pending")
            if qualification not in ("confirmed", "pending", "excluded"):
                qualification = "pending"
            if qualification == "confirmed" and not (ordering and sources and any(text(f.get(s)).startswith("已確認") for s in ("pickup", "delivery"))):
                qualification = "pending"
            # Confirmed requires explicit agent finding + usable merchant link + service evidence.
            r["本輪納入判定"] = qualification
            if qualification == "confirmed" and ordering:
                r["官方點餐網址"] = combine(*[u for u in ordering if not is_line(u)])
                r["LINE 點餐網址"] = combine(*[u for u in ordering + urls(f.get("line_url")) if is_line(u)])
            else:
                r["官方點餐網址"] = ""
                r["LINE 點餐網址"] = ""
            if f.get("google_maps_verified") is True:
                r["Google Maps 來源狀態"] = "代理記錄直接讀取；請對照來源"
    auto_checks = read("../pipeline-checks.json", {})
    auto_verified = {r["id"]: r for r in read("../pipeline-verified.json", [])}
    for r in rows:
        check = auto_checks.get(r["ID"])
        if not check:
            continue
        r["自動驗證狀態"] = check["qualification"]
        r["自動檢查時間"] = check["checked_at"]
        r["自動網址檢查"] = text(check["visits"])
        r["候選點餐網址"] = combine(r.get("候選點餐網址"), *check.get("candidate_urls", []))
        approved = auto_verified.get(r["ID"])
        if check["qualification"] == "confirmed" and approved and approved.get("independent_identity") and approved.get("services") and approved.get("coordinates") and not is_marketplace(approved.get("ordering_url", "")):
            if r["本輪納入判定"] != "confirmed":
                r["本輪納入判定"] = "confirmed"
                r["驗證狀態"] = "自動確認：分店訂餐表單與未過期取餐時段；未送出訂單"
                r["官方點餐網址"] = approved["ordering_url"]
                r["是否支援自取"] = "已確認（靜態訂餐表單）" if "pickup" in approved["services"] else "未確認"
                r["是否支援店家外送"] = "已確認（店家訂餐表單；地址適用待試算）" if "store-delivery" in approved["services"] else "未確認"
                r["點餐系統名稱"] = approved["system"]
                r["本輪查核證據"] = combine(r.get("本輪查核證據"), approved["evidence"])
                r["驗證來源"] = combine(r.get("驗證來源"), approved["ordering_url"])
    grids = read("grid-250.json", [])
    categories = read("categories.json", [])
    lat_scale = EARTH * math.pi / 180
    lon_scale = lat_scale * math.cos(math.radians(CENTER[0]))
    members = {g["grid_id"]: [] for g in grids}
    from .independent_locations import approved_locations
    approved = approved_locations(read('entrance-round3-root-locations.json', []) + read('user-followup-root-locations.json', []))
    assert set(approved) <= {r['ID'] for r in rows}, 'Approved locations outside mother list'
    for r in rows:
        if r['ID'] in approved:
            location = approved[r['ID']]
            r['緯度'], r['經度'] = location['coordinates']
            r['驗證來源'] = combine(r.get('驗證來源'), location['coordinateSource'], *location['identity_sources'])
            r['本輪查核證據'] = combine(r.get('本輪查核證據'), location['evidence'])
        try:
            c = [float(r["緯度"]), float(r["經度"])]
            d = distance(c)
        except (ValueError, TypeError, KeyError):
            c, d = None, None
        r["距離大坪林站（公尺）"] = round(d) if d is not None else ""
        r["三公里範圍"] = "範圍內" if d is not None and d <= 3000 else "範圍外" if d is not None else "未定位"
        if d is not None and d > 3000:
            r["本輪納入判定"] = "excluded"
            r["驗證狀態"] = "排除：超出直線3公里（保留母清單來源）"
        elif d is None:
            r["本輪納入判定"] = "pending"
            r["驗證狀態"] = combine(r.get("驗證狀態"), "待確認範圍：缺少已核實座標")
        if c and d <= 3000:
            x, y = (c[1]-CENTER[1])*lon_scale, (c[0]-CENTER[0])*lat_scale
            hits = [g["grid_id"] for g in grids if g["x_min"] <= x < g["x_max"] and g["y_min"] <= y < g["y_max"]]
            assert len(hits) == 1, (r["ID"], hits)
            r["250公尺網格"] = hits[0]
            members[hits[0]].append(r)
        r["餐飲分類"] = r.get("餐飲分類") or r.get("餐飲類型", "")
        r["來源網址"] = combine(r.get("來源網址"), r.get("驗證來源"))
        # Existing UI/download consumers now see the conservative current determination too.
        r["查核狀態"] = r["驗證狀態"]
        r["線上自取"] = r.get("是否支援自取", "未確認")
        r["店家外送"] = r.get("是否支援店家外送", "未確認")
    from .workflow import merge, FIELDS as WORKFLOW_FIELDS
    workflow_status = merge(rows, HERE, read, combine, csv_write)
    assert original_ids <= {r["ID"] for r in rows}, "Never silently discard mother-list records"
    assert len({r["ID"] for r in rows}) == len(rows), "Duplicate stable IDs"
    rows.sort(key=lambda r: (r.get("距離大坪林站（公尺）") == "", r.get("距離大坪林站（公尺）") or 0, r["ID"]))
    extras = ["ID", "分店", "緯度", "經度", "三公里範圍", "250公尺網格", "本輪納入判定", "本輪處理", "候選點餐網址", "Google Maps 來源狀態", "地址或定位疑義", "本輪查核日期", "本輪查核代理", "本輪查核證據", "本輪證據檔案", "既有查核狀態", "既有查核證據"]
    extras += ["自動驗證狀態", "自動檢查時間", "自動網址檢查", "店家別名", "疑似重複ID", "同址待核ID"]
    fields = list(dict.fromkeys(REQUIRED + WORKFLOW_FIELDS + extras + legacy_fields))
    csv_write(HERE / "master-census.csv", rows, fields)
    csv_write(HERE.parent / "restaurant-audit.csv", rows, fields)
    csv_write(HERE / "eligible-restaurants.csv", [r for r in rows if r["本輪納入判定"] == "confirmed" and r["三公里範圍"] == "範圍內"], fields)
    csv_write(HERE.parent / "reviewed-restaurants.csv", [r for r in rows if r.get("網站收錄") == "是" or r.get("本次逐店複查") == "是" or r.get("本輪處理") == "已查核（結果可能待確認）"], fields)
    logs = []
    for filename in ("coverage-events.json", "south-search-log.json", "north-search-log.json", "audit-search-log.json", "south-browser-search-log.json", "north-browser-search-log.json", "root-search-log.json", "district-office-search-log.json", "parallel-north-search-log.json", "parallel-south-search-log.json", "parallel-west-search-log.json", "parallel-north-help-search-log.json", "parallel-root-search-log.json", "entrance-round2-1-search-log.json", "entrance-round2-2-search-log.json", "entrance-round2-3-search-log.json", "entrance-round3-1-search-log.json", "entrance-round3-2-search-log.json", "entrance-round3-3-search-log.json", "user-gap-sweep-search-log.json", "user-line-followup-search-log.json", "user-line-root-search-log.json"):
        raw = read(filename, [])
        sections = {"events": raw} if isinstance(raw, list) else {key: raw[key] for key in ("events", "searches", "logs", "queries", "opens", "actions") if isinstance(raw.get(key), list)}
        for section, entries in sections.items():
            for entry in entries:
                logs.append({"來源檔案": filename, "紀錄類別": section, "原始搜尋紀錄": text(entry)})
    csv_write(HERE / "search-events.csv", logs, ["來源檔案", "紀錄類別", "原始搜尋紀錄"])
    from .coverage import summarize as summarize_coverage
    coverage = summarize_coverage(read('coverage-events.json', {}).get('events', []), [g['grid_id'] for g in grids], categories)
    category_rows = []
    for g in grids:
        assigned = ASSIGNMENTS.get(g["grid_id"], "")
        office_members = [r for r in members[g["grid_id"]] if "district-office-findings.json" in r.get("本輪證據檔案", "")]
        if office_members:
            assigned = combine(assigned, "root（區公所周邊續查）")
        g.update(assigned_to=assigned, status="已分派；公開來源部分查核，Maps完整搜尋未完成" if assigned else "未搜尋", google_maps_complete=g['grid_id'] in coverage['full_grids'], completed_categories=sum((g['grid_id'],c) in coverage['completed'] for c in categories), result_limit_status="未能判斷：Maps部分內容及未完成逐格查詢；不可推定無上限", mother_list_count=len(members[g["grid_id"]]), district_office_reviewed_count=len(office_members))
        for category in categories:
            category_rows.append({"網格ID": g["grid_id"], "餐飲類型": category, "分派代理": assigned, "Google Maps 完成": "是" if (g['grid_id'],category) in coverage['completed'] else "否", "搜尋狀態": "已完成且有證據" if (g['grid_id'],category) in coverage['completed'] else "部分查核" if (g['grid_id'],category) in coverage['partial'] else "尚無本格本類完成證據", "說明": "完成狀態依coverage-events.json的搜尋、結果上限及主代理複查證據計算"})
    (HERE / "grid-250.json").write_text(json.dumps(grids, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    csv_write(HERE / "grid-250.csv", grids, list(grids[0]))
    csv_write(HERE / "grid-category-coverage.csv", category_rows, list(category_rows[0]))
    status = {"as_of": "2026-11-30", "reference": list(CENTER), "radius_meters": 3000, "grid_size_meters": 250, "grid_count": len(grids), "assigned_grid_count": len(ASSIGNMENTS), "google_maps_completed_grids": len(coverage["full_grids"]), "category_count": len(categories), "grid_category_tasks": len(category_rows), "completed_grid_category_tasks": len(coverage["completed"]), "mother_list_count": len(rows), "new_mother_list_records": len(rows)-len(base_rows), "within_radius": sum(r["三公里範圍"] == "範圍內" for r in rows), "unlocated": sum(r["三公里範圍"] == "未定位" for r in rows), "outside_radius": sum(r["三公里範圍"] == "範圍外" for r in rows), "current_review_count": sum(r.get("本輪處理") == "已查核（結果可能待確認）" for r in rows), "qualification_counts": dict(Counter(r["本輪納入判定"] for r in rows)), "agent_file_record_counts": source_counts, "search_event_count": len(logs), "maps_places_api_available": False, "root_maps_browser_available": True, "subagent_maps_browser_available": False, "full_census_complete": False, "temporarily_converged": False, "completed_audit_rounds": 0, "audit_new_rates": [], "convergence_requirements": "全部網格與分類完成查核，再有連續三輪完整補漏新增率低於1%；部分街巷查核不算完整補漏輪次", "limitations": ["未取得Google Maps/Places API；研究web工具直接開啟Maps失敗，子代理未取得IAB分頁能力", "root瀏覽器實際可讀Maps搜尋及商家，但Google顯示只顯示部分內容，未取得全量枚舉能力", "既有母清單主要來自OSM，不能冒充Google Maps全量名單", "Google Maps搜尋網址不表示已讀取商家，HTTP200不表示可訂餐", "費用未確認保持未確認；品牌配送條件不套用分店", "未知上限不視為無上限；尚無已完成的125公尺重查紀錄", "不限制候選數量；未確認店家持續保留"]}
    status["coverage_event_count"] = coverage["event_count"]
    status["partial_area_search_events"] = coverage["area_search_events"]
    status["coverage_source"] = "coverage-events.json"
    status["parallel_workflow"] = workflow_status
    status["website_stores"] = len(read("../../stores.json", {}).get("stores", []))
    status["verification_status_counts"] = dict(Counter(r["驗證狀態"] for r in rows))
    status["assigned_grid_count"] = sum(bool(g["assigned_to"]) for g in grids)
    status["district_office_reviewed_records"] = sum("district-office-findings.json" in r.get("本輪證據檔案", "") for r in rows)
    status["automated_pipeline"] = read("../pipeline-status.json", {})
    status["google_api_connection_verified"] = bool(status["automated_pipeline"].get("google_last_success"))
    if status["google_api_connection_verified"]:
        status["maps_places_api_available"] = True
        status["limitations"][0] = "Google API曾成功呼叫，時間見automated_pipeline；仍未完成所有網格／類別查核"
    (HERE / "census-status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(status, ensure_ascii=True, indent=2))
    return status


if __name__ == "__main__":
    raise SystemExit("Run python -X utf8 audit/build_audit.py from food-map")
