"""Apply the 2026-11-30 merchant-page review without rewriting prior evidence."""
import copy
import hashlib
import json
from pathlib import Path
import build_audit as audit

ROOT = Path(__file__).resolve().parent.parent
DATE = "2026-11-30"
OFFICIAL = "https://www.mkkramen.com/"
PORTAL = "https://order-rc.quickclick.cc/tw/portals/mkk"
data = json.loads((ROOT / "stores.json").read_text(encoding="utf-8"))
manual = json.loads((ROOT / "audit/manual-audit.json").read_text(encoding="utf-8"))
entries = [
    ("mkk-jingmei", "捷運景美店", "臺北市文山區景文街21號", [24.9926961, 121.5413547], "P_Yr8BzZYRW", "osm-node-2790771505", False),
    ("mkk-wanlong", "台北萬隆店", "臺北市文山區羅斯福路五段218巷17號", [25.002001, 121.5378605], "P_L7AbDwYW7", None, False),
    ("mkk-baoyi", "木柵保儀店", "臺北市文山區保儀路73號", [24.9869994, 121.5685427], "P_yyENZ7rzM", "osm-node-13141006311", True),
]
for id, branch, address, coords, token, osm_id, delivery in entries:
    assert audit.distance(audit.CENTER, coords) <= 3000
    url = f"https://order-rc.quickclick.cc/tw/food/{token}/?p=mkk"
    services = ["pickup"] + (["store-delivery"] if delivery else [])
    evidence = "由品牌官網『線上訂餐』進入快一點總頁，再開啟該分店實際訂餐頁；確認分店地址、餐點與價格、取餐方式自取及2026/11/30的11:00起可選時段。"
    evidence += "另實際切換外送，顯示完整地址輸入與滿302元且10項商品以上免運、最遠5公里條件；特定地址是否可送仍由系統判定。" if delivery else "分店實際取餐設定只有內用與自取；總頁的外送標籤不作為此分店外送證據。"
    evidence += "未送出訂單或付款。"
    coordinate_source = f"https://www.openstreetmap.org/node/{osm_id.split('-')[-1]}" if osm_id else "https://www.google.com/maps/place/麵匡匡拉麵食堂+台北萬隆店/data=!4m6!3m5!1s0x3442abc76b23bc9b:0xd3cc46494ee678f0!8m2!3d25.002001!4d121.5378605!16s%2Fg%2F11y76r4h09"
    store = {"id": id, "name": "麵匡匡拉麵食堂", "branch": branch, "category": "麵食", "categories": ["麵食"], "address": address, "coordinates": coords, "services": services, "verifiedAt": DATE, "coordinateSource": coordinate_source, "sources": [OFFICIAL, PORTAL, url, coordinate_source], "notes": "可線上預約自取；可選日期、時段與供應依分店訂餐頁為準。", "ordering": [{"label": "快一點訂餐", "type": "website", "url": url, "services": services, "verifiedAt": DATE, "verification": {"method": "browser", "checkedAt": DATE, "pageExists": True, "pickupConfirmed": True, "deliveryConfirmed": delivery, "evidence": evidence}}]}
    if delivery:
        store["deliveryNotes"] = "官方訂餐頁提供外送：滿302元且10項商品以上免運，最遠5公里；實際可送地址及條件依訂餐頁判定。"
    data["stores"] = [s for s in data["stores"] if s["id"] != id] + [store]
    row = {"id": id, "match_id": id, "name": store["name"], "branch": branch, "categories": ["麵店", "日式料理"], "address": address, "coordinates": coords, "sources": store["sources"], "official_website": OFFICIAL, "ordering_urls": [url], "platform_clues": {"quickclick": [url]}, "pickup": "已確認", "store_delivery": "已確認" if delivery else "未確認", "status": "已確認", "evidence": evidence, "checked_at": DATE, "current_review": True, "website_listed": True, "next_step": "已收錄網站；定期複查網址、時段與服務條件"}
    manual = [r for r in manual if r["id"] != id] + [row]

logo = {"url": "assets/logos/mkk.png", "source": OFFICIAL, "originalUrl": "https://www.mkkramen.com/images/common/logo.png", "verifiedAt": DATE}
for s in data["stores"]:
    if s["name"] in ("麵匡匡", "麵匡匡拉麵食堂"):
        s["logo"] = copy.deepcopy(logo)
manual = [r for r in manual if r["id"] != "review-small-suhung"] + [{"id": "review-small-suhung", "match_id": "osm-node-2919811074", "name": "小蔬杭上海風蔬食飲茶", "status": "未確認", "pickup": "未確認", "store_delivery": "未確認", "current_review": True, "checked_at": DATE, "sources": ["https://greenlife.oddle.me/zh_TW", "https://greenlife.oddle.me/zh_TW/stores"], "platform_clues": {"oddle": ["https://greenlife.oddle.me/zh_TW"]}, "evidence": "開啟官網連出的Oddle頁，可見訂購與自取/外送說明，但商店頁僅列台大二活店（大安區羅斯福路四段85號2樓），不是CSV的新店北新路三段105巷2號。不能把品牌可點餐推定為此分店可點餐。", "next_step": "繼續核對新店分店是否仍營業及是否有自己的點餐入口；目前不收錄"}]
(ROOT / "stores.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(ROOT / "audit/manual-audit.json").write_text(json.dumps(manual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
p = ROOT / "assets/logos/sources.json"
sources = json.loads(p.read_text(encoding="utf-8"))
blob = (ROOT / "assets/logos/mkk.png").read_bytes()
sources = [s for s in sources if s["brand"] != "麵匡匡"] + [{"brand": "麵匡匡", "file": "mkk.png", "source": OFFICIAL, "originalUrl": logo["originalUrl"], "verifiedAt": DATE, "sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob)}]
p.write_text(json.dumps(sources, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Added/updated 3 verified pickup stores and 1 unresolved branch review.")
