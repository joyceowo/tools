"""Materialize the observed Maps and merchant-page evidence; no network calls."""
import json
from pathlib import Path

ROOT = Path(__file__).parent
groups = [
    ("新店江陵里餐廳", [
        ("fuding", "福鼎湯包店", "二十張路22巷5號", 24.9820045, 121.5381389, ["中式料理", "水餃"]),
        ("wagyushabu", "和牛涮 新店民權店", "民權路100號2樓", 24.9831375, 121.5362962, ["火鍋", "日式料理"]),
        ("zhangweiji", "奇味番茄牛肉麵《張瑋記》大坪林店", "二十張路22巷1號", 24.9820343, 121.5383463, ["麵店"]),
        ("lazybrunch", "藍懶 LazyBrunch 大坪林", "民權路90巷20號", 24.9837232, 121.5361377, ["早午餐"]),
        ("xiangkou", "巷口見麵", "二十張路40號", 24.9813782, 121.5379396, ["麵店"]),
    ]),
    ("景美夜市餐飲", [
        ("chickenboss", "雞老闆 桶仔雞 景美店", "景文街27號", 24.9924972, 121.5413774, ["燒烤"]),
        ("something", "Something Cafe & Bistro", "景美街102號", 24.9893479, 121.5414031, ["咖啡廳"]),
        ("devilchicken", "魔王狂爆雞排 景美夜市店", "景美街9號", 24.9925978, 121.5416234, ["炸物"]),
        ("nightawake", "夜無眠 #景美吃飽再睡", "景後街131號1樓", 24.9905261, 121.5423849, ["其他餐飲類別"]),
        ("zhengbbq", "景美鄭家炭烤", "景文街51號", 24.9917198, 121.5414055, ["燒烤"]),
    ]),
    ("新店民權路咖啡飲料甜點", [
        ("leihong", "蕾烘咖啡", "民權路74號", 24.9832059, 121.5383932, ["咖啡廳"]),
        ("locallocal", "Local Local Coffee 咖啡再地", "民權路42巷18號", 24.9835522, 121.5400076, ["咖啡廳", "早餐", "便當"]),
        ("tianyutang", "天玉糖咖啡", "二十張路22巷7號", 24.9820322, 121.5380505, ["咖啡廳"]),
        ("komeda", "客美多咖啡 新店大坪林店", "民權路93號1樓", 24.9827271, 121.5372143, ["咖啡廳"]),
        ("blablabla", "Coffee blablabla 大坪林店", "民權路26號", 24.9830784, 121.5410747, ["咖啡廳"]),
        ("onceagain", "Once Again Cafe 再來咖啡新店店", "北新路三段105巷11-1號", 24.982021, 121.540577, ["咖啡廳"]),
        ("drinkeat", "DrinkEat Coffee Roasters 君飲咖啡", "二十張路40-1號", 24.98097, 121.5375387, ["咖啡廳"]),
        ("buttercake", "Butter Cake Café 奶油蛋糕咖啡廳", "北新路三段105巷11號", 24.9819398, 121.5407401, ["咖啡廳", "甜點"]),
    ]),
]
rows = []
logs = []
for query, entries in groups:
    source = "https://www.google.com/maps/search/" + query + "/"
    logs.append({"query": query, "source": source, "date": "2026-11-30", "strategy": "行政里" if "江陵里" in query else "商圈" if "夜市" in query else "主要道路", "ordering_keyword_required": False, "captured_restaurants": len(entries), "status": "部分結果，非完整區域普查；需縮小巷弄繼續", "next_step": "補足逐網格、逐類別搜尋；Google Maps只顯示部分內容，不能標為全數完成"})
    for key, name, address, lat, lon, categories in entries:
        rows.append({"id": "maps-" + key, "name": name, "categories": categories, "address": ("臺北市文山區" if query == "景美夜市餐飲" else "新北市新店區") + address, "coordinates": [lat, lon], "sources": [source], "google_maps_url": source, "status": "未確認", "evidence": "已讀取Google Maps搜尋結果的店名、地址及商家位置；尚未逐店完成點餐能力查核。分類以搜尋結果為線索，非完整菜單分類。", "checked_at": "2026-11-30", "current_review": False, "pickup": "未確認", "store_delivery": "未確認", "website_listed": False, "next_step": "已發現；待逐店開啟官方與各點餐平台驗證"})

by_id = {r["id"]: r for r in rows}
for key, osm_id in {"komeda": "2563901888", "blablabla": "2962648504", "drinkeat": "2667124118"}.items():
    by_id["maps-" + key]["match_id"] = "osm-node-" + osm_id
w = by_id["maps-wagyushabu"]
order = "https://inline.app/order/-MM-iYDHB1_BTKd0cy5Q:inline-live-2/-OfP015AM8pv-QvvN5TG"
w.update(status="暫停接單", current_review=True, ordering_urls=[order], platform_clues={"other": [order]}, evidence="Google Maps點餐供應商列inline取貨；實際商家頁地址為民權路100號2樓，顯示『目前暫不開放線上訂餐』『當日無可選餐點』，說明營業時間開始後才接單。未確認目前可完成訂購。", next_step="營業時段再查可選日期及餐點；確認可用前不加入網站")
w["sources"].append(order)
c = by_id["maps-chickenboss"]
ue = "https://www.ubereats.com/tw/store/雞老闆桶仔雞-景美店/GUQgJP_GUMuIuAbc0bwEJg?diningMode=PICKUP"
fp = "https://www.foodpanda.com.tw/restaurant/pnx6/ji-lao-ban-tong-zi-ji-tai-bei-jing-mei-dian"
c.update(current_review=True, platform_clues={"ubereats": [ue], "foodpanda": [fp]}, evidence="已開啟Google Maps點餐供應商選擇頁；取貨欄僅列Uber Eats與foodpanda。尚未開啟兩平台實際菜單或找到店家自營點餐，不能判定官方服務不存在。", next_step="繼續查找官方網站及LINE；兩個第三方平台目前只確認有入口")
l = by_id["maps-locallocal"]
order = "https://shop.ichefpos.com/store/1fMl8tFa/ordering"
l.update(current_review=True, ordering_urls=[order], platform_clues={"ichef": [order]}, evidence="Google Maps商家網站直接連至iCHEF；實際頁列早餐套餐、輕食餐盒與咖啡菜單；餐廳資訊頁核對民權路42巷18號及02-8914-7550。當下顯示『打烊中，07:30開始營業，不接受訂餐』；未顯示可選自取/外送流程，因此兩種服務仍未確認。", next_step="營業時段重查自取/外送選項及可用結帳流程")
l["sources"] += [order, order.replace("ordering", "information")]
ROOT.joinpath("manual-audit.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
ROOT.joinpath("search-log.json").write_text(json.dumps(logs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Recorded {len(rows)} Maps discoveries, 3 ordering-entry reviews; coverage remains partial.")
