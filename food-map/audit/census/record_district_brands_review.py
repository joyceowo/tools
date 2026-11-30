"""Main-agent visible browser review, 2026-11-30. No network or API calls."""
import json
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
DAY = "2026-11-30"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def entry(key, name, branch, address, coords, sources, evidence, **extra):
    maps = "https://www.google.com/maps/search/" + quote(name + " " + branch + " " + address) + "/"
    return dict(id=key, match_id=key, name=name, branch=branch, address=address,
                address_verified=True, coordinates=coords, coordinates_verified=True,
                google_maps_verified=True, google_maps_url=maps,
                source_urls=[maps, *sources], ordering_urls=[], pickup="未確認", delivery="未確認",
                system="未確認", service_fee="未確認", delivery_fee="未確認", min_order="未確認",
                checked_at=DAY, qualification="pending", status="待確認：本輪瀏覽器查核未取得可用的自主點餐證據",
                evidence=evidence) | extra


records = [
    entry("osm-node-9773243939", "鬍鬚張", "新店中正店", "新北市新店區中正路141號", [24.9714737,121.5416186], [],
          "主Agent在Google Maps實際開啟鬍鬚張魯肉飯新店中正店，地址141號，明確顯示永久歇業；保留母清單紀錄但排除網站，沒有把其他門市的服務套用本店。座標保留原OSM。",
          qualification="excluded", status="排除：Google Maps標示永久歇業", category="便當"),
    entry("osm-node-9775314372", "星島海南雞飯", "新店中正店", "新北市新店區中正路139號1樓", [24.971436,121.541657],
          ["https://www.0227651805.com/", "https://page.line.me/605mrtxr"],
          "主Agent讀Maps分店地址及商家官網，官網立即預訂連向官方LINE @605mrtxr。LINE公開頁同址，標線上服務外帶，但只有聊天及好友QR，未能在未登入狀態確認實際訂購流程；保留待查，不將好友頁直接當訂餐介面。",
          line_url="https://page.line.me/605mrtxr", category="便當"),
    entry("osm-node-2621123969", "吉野家", "新店店", "新北市新店區中正路126號", [24.9713483,121.5422341],
          ["https://yoshinoya.nidin.shop/menu/2057", "https://yoshinoya.com.tw/order/"],
          "主Agent由Maps分店預約連結開啟你訂2057，頁面顯示門市已下架（已看截圖），不是可用菜單。再由品牌官網開線上點餐頁，只列Uber Eats與foodpanda；兩者均不納入。門市仍營業，僅舊訂餐入口下架，不誤記實體店永久歇業。",
          ordering_urls=["https://yoshinoya.nidin.shop/menu/2057"], category="便當", status="待確認：Maps舊你訂入口已下架，官網點餐目前僅見外送媒合平台"),
    entry("osm-node-4018219667", "三商巧福", "新店門市", "新北市新店區中正路121號", [24.9711355,121.5420388],
          ["https://www.3375.com.tw/", "https://www.3375.com.tw/Stores/StoresInfo"],
          "主Agent實際讀Maps分店、品牌官網及門市查詢頁。Maps點餐供應商頁只列foodpanda；官網此次未找到可用分店自主點餐入口，會員APP公告不能代替本店點餐證據。保留待查，不推論沒有自主服務。", category="麵食"),
    entry("osm-node-9775314399", "功夫茶", "新店中正店", "新北市新店區中正路116號1樓", [24.971226,121.5424107],
          ["https://order.nidin.shop/menu/23734"],
          "主Agent讀Maps分店，再由搜尋結果實際進你訂23734。店名、地址、電話02-2918-1020相符；訂購資訊→怎取餐列自取、外送及從今日開放預訂7日內訂單。外送門檻按距離分級。點功夫茶王可開規格、甜度、溫度與數量，並有登入後訂購入口。未登入、未送單、未付款。Maps所列kung-futea.com實際轉至無關的境外博弈頁，未互動並關閉，不作官方點餐來源。",
          ordering_urls=["https://order.nidin.shop/menu/23734"], category="飲料", system="你訂", qualification="confirmed",
          status="已確認：分店自取、店家外送及商品訂購介面；下單需登入你訂", pickup="已確認：自取及七日內預訂設定，商品可選規格；下單需登入",
          delivery="已確認：本分店你訂外送與距離門檻設定；配送地址適用待試算",
          min_order="外送最低消費：0–1公里350元；1.1–2公里450元；2.1–2.5公里500元；2.6–3公里600元；3.1–3.5公里700元；3.6–4公里850元；4.1–4.5公里1000元；4.6–5公里1200元。自取最低消費未確認。", website_action="added"),
    entry("osm-node-9775314397", "孫東寶台式牛排", "新店中正店", "新北市新店區中正路129號", [24.9712579,121.541885],
          ["https://xn--98som070a.tw/menu.html"],
          "主Agent實際開啟Maps商家，地址129號；Maps所列官網孫東寶.tw/menu.html在瀏覽器回報ERR_NAME_NOT_RESOLVED。未繞過任何安全警告；本輪無法驗證官方訂餐，保留待查。", category="牛排"),
    entry("osm-node-8113776260", "張家小館", "", "新北市新店區中興路一段265號", [24.9676201,121.5447004],
          ["https://www.google.com/search?q=張家小館+新店+線上點餐"],
          "主Agent實際讀Maps地址及電話，商家無官網。一次聚焦搜尋中，AI摘要稱可LINE點餐，但其相關Facebook來源是虎尾張家麵食館，不是新店店；未採信跨店摘要。訂便當公用菜單也未視為向店家成立的線上訂單，保留待查。", category="麵食"),
    entry("maps-pastaio-xindian", "PASTAIO 手工義大利麵 新店店", "", "新北市新店區北新路一段78號", [24.9672316,121.5421665],
          ["https://inline.app/order/-MIO72OwII3MuR3lD6XC:inline-live-1?language=zh-tw"],
          "本輪由聚焦搜尋的Pastaio立即點餐結果進入inline /order（不是/booking），實際回應Access to this page has been denied，要求按壓確認人類。未解驗證或繞過限制，無法確認新店分店可選自取與時段，維持待查。地址座標沿用前輪已讀Maps，並非本輪重新查Maps。",
          google_maps_verified=False, ordering_urls=["https://inline.app/order/-MIO72OwII3MuR3lD6XC:inline-live-1?language=zh-tw"], category="麵食", status="待確認：已找到inline外帶入口，但被人機驗證阻擋，分店流程未驗證"),
    entry("maps-nonghao-zhonghua", "儂好小館", "", "新北市新店區中華路66號", [24.9690571,121.5392285],
          ["https://www.facebook.com/nonghao66", "https://nonghao.com.tw/"],
          "主Agent從聚焦搜尋進入店家官方FB，未登入，關閉登入提示後讀到中華路66號、02-2918-9858及店家官網nonghao.com.tw。實際開官網為ERR_NAME_NOT_RESOLVED。FB的到店取貨通用標籤及年菜預購貼文無可用訂購介面，不視為線上訂餐；待查。座標保留前輪Maps。", google_maps_verified=False, category="便當"),
]

for path in [ROOT/"audit/census/api-browser-findings.json", ROOT/"audit/pipeline-browser-reviews.json"]:
    merged = {r["id"]:r for r in read(path)}
    merged.update({r["id"]:r for r in records})
    save(path,list(merged.values()))

data = read(ROOT/"stores.json")
f = next(r for r in records if r["qualification"] == "confirmed")
if not any(s["id"] == f["id"] for s in data["stores"]):
    data["stores"].append(dict(id=f["id"], name=f["name"], branch=f["branch"], category="飲料", categories=["飲料"],
        address=f["address"], coordinates=f["coordinates"], coordinateSource="https://www.openstreetmap.org/node/9775314399",
        sources=f["source_urls"], verifiedAt=DAY, services=["pickup","store-delivery"],
        notes="可自取或店家外送；下單需登入你訂。取餐時段與接單以分店系統為準。",
        deliveryNotes=f["min_order"]+" 運費、額外服務費及地址適用依官方系統確認。",
        logo=dict(url="assets/logos/kungfu-tea.jpg", source=f["ordering_urls"][0], originalUrl="https://ap-south-1.linodeobjects.com/nidin-production-v3/store/icons/b_2391_icon_20260624_173928_1efeb.jpg", verifiedAt=DAY),
        ordering=[dict(label="你訂線上點餐", type="website", url=f["ordering_urls"][0], services=["pickup","store-delivery"], serviceScope="store", verifiedAt=DAY,
                       source=f["ordering_urls"][0], verification=dict(method="browser",checkedAt=DAY,scope="store",pageExists=True,evidence=f["evidence"]))]))
    # The published point uses the independently retained OSM location.
    data["stores"][-1]["coordinates"] = [24.9711388,121.5424166]
save(ROOT/"stores.json",data)
print(f"Reviewed {len(records)} brands; added 1; website {len(data['stores'])}")
