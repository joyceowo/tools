"""Record main-agent browser evidence and Maps-only discoveries, 2026-11-30."""
import csv
import json
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
DAY = "2026-11-30"
BASE = list(csv.DictReader((ROOT/"audit/restaurant-audit.csv").open(encoding="utf-8-sig")))
BY_ID = {r["ID"]:r for r in BASE}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def row(key, name, category, address, coords, evidence, sources=None, **extra):
    maps = "https://www.google.com/maps/search/" + quote(name+" "+address) + "/"
    return dict(id=key,match_id=key,name=name,category=category,address=address,
        address_verified=bool(address),coordinates=coords,coordinates_verified=bool(coords),
        google_maps_verified=True,google_maps_url=maps,source_urls=[maps,*(sources or [])],
        ordering_urls=[],pickup="未確認",delivery="未確認",system="未確認",service_fee="未確認",delivery_fee="未確認",min_order="未確認",
        qualification="pending",status="待確認：本輪取得線索，尚未驗證可用的自主點餐",checked_at=DAY,evidence=evidence) | extra


def old(key, evidence, sources=None, **extra):
    r=BY_ID[key]
    return row(key,r["店家名稱"],r["餐飲類型"],r["地址"],[float(r["緯度"]),float(r["經度"])],evidence,sources,
               address_verified=False,coordinates_verified=False,google_maps_verified=False,**extra)


scan1="https://www.google.com/maps/search/新店區公所+大新街+早餐+便當+麵/"
scan2="https://www.google.com/maps/search/新店+大新街+餐廳/"
records=[
    row("maps-forward-kitchen", "前進餐館中", "便當", "新北市新店區中正路54巷15號", [24.9706305,121.5446749],
        "主Agent在不含點餐關鍵字的Maps道路餐廳搜尋找到小店，開商家詳情讀地址及預約入口idin.today/store/558。實際開啟及稍後重載均回503 Service Temporarily Unavailable；不能確認可下單。保留待查。", [scan2,"https://idin.today/store/558"],ordering_urls=["https://idin.today/store/558"],system="iDIN 候選",status="待確認：店家點餐入口兩次回503，未上架"),
    row("maps-weiyi-jpfood", "威益食堂", "便當", "新北市新店區檳榔路9之1號", [24.9648318,121.5412139],
        "主Agent從Maps日式餐廳搜尋結果開商家，讀檳榔路9之1號與官方FB。FB公開頁核對地址、02-2918-6136，連向lin.ee/vXgi3e2；實際開啟只是LINE @496dhlys加好友QR，未登入、未聊天，尚未取得可用訂購介面，不把好友頁當點餐。", ["https://www.facebook.com/weiyi.jpfood/","https://lin.ee/vXgi3e2"],line_url="https://lin.ee/vXgi3e2"),
    old("osm-node-6969436650", "主Agent以原名毛毛咖啡早餐搜尋Maps，回應毛毛美食屋、北新路一段297巷35號、永久歇業及FB連結。原母清單缺地址，尚未證明兩店為同一主體，保留原OSM名稱座標；不據相似名稱直接排除原紀錄。", ["https://www.google.com/maps/search/毛毛咖啡早餐+新店/"],status="待確認：原店與Maps永久歇業的毛毛美食屋是否同一店"),
    old("osm-node-6969436651", "主Agent在Maps以榮幸日式食堂新店搜尋，結果為榮一EICHI、威益等其他品牌，未取得原店同名商家詳情。未把相似名稱當原店或推定歇業，原資料保留待查。",["https://www.google.com/maps/search/榮幸日式食堂+新店/"]),
    old("osm-node-6969436645", "主Agent在Maps以食餛飩新店北新路搜尋，未辨識到可核對的原店詳情及官方點餐入口，僅為搜尋階段查核，保留待查。",["https://www.google.com/maps/search/食餛飩+新店+北新路/"]),
    old("osm-node-6969436643", "主Agent實際搜尋Maps原名及一般Google搜尋。結果指向花草慢食光（名稱不同）及其他餐盒店，尚未核對原店身份；不採AI摘要的店名更正或歇業推論，保留原OSM紀錄。",["https://www.google.com/maps/search/花草糧食光+新店/","https://www.google.com/search?q=花草糧食光+新店+點餐"]),
    row("maps-satisfied-food-xinhe", "膳糧食光Satisfied Food", "便當", "新北市新店區新和街116巷4號", None,
        "主Agent從搜尋進官方iCHEF資訊頁，核對地址、02-29488728及營業時間。返回ordering頁看到舊提醒寫外帶自取95折，但現行頁明確標示僅供瀏覽菜單，無取餐時間或下單操作。以現行限制為準，未上架；尚未查地圖定位與三公里範圍。",["https://shop.ichefpos.com/store/BgEqg7ca/information","https://shop.ichefpos.com/store/BgEqg7ca/ordering"],google_maps_verified=False,ordering_urls=["https://shop.ichefpos.com/store/BgEqg7ca/ordering"],system="iCHEF",status="待確認：現行iCHEF僅供瀏覽菜單；定位與可接單狀態待查"),
    row("dafeng-breakfast", "新店大豐早餐", "早餐", "新北市新店區民族路161號", [24.9766437,121.5376656],
        "主Agent實際進微碧3a4fed38，看到自取已選2026/12/01週二05:30；開豬肉漢堡商品，可加起司、調整數量並有加入購物車50元。店家詳情地址與電話02-8911-9875；再開Maps核對民族路161號。網站原已收錄，不新增重複紀錄。未送單或付款。",["https://iding.tw/store/3a4fed38"],ordering_urls=["https://iding.tw/store/3a4fed38"],qualification="confirmed",pickup="已確認：微碧明日自取05:30及可操作商品",system="微碧",status="已確認：本輪重核線上自取；網站已收錄",website_action="already-listed"),
    row("maps-pinpin-breakfast", "品品早餐店", "早餐", "新北市新店區中正路692號", [24.9903386,121.5341545],
        "主Agent在iCHEF開始預訂→外帶取餐時間→選2026/12/01週二→確認05:30；返回菜單明確顯示外帶12月1日週二05:30。開招牌肉蛋吐司60元，可選加料、備註及新增1份至購物車。資訊頁地址692號與02-8219-1121；Maps同址同電話且預約連結直接指向相同iCHEF商家7Nl2D5_J。未送單、未登入、未付款。",["https://shop.ichefpos.com/store/7Nl2D5_J/ordering","https://shop.ichefpos.com/store/7Nl2D5_J/information"],ordering_urls=["https://shop.ichefpos.com/store/7Nl2D5_J/ordering"],qualification="confirmed",pickup="已確認：可預訂外帶，已選2026/12/01 05:30及商品規格",system="iCHEF",status="已確認：官方iCHEF預訂自取；新增網站",website_action="added"),
    old("osm-node-4834782526", "主Agent針對新店中興店反查，訂便當管理系統只當公用菜單線索。另實際開搜尋中的LINE訂餐結果，落到erguoto-pos王功店，地址在彰化縣芳苑鄉，不屬本店，排除該網址。木新店的電話外送貼文也不能套用中興店。原店仍待查。",["https://www.google.com/search?q=東發排骨飯+新店+線上點餐"],status="待確認：未找到本分店自主點餐，已排除其他縣市及不同分店連結"),
]

# Preserve every additional visible Maps discovery, including shops without online-order clues.
for key,name,category,address,coords,source in [
    ("maps-jia-you-xishi","家有璽事-排骨吐司","早餐","新北市新店區寶橋路218號",[24.978528,121.5512001],scan1),
    ("maps-youyou-breakfast","佑佑早點","早餐","新北市新店區中正路280巷3號",[24.9743395,121.5390472],scan1),
    ("maps-grandma-kitchen","阿嬤A灶腳","早餐","新北市新店區自立街80號",[24.97983,121.537323],scan1),
    ("maps-xinglou-porkrice","興樓古早排骨飯","便當","新北市新店區中正路421號",[24.9778648,121.5341111],scan1),
    ("osm-node-11937913645","Pizza Bear Cafe","義式料理","新北市新店區行政街19巷1號1樓",[24.9667598,121.542819],scan2),
    ("maps-charcoal-lab","Charcoal Lab 炭火實驗室","餐飲","新北市新店區永新街72號1樓",[24.9748231,121.5445378],scan2),
]:
    records.append(row(key,name,category,address,coords,"主Agent於不含訂餐關鍵字的道路餐飲Maps搜尋結果實際讀到名稱、地址及商家連結座標；本輪僅納入母清單，尚未逐店驗證官方點餐。不是完成網格或餐飲分類普查。",[source],status="待確認：新增／補齊Maps搜尋母清單；未驗證點餐"))

for path in [ROOT/"audit/census/api-browser-findings.json",ROOT/"audit/pipeline-browser-reviews.json"]:
    merged={r["id"]:r for r in read(path)}
    merged.update({r["id"]:r for r in records})
    save(path,list(merged.values()))

data=read(ROOT/"stores.json")
pin=next(r for r in records if r["id"]=="maps-pinpin-breakfast")
if not any(s["id"]==pin["id"] for s in data["stores"]):
    data["stores"].append(dict(id=pin["id"],name=pin["name"],branch="",category="早餐",categories=["早餐"],
        address=pin["address"],coordinates=pin["coordinates"],coordinateSource=pin["google_maps_url"],sources=pin["source_urls"],verifiedAt=DAY,services=["pickup"],
        notes="可線上預訂外帶自取；週一休息，可選其他營業日。未確認店家外送。",
        ordering=[dict(label="iCHEF 線上點餐",type="website",url=pin["ordering_urls"][0],services=["pickup"],serviceScope="store",verifiedAt=DAY,source=pin["ordering_urls"][0],verification=dict(method="browser",checkedAt=DAY,scope="store",pageExists=True,evidence=pin["evidence"]))]))
for s in data["stores"]:
    if s["id"]=="dafeng-breakfast":
        s["verifiedAt"]=DAY
        for method in s["ordering"]:
            if "3a4fed38" in method.get("url",""):
                method["verifiedAt"]=DAY
                method["verification"]=dict(method="browser",checkedAt=DAY,scope="store",pageExists=True,evidence=next(r["evidence"] for r in records if r["id"]==s["id"]))
save(ROOT/"stores.json",data)
save(ROOT/"audit/census/alley-scan-20261130.json",dict(checked_at=DAY,agent="root",queries=[scan1,scan2],
    result="partial",grid_complete=False,category_complete=False,notes="只讀兩次搜尋的當頁可見結果，未宣稱查完網格；未查清單及未定位店家保留待查。",review_ids=[r["id"] for r in records]))
print(f"Saved {len(records)} reviews/discoveries; website {len(data['stores'])}")
