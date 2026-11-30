"""Record the main agent's 2026-11-30 visible-browser observations. No API calls."""
import json
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DAY = "2026-11-30"


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def finding(pid, key, name, address, coords, sources, evidence, **extra):
    maps = "https://www.google.com/maps/search/?" + urlencode({"api":"1", "query":"place", "query_place_id":pid})
    return dict(id=key, match_id=key, place_id=pid, name=name, address=address,
                coordinates=coords, address_verified=True, coordinates_verified=True,
                google_maps_verified=True, google_maps_url=maps,
                source_urls=[maps, *sources], ordering_urls=[], pickup="未確認", delivery="未確認",
                system="未確認", service_fee="未確認", delivery_fee="未確認", min_order="未確認",
                qualification="pending", status="待確認：已讀分店與相關官方頁面，尚缺可用的分店自主點餐證據",
                checked_at=DAY, evidence=evidence) | extra


records = [
    finding("ChIJEeYoW_MBaDQRmaGTAV9Ci9Q", "maps-daxin-breakfast", "大新早餐",
            "新北市新店區五峯里大新街7巷1號", [24.9684878,121.5433869], [],
            "主Agent實際讀取Maps商家地址、電話與座標，並開啟線上點餐的供應商頁；只列foodpanda。Maps未列官網。未查得自主線上點餐入口，保留待查，不能由此判定沒有服務。", category="早餐"),
    finding("ChIJrT7iqIsBaDQRQCK2r9VtxlE", "osm-node-9773292986", "路易莎 北新門市",
            "新北市新店區北新路一段321號", [24.9683236,121.541535],
            ["https://www.louisacoffee.co/", "https://page.line.me/kih1077v", "https://www.facebook.com/people/Louisa-Coffee-路易莎咖啡-新店北新店光泉鮮奶使用店/100064193250698/"],
            "主Agent實際讀Maps、點餐供應商、品牌官網、北新店官方LINE公開頁與該頁連出的FB。Maps點餐僅列foodpanda；LINE是聊天/電話/社群資料，未見點餐流程。FB一般到店取貨標籤不等於可線上自取。依同品牌及相距約7公尺的原OSM定位對應既有紀錄，保留原始OSM來源。", category="咖啡廳", line_url="https://page.line.me/kih1077v"),
    finding("ChIJ3ZWpBqQBaDQRXWDALJzAMd4", "maps-subway-district-office", "SUBWAY新店區公所店",
            "新北市新店區北新路一段337號1樓", [24.9688369,121.5416062],
            ["https://www.subway.com.tw/how-to-order"],
            "主Agent讀Maps分店、線上點餐供應商及官方如何點餐頁。Maps供應商只列foodpanda；官方how-to-order為店內點餐步驟，不能當成線上點餐。未證實LINE集點入口可以下單，保留待查。", category="輕食"),
    finding("ChIJGd7tVYsBaDQRIzSiNEiI1ao", "maps-eat-enjoy-xindian", "意享美式廚房新店店",
            "新北市新店區北新路一段88巷1-1號", [24.9677435,121.5422183],
            ["https://linkgoods.com/eatenjoy", "https://eatingenjoy.oddle.me/zh_TW", "https://eatingenjoy.oddle.me/zh_TW/stores"],
            "本輪重新讀Maps分店及官方Oddle新店店門市設定，自取11:45–21:00、外送12:15–21:00。之前同日已進入新店店自取日期時段選擇。網站原本已有此店，不重複新增。未送出訂單或試算配送費用。",
            category="早午餐", qualification="confirmed", status="已確認；網站已收錄，合併API候選避免重複",
            ordering_urls=["https://eatingenjoy.oddle.me/zh_TW"], system="Oddle",
            pickup="已確認：新店店自取設定及可選時段", delivery="已確認：新店店官方外送設定；個別地址適用待確認", website_action="already-listed"),
    finding("ChIJc6ERq_ABaDQRW9o-BIXsEKQ", "osm-node-2209949976", "摩斯漢堡 新店公所店",
            "新北市新店區北新路一段311、311-1號1樓", [24.9680886,121.5414252],
            ["https://www.mos.com.tw/shop/search_detail.aspx?id=B154", "https://www.mos.com.tw/shop/mosapp.html", "https://www.mos.com.tw/shop/moscall.html"],
            "主Agent實際讀Maps與供應商頁、MOS官方APP介紹、電話訂餐及B154分店頁。Maps點餐只列foodpanda；官方分店地址電話已確認，但品牌APP下載連結不能證明本分店目前可線上下單，電話訂餐不符合。依同品牌及相距約11公尺的原OSM定位對應既有紀錄，保留來源。未安裝APP或登入帳號。", category="漢堡"),
]

tea_url = "https://store.dudooeat.com/order/store/65fdf815de1845478b4b08c0a6469960"
tea = dict(id="osm-node-2839793704", match_id="osm-node-2839793704", name="拾汣茶屋", branch="新店大坪林店",
           category="飲料", address="新北市新店區北新路三段152號1樓", address_verified=True,
           coordinates=[24.9825896,121.5415637], coordinates_verified=True,
           source_urls=["https://www.openstreetmap.org/node/2839793704", "https://www.19teahouse.com/", "https://store.dudooeat.com/order/branding/1513", tea_url],
           ordering_urls=[tea_url], system="DUDOO", qualification="confirmed",
           pickup="已確認：大坪林店可選預訂自取日期及時段、商品與規格",
           delivery="已確認：分店線上外送設定與距離門檻；地址適用及運費待確認",
           service_fee="未確認", delivery_fee="未確認",
           min_order="外送最低消費：0–0.9公里400元；1–1.9公里600元；2–2.9公里800元；3–3.9公里1000元；4–4.9公里1200元；5公里以上1500元；6公里以上1800元；7公里以上2100元；8公里以上3000元。自取最低消費未確認。",
           checked_at=DAY, status="已確認官方線上自取與分店外送設定；新增網站",
           website_action="added",
           evidence="主Agent實際讀官方首頁線上點餐連到DUDOO品牌1513，從自取門市清單選新店大坪林店，核對地址與02-29116310。實際選預訂自取2026/11/30中午12:00；開啟拾汣紅茶商品規格視窗，顯示尺寸、甜度、冰塊、配料及加入購物車按鈕。分店有外送選項及配送門檻。座標沿用該店既有獨立OSM定位，未把平台未授權GPS顯示的0公尺當距離。未送出訂單、未登入、未付款。")
records.append(tea)
save(HERE / "api-browser-findings.json", records)

# Separate human evidence from automatic outcomes so a rerun cannot erase it.
save(ROOT / "audit/pipeline-browser-reviews.json", records)
data = json.loads((ROOT / "stores.json").read_text(encoding="utf-8"))
if not any(s["id"] == tea["id"] for s in data["stores"]):
    data["stores"].append(dict(id=tea["id"], name=tea["name"], branch=tea["branch"], category="飲料", categories=["飲料"],
        address=tea["address"], coordinates=tea["coordinates"], coordinateSource=tea["source_urls"][0], sources=tea["source_urls"], verifiedAt=DAY,
        services=["pickup","store-delivery"], notes="可線上預訂自取；接單與營業時段依分店系統。",
        deliveryNotes=tea["min_order"] + "運費、額外服務費及實際配送地址適用依官方系統確認。",
        logo=dict(url="assets/logos/19teahouse.png", source="https://www.19teahouse.com/", originalUrl="https://www.19teahouse.com/files/large/776c390a2caa0ad80078d13448062e43.png", verifiedAt=DAY),
        ordering=[dict(label="官方線上點餐", type="website", url=tea_url, services=["pickup","store-delivery"], serviceScope="store", verifiedAt=DAY, source=tea_url,
                       verification=dict(method="browser", checkedAt=DAY, scope="store", pageExists=True, evidence=tea["evidence"]))]))
save(ROOT / "stores.json", data)
print(f"Recorded {len(records)} browser reviews; website stores: {len(data['stores'])}")
