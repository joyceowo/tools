"""Record only observations made in the root browser on 2026-11-30."""
import json
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
QUERY = "https://www.google.com/maps/search/捷運新店區公所站+餐廳/"
# name, address, observed coordinates, Maps place identifier, explicit existing ID.
facts = [
    ("意享美式廚房新店店", "北新路一段88巷1-1號", 24.9677435, 121.5422183, "0x3468018b55edde19:0xaad5884834a23423", "maps-eat-enjoy-xindian"),
    ("淞月湯包菜飯館", "北新路一段297巷10號", 24.9677396, 121.5411078, "0x3468018b31553b71:0x2ee14d5e3fda9273", "osm-node-6969436660"),
    ("七張米粉湯", "北新路一段239號", 24.965976, 121.540545, "0x3468018b08311243:0x2cfefdb21dee1f48", "osm-node-4033147890"),
    ("呼穀壽喜燒 新店北新店", "北新路一段231號2樓", 24.9655183, 121.5404682, "0x3468013d68410417:0x5d8780f7722d528d", "maps-hugu-beixin"),
    ("Pooz噗滋手工窯烤披薩", "大新街18號", 24.9683, 121.5433615, "0x346801f35089baf5:0x25af5f2be0242e15", "maps-pooz-xindian"),
    ("The Shack 野菇屋 Pizza 新店捷運站店", "北新路一段1號1樓", 24.9587471, 121.5373165, "0x34680189505d2f17:0x44858ee7bfc88656", "maps-shack-xindian"),
    ("開喜閣再來", "北新路一段88巷1號", 24.9677911, 121.542019, "0x3468018b527feb85:0x87bc25f781d4f858", "osm-node-3695581479"),
    ("Fun Food 豐舞", "新明街3號1樓", 24.9680267, 121.5410123, "0x3468018a9fda6ee3:0x375e060bf7a93533", "osm-node-9777682373"),
    ("儂好小館", "中華路66號", 24.9690571, 121.5392285, "0x346801f52fb1c689:0x72a63937fe62e58", "maps-nonghao-zhonghua"),
    ("PASTAIO 手工義大利麵 新店店", "北新路一段78號", 24.9672316, 121.5421665, "0x346801aaf09a9f3d:0x4a2c33c325e48f97", "maps-pastaio-xindian"),
    ("超人鱸魚", "北新路一段349號", 24.9691934, 121.5417635, "0x346801f6205f6f85:0x23b160dd8e2473a4", "osm-node-9773293007"),
    ("揚子江川味館", "中華路31號1樓", 24.967473, 121.540389, "0x3468018b24580b4b:0x60d87e907d380c41", "maps-yangzijian-xindian"),
    ("八方雲集 新店中華店", "北新路一段255號", 24.966319, 121.540745, "0x3468018b1032ae45:0x2cce074e72886ac6", "osm-node-2355618188"),
    ("八方雲集 新店中興店", "中正路7號", 24.9692996, 121.5455124, "0x346801f2fd943e61:0x7550ac3d1525694d", "osm-node-8385313702"),
    ("只是一隻熊 Just a Bear 新店熊", "中華路145號", 24.9701762, 121.5382209, "0x346801f56a7114a9:0x8362aaa528f46086", "maps-just-a-bear-xindian"),
    ("找餐吃什麼", "文化路21巷2號", 24.979623, 121.543243, "0x3468016f559c6e8d:0x9630aea518a5e54e", "osm-node-4143947791"),
    ("中興澤腿庫飯便當", "中興路一段285號", 24.9686199, 121.545324, "0x346801f31f9f362d:0x755278f03e6a211f", "maps-zhongxingze"),
    ("正宗木片便當北新店", "北新路一段65號", 24.9599684, 121.5381667, "0x3468018839090b31:0x7c1049fb4d59380", "maps-mupian-beixin"),
    ("關山便當新店總店", "北新路一段199號", 24.964974, 121.540174, "0x3468018bb224eb61:0x8e74eac1e2136327", "maps-guanshan-xindian"),
    ("萬世排骨便當", "新生街5巷1號", 24.9658603, 121.5402686, "0x3468014c00faab2f:0x6091d8457c1a1dec", "maps-wanshi-xindian"),
    ("池上木片便當 寶新店", "北新路二段82號", 24.9728144, 121.5430903, "0x346801f3fc2c08a5:0xf32e45ecab9cb3de", "maps-chishang-baoxin"),
]
rows = []
for name, street, lat, lon, place, key in facts:
    category = "便當" if any(w in name for w in ("便當", "腿庫")) else "早餐" if any(w in name for w in ("找餐", "一隻熊")) else "麵食" if any(w in name for w in ("湯包", "米粉湯", "八方", "PASTAIO")) else "其他餐飲類別"
    url = "https://www.google.com/maps/place/" + quote(name) + "/data=!4m7!3m6!1s" + place + f"!8m2!3d{lat}!4d{lon}"
    rows.append({"match_id": key, "id": key, "name": name, "category": category, "address": "新北市新店區" + street, "coordinates": [lat, lon], "coordinates_verified": True, "google_maps_verified": True, "google_maps_url": url, "source_urls": [QUERY, url], "ordering_urls": [], "pickup": "未確認", "delivery": "未確認", "service_fee": "未確認", "delivery_fee": "未確認", "min_order": "未確認", "status": "待確認：Maps店名地址定位已讀，未完成自主點餐查核", "qualification": "pending", "checked_at": "2026-11-30", "evidence": "主Agent實際讀取Maps一般餐飲／道路或分類搜尋結果。商家座標來自可見Maps連結。非完整網格或類別查核；不能只憑Maps有點餐入口認定符合資格。"})
by_id = {r["id"]: r for r in rows}
for row in rows:
    row["address_verified"] = True
r = by_id["maps-eat-enjoy-xindian"]
r.update(category="早午餐", ordering_urls=["https://eatingenjoy.oddle.me/zh_TW"], source_urls=r["source_urls"] + ["https://linkgoods.com/eatenjoy", "https://eatingenjoy.oddle.me/zh_TW", "https://eatingenjoy.oddle.me/zh_TW/stores"], system="Oddle", pickup="已確認：新店分店及2026/11/30自取11:45–12:15可選", delivery="已確認：官方新店門市列外送12:15–21:00；指定地址與費用未試算", qualification="confirmed", status="已確認官方線上自取與門市外送設定；個別配送地址及費用待確認", evidence="Maps商家官網→官方LINKGOODS→外帶外送Oddle。實際讀新店店地址電話，展開自取11:45–21:00與外送12:15–21:00。點粉紅醬雞蓉義大利麵220元→增加→自取→新店店，選中後顯示2026/11/30最早11:45–12:15。未送出訂單、未付款。附近OSM同址名為麥香早餐，未證實是否舊店，不合併或刪除該紀錄。")
for key, order in [("osm-node-2355618188", "0744"), ("osm-node-8385313702", "1144")]:
    r = by_id[key]
    r.update(ordering_urls=[f"https://ezorder.8way.com.tw/{order}"], system="八方雲集官方訂餐", status="暫不可訂：官方系統顯示今日沒有營業", evidence="Maps點餐提供者含8way.com.tw商家首選，實際開啟官方分店菜單、核對地址；新店中華店載入顯示今日沒有營業，中興店點招牌鍋貼明示『今日沒有營業，目前無法提供點餐服務』。不等同永久歇業，保留營業時段複查，不本次上架。")
r = by_id["maps-pooz-xindian"]
r.update(ordering_urls=["https://lin.ee/eANOg8x"], line_url="https://line.me/R/ti/p/@825cvgrn", system="LINE（流程待確認）", status="待確認：Maps列LINE，但只讀到加好友頁", evidence="實際讀Maps店家、點餐提供者Uber Eats／foodpanda／lin.ee。LINE短鏈成功轉到@825cvgrn加好友頁，未取得對話或點餐流程，不能認定已支援線上訂購。")
r = by_id["maps-nonghao-zhonghua"]
r.update(status="待確認：Maps點餐頁僅見Uber Eats", evidence="實讀Maps商家地址中華路66號、官網為FB儂好中華店；點餐提供者頁當下僅見Uber Eats。未證實另無店家自主訂餐，保留待查。")
r = by_id["maps-pastaio-xindian"]
r.update(ordering_urls=[], status="待確認：商家官網入口是訂位", evidence="Maps官網連到inline.app/booking/-MIO72OwII3MuR3lD6XC:inline-live-1?language=en，開啟分頁標題Book Now／online bookings。訂位非點餐，不以此認定自取。")
r = by_id["maps-just-a-bear-xindian"]
r.update(source_urls=r["source_urls"] + ["https://just-abear.com/"], status="待確認：官網及新店熊菜單未見線上訂購入口", evidence="實際由Maps官網進just-abear.com，讀新店熊菜單與導覽，目前找到菜單、分店及FB連結；不能用菜單當線上點餐，也不能據此斷言沒有其他自主入口。")
r = by_id["osm-node-4143947791"]
r.update(ordering_urls=["https://gbf.tw/df39k"], source_urls=r["source_urls"] + ["https://gbf.tw/df39k", "https://p4.groupbuyforms.tw/df39k"], status="待確認：Maps官網點餐表單導向404", evidence="Maps商家官網gbf.tw/df39k實際開啟後轉p4.groupbuyforms.tw/df39k，顯示404找不到頁面。該入口本次不能使用；保留尋找替代官方入口。")
r = by_id["maps-chishang-baoxin"]
r.update(status="待確認：Maps點餐提供者僅見foodpanda", evidence="實際點開Maps商家及點餐提供者頁，僅顯示foodpanda；未把第三方媒合平台納入官網訂餐，也不推定店家完全沒有自主服務。")
rows.append({"id":"osm-node-9821556417", "match_id":"osm-node-9821556417", "name":"羅丹薩咖啡", "source_urls":["https://www.rodanthe-cafe.com/"], "checked_at":"2026-11-30", "status":"待確認：官網瀏覽器憑證日期錯誤", "qualification":"pending", "evidence":"Maps商家確認中正路28號及官網rodanthe-cafe.com；實際開啟HTTPS得到ERR_CERT_DATE_INVALID，未繞過安全警告，無法確認訂餐入口。"})
(HERE / "district-office-findings.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")

# Add only verified merchant ordering, preserving all existing store data and logo-only UI.
path = HERE.parent.parent / "stores.json"
data = json.loads(path.read_text(encoding="utf-8-sig"))
confirmed = [by_id["maps-eat-enjoy-xindian"], json.loads((HERE / "root-findings.json").read_text(encoding="utf-8"))[0]]
for r in confirmed:
    key = r.get("id", r.get("match_id"))
    if any(s["id"] == key for s in data["stores"]):
        continue
    eat = key == "maps-eat-enjoy-xindian"
    services = ["pickup", "store-delivery"]
    data["stores"].append({"id":key,"name":"意享美式廚房" if eat else "蘇杭餐廳", "branch":"新店店" if eat else "大坪林店", "category":"早餐" if eat else "麵食", "categories":["早餐", "麵食", "漢堡"] if eat else ["麵食"], "address":r["address"], "coordinates":r["coordinates"], "coordinateSource":r["google_maps_url"], "sources":r["source_urls"], "verifiedAt":"2026-11-30", "services":services, "notes":"已核對官方分店與線上自取；外送地址、運費、最低消費及額外服務費以店家系統為準。" + ("早午餐供應至17:00，自取11:45–21:00。" if eat else "已選到大坪林店當日自取時段。"), "deliveryNotes":"官方分店列有外送服務；未輸入個人配送地址或試算費用，請於官方點餐系統確認可配送範圍。", "ordering":[{"label":"官方線上點餐", "type":"website", "url":r["ordering_urls"][0], "services":services, "serviceScope":"store", "verifiedAt":"2026-11-30", "source":r["source_urls"][-1], "verification":{"method":"browser", "checkedAt":"2026-11-30", "scope":"store", "pageExists":True, "evidence":r["evidence"]}}]})
path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"findings":len(rows),"website_stores":len(data["stores"])}, ensure_ascii=False))
