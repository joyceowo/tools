"""Rebuild the restaurant audit CSVs from attributed, reviewable local evidence.

No network access. OSM coverage is a source inventory, not a claim that all real
businesses were found or that any ordering service was verified.
"""
from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode, urlparse

ROOT = Path(__file__).resolve().parent
CENTER = (24.982899, 121.541351)
RADIUS = 3000
EARTH_RADIUS = 6371008.8
CATEGORIES = [
    "早餐", "早午餐", "便當", "自助餐", "小吃", "麵店", "飯類", "水餃", "滷味",
    "炸物", "鹹酥雞", "火鍋", "燒烤", "牛排", "義大利麵", "披薩", "漢堡",
    "中式料理", "台式料理", "日式料理", "韓式料理", "泰式料理", "越南料理",
    "異國料理", "素食", "健康餐盒", "咖啡廳", "飲料店", "甜點", "冰品",
    "烘焙", "宵夜", "外帶店", "其他餐飲類別",
]
PLATFORMS = ["google_maps", "ubereats", "foodpanda", "line", "weiby", "ichef", "quickclick", "oddle", "other"]
PLATFORM_NAMES = ["Google Maps點餐線索", "Uber Eats線索", "foodpanda線索", "LINE線索", "微碧線索", "iCHEF線索", "快一點線索", "Oddle線索", "其他點餐線索"]


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def distance(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return EARTH_RADIUS * 2 * math.atan2(math.sqrt(h), math.sqrt(max(0, 1 - h)))


def normalize(value):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", value or "").lower())


def values(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def unique(items):
    return list(dict.fromkeys(str(i) for i in items if i is not None and str(i).strip()))


def join(items):
    return " | ".join(unique(items))


def platform_for(url):
    host = urlparse(url).hostname or ""
    for domain, platform in [
        ("ubereats.com", "ubereats"), ("foodpanda.com", "foodpanda"), ("foodpanda.com.tw", "foodpanda"),
        ("line.me", "line"), ("lin.ee", "line"), ("iding.tw", "weiby"), ("weiby.tw", "weiby"),
        ("ichefpos.com", "ichef"), ("quickclick.cc", "quickclick"), ("oddle.me", "oddle"),
        ("google.com", "google_maps"), ("google.com.tw", "google_maps"),
    ]:
        if host == domain or host.endswith("." + domain):
            return platform
    return "other"


def infer_categories(tags, name):
    """Conservative discovery categories. Names/cuisine tags do not prove services."""
    result, basis = [], []
    cuisine = {part.strip().lower() for part in re.split(r"[;,]", tags.get("cuisine", "")) if part.strip()}
    mapping = {
        "breakfast": ["早餐"], "brunch": ["早午餐"], "bento": ["便當"],
        "buffet": ["自助餐"], "noodle": ["麵店"], "noodles": ["麵店"], "beef_noodle": ["麵店"], "ramen": ["麵店", "日式料理"],
        "dumpling": ["水餃"], "dumplings": ["水餃"], "hotpot": ["火鍋"], "hot_pot": ["火鍋"],
        "barbecue": ["燒烤"], "steak": ["牛排"], "steak_house": ["牛排"], "pasta": ["義大利麵"],
        "pizza": ["披薩"], "burger": ["漢堡"], "chinese": ["中式料理"],
        "taiwanese": ["台式料理"], "japanese": ["日式料理"], "korean": ["韓式料理"],
        "thai": ["泰式料理"], "vietnamese": ["越南料理"], "vegetarian": ["素食"],
        "vegan": ["素食"], "coffee": ["咖啡廳"], "coffee_shop": ["咖啡廳"], "bubble_tea": ["飲料店"],
        "tea": ["飲料店"], "ice_cream": ["冰品"], "dessert": ["甜點"],
        "fried_chicken": ["炸物"], "chicken": ["小吃"],
        "italian": ["異國料理"], "american": ["異國料理"], "mexican": ["異國料理"], "indian": ["異國料理"],
    }
    for term, cats in mapping.items():
        if term in cuisine:
            result += cats
            basis.append("OSM cuisine=" + tags.get("cuisine", ""))
    facility_mapping = {
        "cafe": "咖啡廳", "ice_cream": "冰品", "bakery": "烘焙",
        "pastry": "烘焙", "confectionery": "甜點", "tea": "飲料店", "coffee": "咖啡廳",
    }
    for key in ("amenity", "shop"):
        if tags.get(key) in facility_mapping:
            result.append(facility_mapping[tags[key]])
            basis.append("OSM " + key + "=" + tags[key])
    name_mapping = [
        (r"早餐|早安|美而美|麥味登|呷尚寶|弘爺", "早餐"), (r"早午餐|Brunch", "早午餐"),
        (r"便當|飯包|餐盒|池上", "便當"), (r"健康餐|健康.*盒|低卡", "健康餐盒"),
        (r"自助餐", "自助餐"), (r"小吃", "小吃"), (r"麵(?!包)|拉麵|麺", "麵店"),
        (r"飯|丼", "飯類"), (r"水餃|鍋貼|八方雲集", "水餃"), (r"滷味|滷.*坊", "滷味"),
        (r"炸物|炸雞|炸.*排", "炸物"), (r"鹹酥雞|鹽酥雞", "鹹酥雞"), (r"火鍋|涮涮|麻辣鍋|石頭鍋", "火鍋"),
        (r"燒烤|串燒|燒肉|炭烤", "燒烤"), (r"牛排", "牛排"), (r"義大利麵|PASTA", "義大利麵"),
        (r"披薩|比薩|PIZZA", "披薩"), (r"漢堡|BURGER|麥當勞", "漢堡"),
        (r"日式|壽司|居酒屋", "日式料理"), (r"韓式|韓國", "韓式料理"),
        (r"泰式|泰國", "泰式料理"), (r"越南", "越南料理"), (r"素食|蔬食", "素食"),
        (r"咖啡|COFFEE|CAFE", "咖啡廳"), (r"飲料|手搖|茶飲|五十嵐|50嵐", "飲料店"),
        (r"甜點|蛋糕|豆花", "甜點"), (r"冰品|冰店|冰淇淋|雪花冰|剉冰", "冰品"),
        (r"烘焙|麵包|餅舖|餅鋪|BAKERY", "烘焙"), (r"宵夜|深夜", "宵夜"),
        (r"外帶", "外帶店"),
    ]
    for pattern, cat in name_mapping:
        if re.search(pattern, name, re.I):
            result.append(cat)
            basis.append("名稱推定:" + cat)
    if tags.get("diet:vegetarian") in ("yes", "only") or tags.get("diet:vegan") in ("yes", "only"):
        result.append("素食")
        basis.append("OSM diet標籤")
    result = [cat for cat in CATEGORIES if cat in set(result)]
    return result or ["其他餐飲類別"], unique(basis) or ["OSM餐飲設施標籤；類別未確認"]


def base_row(id, name, branch="", coordinates=None):
    return {
        "id": id, "name": name, "branch": branch or "", "coordinates": coordinates,
        "categories": [], "classification_basis": [], "address": "", "sources": [], "raw_osm_ids": [],
        "official_website": "", "ordering_urls": [], "platform_clues": {p: [] for p in PLATFORMS},
        "pickup": "未確認", "store_delivery": "未確認", "status": "未確認",
        "evidence": "", "checked_at": "", "current_review": False, "website_listed": False,
        "next_step": "逐店開啟Google Maps、官方網站及社群連結，核對取餐方式及實際訂餐網址",
        "source_service_clues": [], "possible_duplicates": [], "http_checks": [],
    }


def same_business(left, right):
    if not left.get("coordinates") or not right.get("coordinates"):
        return False
    if normalize(left["name"]) != normalize(right["name"]):
        return False
    if left.get("branch") and right.get("branch") and normalize(left["branch"]) != normalize(right["branch"]):
        return False
    return distance(left["coordinates"], right["coordinates"]) <= 60


def merge_osm(row, osm):
    for key in ("sources", "raw_osm_ids", "classification_basis", "source_service_clues"):
        row[key] = unique(row[key] + osm[key])
    for platform in PLATFORMS:
        row["platform_clues"][platform] = unique(row["platform_clues"][platform] + osm["platform_clues"][platform])
    if not row["address"]:
        row["address"] = osm["address"]
    if not row["official_website"]:
        row["official_website"] = osm["official_website"]
    row["http_checks"] += osm["http_checks"]


def csv_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(name, fields, rows):
    with (ROOT / name).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_safe(row.get(key, "")) for key in fields})


def main():
    store_data = read_json(ROOT.parent / "stores.json", {"stores": []})
    osm_path = ROOT / "osm-restaurants.json"
    osm = read_json(osm_path, {"elements": []})
    complete_osm_response = osm_path.exists() and not osm.get("remark")
    manual = read_json(ROOT / "manual-audit.json", [])
    checks = read_json(ROOT / "website-checks.json", [])
    if isinstance(manual, dict):
        manual = manual.get("restaurants", manual.get("entries", []))
    if isinstance(checks, dict):
        checks = checks.get("checks", list(checks.values()))
    checks_by_id = {}
    for check in checks:
        identifiers = values(check.get("id")) + values(check.get("osm_ids"))
        for identifier in unique(identifiers):
            identifier = identifier if identifier.startswith("osm-") else "osm-" + identifier
            checks_by_id.setdefault(identifier, []).append(check)
    rows = []
    website_ids = set()
    for store in store_data["stores"]:
        row = base_row(store["id"], store["name"], store.get("branch"), store.get("coordinates"))
        row.update(categories=store.get("categories", [store.get("category", "其他餐飲類別")]), address=store.get("address") or "", sources=store.get("sources", []), classification_basis=["既有網站資料"], status="既有已確認（未本次複查）", checked_at=store.get("verifiedAt", ""), website_listed=True, next_step="依查核日期安排複查；不可推定目前即時接單")
        services = set()
        evidence = []
        for method in store.get("ordering", []):
            if method.get("active") is False:
                continue
            if method.get("url"):
                row["ordering_urls"].append(method["url"])
                row["platform_clues"][platform_for(method["url"])].append(method["url"])
            services.update(method.get("services", []))
            verification = method.get("verification", {})
            evidence += values(verification.get("evidence"))
        evidence += values(store.get("notes"))
        row["evidence"] = join(evidence) or "既有網站收錄之訂餐服務資料；本次尚未重新開啟驗證"
        row["pickup"] = "已確認（既有查核）" if "pickup" in services else "未確認"
        row["store_delivery"] = "已確認（既有查核）" if "store-delivery" in services else "未確認"
        rows.append(row)
        website_ids.add(store["id"])
    for element in osm.get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name:zh") or tags.get("name") or f"未命名餐飲點 {element['type']}/{element['id']}"
        coordinates = [element.get("lat"), element.get("lon")] if "lat" in element else [element.get("center", {}).get("lat"), element.get("center", {}).get("lon")]
        if any(x is None for x in coordinates):
            coordinates = None
        id = f"osm-{element['type']}-{element['id']}"
        row = base_row(id, name, tags.get("branch", ""), coordinates)
        row["categories"], row["classification_basis"] = infer_categories(tags, name)
        row["raw_osm_ids"] = [id]
        row["sources"] = [f"https://www.openstreetmap.org/{element['type']}/{element['id']}"]
        row["address"] = tags.get("addr:full") or "".join(tags.get(key, "") for key in ("addr:city", "addr:district", "addr:subdistrict", "addr:street", "addr:place")) + (tags.get("addr:housenumber", "") + "號" if tags.get("addr:housenumber") else "")
        row["official_website"] = tags.get("website", tags.get("contact:website", ""))
        row["evidence"] = "僅由OSM餐飲設施名單發現；店家目前營業與線上點餐能力均未確認"
        for key, value in tags.items():
            if any(term in key for term in ("website", "url", "facebook", "instagram", "line", "delivery", "takeaway", "order")):
                row["source_service_clues"].append(f"{key}={value}")
                if str(value).startswith(("https://", "http://")):
                    row["platform_clues"][platform_for(value)].append(value)
        row["http_checks"] = checks_by_id.get(id, [])
        matches = [candidate for candidate in rows if candidate["id"] == id or same_business(candidate, row)]
        if len(matches) == 1:
            merge_osm(matches[0], row)
        else:
            if matches:
                row["possible_duplicates"] += [candidate["id"] for candidate in matches]
            rows.append(row)
    by_id = {identifier: row for row in rows for identifier in [row["id"], *row["raw_osm_ids"]]}
    for manual_row in manual:
        row = by_id.get(manual_row.get("match_id", manual_row.get("id")))
        if row is None:
            candidate = base_row(manual_row["id"], manual_row["name"], manual_row.get("branch", ""), manual_row.get("coordinates"))
            matches = [item for item in rows if same_business(item, candidate)]
            row = matches[0] if len(matches) == 1 else candidate
            if row is candidate:
                rows.append(row)
                by_id[row["id"]] = row
        for key in ("name", "branch", "address", "coordinates", "official_website", "google_maps_url", "pickup", "store_delivery", "status", "evidence", "checked_at", "current_review", "next_step"):
            if key in manual_row:
                row[key] = manual_row[key]
        for key in ("sources", "ordering_urls"):
            row[key] = unique(row[key] + values(manual_row.get(key)))
        if manual_row.get("categories"):
            row["categories"] = manual_row["categories"]
            row["classification_basis"] = ["人工查核來源頁"]
        for platform, clues in manual_row.get("platform_clues", {}).items():
            if platform in row["platform_clues"]:
                row["platform_clues"][platform] = unique(row["platform_clues"][platform] + values(clues))
        row["website_listed"] = row["id"] in website_ids or bool(manual_row.get("website_listed", row["website_listed"]))
    for row in rows:
        row["distance"] = distance(CENTER, row["coordinates"]) if row["coordinates"] else None
        if row["distance"] is not None and row["distance"] > RADIUS:
            row["next_step"] = "超出本批3公里範圍；保留來源紀錄，勿混入本批網站新增名單"
    # The same coarse name in nearby nodes is a review hint, never an automatic merge.
    name_index = {}
    for row in rows:
        key = normalize(row["name"])
        for other in name_index.get(key, []):
            if row["coordinates"] and other["coordinates"] and distance(row["coordinates"], other["coordinates"]) <= 120:
                row["possible_duplicates"].append(other["id"])
                other["possible_duplicates"].append(row["id"])
        name_index.setdefault(key, []).append(row)
    rows.sort(key=lambda row: (row["distance"] is None, row["distance"] or 0, row["id"]))
    lat_scale = EARTH_RADIUS * math.pi / 180
    lon_scale = lat_scale * math.cos(math.radians(CENTER[0]))
    grid = []
    for y in range(-3500, 3501, 500):
        for x in range(-3500, 3501, 500):
            if math.hypot(x, y) > RADIUS + 400:
                continue
            coords = (CENTER[0] + y / lat_scale, CENTER[1] + x / lon_scale)
            members = [row for row in rows if row["distance"] is not None and row["distance"] <= RADIUS and distance(coords, row["coordinates"]) <= 400]
            grid.append((f"G{x:+05d}_{y:+05d}", coords, x, y, members))
    grids_for = {row["id"]: [] for row in rows}
    for gid, _, _, _, members in grid:
        for row in members:
            grids_for[row["id"]].append(gid)
    for row in rows:
        if row["distance"] is not None and row["distance"] <= RADIUS:
            assert grids_for[row["id"]], f"Uncovered point: {row['id']}"
    fields = ["ID", "店家名稱", "分店", "餐飲分類", "分類依據", "地址", "緯度", "經度", "距大坪林站公尺", "三公里範圍", "網格", "來源網址", "原始OSM_ID", "GoogleMaps查找網址", "官方網站線索", *PLATFORM_NAMES, "實際訂餐網址", "線上自取", "店家外送", "查核狀態", "查核證據", "查核日期", "本次逐店複查", "網站收錄", "OSM服務標籤線索", "疑似重複ID", "本次網址連線檢查", "HTTP狀態", "最後網址", "擷取標題", "點餐線索連結", "URL檢查錯誤", "下一步"]
    csv_rows = []
    for row in rows:
        checks = row["http_checks"]
        query = f"{row['name']} {row['branch']} {row['address']}".strip()
        if row["coordinates"] and not row["address"]:
            query += " " + ",".join(str(v) for v in row["coordinates"])
        result = {"ID": row["id"], "店家名稱": row["name"], "分店": row["branch"], "餐飲分類": join(row["categories"]), "分類依據": join(row["classification_basis"]), "地址": row["address"], "緯度": row["coordinates"][0] if row["coordinates"] else "", "經度": row["coordinates"][1] if row["coordinates"] else "", "距大坪林站公尺": round(row["distance"]) if row["distance"] is not None else "", "三公里範圍": "範圍內" if row["distance"] is not None and row["distance"] <= RADIUS else "範圍外" if row["distance"] is not None else "未定位", "網格": join(grids_for[row["id"]]), "來源網址": join(row["sources"]), "原始OSM_ID": join(row["raw_osm_ids"]), "GoogleMaps查找網址": row.get("google_maps_url") or "https://www.google.com/maps/search/?" + urlencode({"api": "1", "query": query}), "官方網站線索": row["official_website"], "實際訂餐網址": join(row["ordering_urls"]), "線上自取": row["pickup"], "店家外送": row["store_delivery"], "查核狀態": row["status"], "查核證據": row["evidence"], "查核日期": row["checked_at"], "本次逐店複查": "是" if row["current_review"] else "否", "網站收錄": "是" if row["website_listed"] else "否", "OSM服務標籤線索": join(row["source_service_clues"]), "疑似重複ID": join(row["possible_duplicates"]), "本次網址連線檢查": "已檢查（不代表可點餐）" if checks else "未檢查", "HTTP狀態": join(c.get("http_status") for c in checks), "最後網址": join(c.get("final_url") for c in checks), "擷取標題": join(c.get("page_title") for c in checks), "點餐線索連結": join(link for c in checks for link in values(c.get("ordering_links"))), "URL檢查錯誤": join(c.get("error") for c in checks), "下一步": row["next_step"]}
        for platform, label in zip(PLATFORMS, PLATFORM_NAMES):
            result[label] = join(row["platform_clues"][platform])
        csv_rows.append(result)
    write_csv("restaurant-audit.csv", fields, csv_rows)
    write_csv("reviewed-restaurants.csv", fields, [row for row in csv_rows if row["網站收錄"] == "是" or row["本次逐店複查"] == "是"])
    search_logs = read_json(ROOT / "search-log.json", [])
    search_rows = [{"查核日期": log["date"], "搜尋策略": log["strategy"], "搜尋字詞": log["query"], "來源網址": log["source"], "記錄店家數": log["captured_restaurants"], "搜尋狀態": log["status"], "下一步": log["next_step"]} for log in search_logs]
    write_csv("search-log.csv", ["查核日期", "搜尋策略", "搜尋字詞", "來源網址", "記錄店家數", "搜尋狀態", "下一步"], search_rows)
    grid_rows, category_rows = [], []
    for gid, coords, x, y, members in grid:
        reviewed = [row for row in members if row["current_review"]]
        grid_rows.append({"網格ID": gid, "中心緯度": round(coords[0], 7), "中心經度": round(coords[1], 7), "東西偏移公尺": x, "南北偏移公尺": y, "間距公尺": 500, "覆蓋半徑公尺": 400, "重疊說明": "相鄰中心距500公尺、覆蓋直徑800公尺；重疊點保留同一餐廳ID", "範圍內母清單數": len(members), "OSM批次查詢": "已取得完整回應；非實體店家完整普查" if complete_osm_response else "缺檔或回應錯誤；待補", "GoogleMaps逐格交叉搜尋": "尚未完成逐格人工搜尋", "逐店本次已複查數": len(reviewed), "資料上限或錯誤": osm.get("remark", "無回應remark；沒有使用out數量上限"), "下一步": "依行政里、道路、商圈與34類逐格交叉搜尋，補足OSM漏記及逐店GoogleMaps驗證"})
        for category in CATEGORIES:
            found = [row for row in members if category in row["categories"] or (category == "麵店" and "麵食" in row["categories"]) or (category == "飲料店" and "飲料" in row["categories"])]
            category_rows.append({"網格ID": gid, "餐飲分類": category, "來源標籤或名稱匹配數": len(found), "OSM分類檢視狀態": "已對區域回傳資料做標籤/名稱分類；未知標籤可能漏分" if complete_osm_response else "來源未完成", "Google分類搜尋狀態": "待逐格交叉搜尋", "本次逐店驗證數": sum(row["current_review"] for row in found), "母清單ID": join(row["id"] for row in found), "零筆說明": "0只表示來源沒有匹配，不表示區域沒有該類店家" if not found else ""})
    write_csv("scan-grid.csv", list(grid_rows[0]) if grid_rows else [], grid_rows)
    write_csv("category-coverage.csv", list(category_rows[0]) if category_rows else [], category_rows)
    summary = {"reference": list(CENTER), "radius_meters": RADIUS, "grid_spacing_meters": 500, "grid_coverage_radius_meters": 400, "category_count": len(CATEGORIES), "categories": CATEGORIES, "osm_element_count": len(osm.get("elements", [])), "osm_base_timestamp": osm.get("osm3s", {}).get("timestamp_osm_base"), "osm_remark": osm.get("remark"), "mother_list_count": len(rows), "in_radius_count": sum(row["distance"] is not None and row["distance"] <= RADIUS for row in rows), "unlocated_count": sum(row["distance"] is None for row in rows), "unnamed_osm_count": sum(row["name"].startswith("未命名餐飲點") for row in rows), "status_counts": dict(Counter(row["status"] for row in rows)), "current_review_count": sum(row["current_review"] for row in rows), "grid_count": len(grid), "category_coverage_rows": len(category_rows), "website_count": sum(row["website_listed"] for row in rows), "http_checked_rows": sum(bool(row["http_checks"]) for row in rows), "limitations": ["OSM完整回應不等於實體餐廳完整普查", "GoogleMaps搜尋網址只是待查入口，不表示已開啟或已驗證", "HTTP成功與點餐連結線索不等於已確認訂餐服務", "Google逐格及34類交叉搜尋仍須依實際scan log繼續", "分類部分來自名稱推定，缺少分類資訊的店家仍保留", "既有網站記錄保留原查核日期，沒有偽稱本次重查", "座標外圍的既有資料保留並明確標示範圍外"], "attribution": "Contains information from OpenStreetMap contributors, available under ODbL. https://www.openstreetmap.org/copyright"}
    (ROOT / "audit-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if (ROOT / "census" / "grid-250.json").exists():
        from census.build_census import build
        census_status = build(csv_rows)
        summary["legacy_source_mother_list_count"] = summary["mother_list_count"]
        summary["mother_list_count"] = census_status["mother_list_count"]
        summary["in_radius_count"] = census_status["within_radius"]
        summary["unlocated_count"] = census_status["unlocated"]
        summary["legacy_source_status_counts"] = summary["status_counts"]
        summary["status_counts"] = census_status["verification_status_counts"]
        summary["legacy_current_review_count"] = summary["current_review_count"]
        summary["current_review_count"] = census_status["current_review_count"]
        summary["legacy_grid"] = {"count": summary["grid_count"], "spacing_meters": 500, "coverage_radius_meters": 400, "category_coverage_rows": summary["category_coverage_rows"]}
        summary["grid_count"] = census_status["grid_count"]
        summary["grid_spacing_meters"] = 250
        summary["grid_coverage_radius_meters"] = None
        summary["category_coverage_rows"] = census_status["grid_category_tasks"]
        summary["active_grid_folder"] = "census"
        summary["census_250"] = census_status
        (ROOT / "audit-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Project the final merged CSV, including user follow-ups, on every rebuild.
    from build_public_audit import build as build_public_audit
    build_public_audit()
    print(json.dumps({k: v for k, v in summary.items() if k not in ("categories", "limitations")}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
