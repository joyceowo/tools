"""Main-agent browser evidence for Huazhong/Zhonghua small shops, 2026-11-30."""
import json
from pathlib import Path
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[2]
DAY="2026-11-30"
QUERY="https://www.google.com/maps/search/新店+華中街+早餐+便當+麵/"


def row(key,name,category,address,coords,evidence,sources=None,**extra):
    maps="https://www.google.com/maps/search/"+quote(name+" "+address)+"/"
    return dict(id=key,match_id=key,name=name,category=category,address=address,address_verified=bool(address),
        coordinates=coords,coordinates_verified=bool(coords),google_maps_verified=True,google_maps_url=maps,
        source_urls=[maps,*(sources or [])],ordering_urls=[],pickup="未確認",delivery="未確認",system="未確認",
        service_fee="未確認",delivery_fee="未確認",min_order="未確認",qualification="pending",checked_at=DAY,
        status="待確認：尚未確認本店可用的自主點餐",evidence=evidence)|extra


url="https://order.nidin.shop/menu/4015"
minimum="外送最低消費：0–1.5公里250元；1.6–2公里300元；2.1–3.5公里600元；3.6–5公里800元；5.1–10公里1000元。自取最低消費未確認。"
records=[
    row("osm-node-3590018294","二空新村","麵食","231新北市新店區華中街66號",[24.9712892,121.5412902],
        "主Agent以二空新村新店華中街查Maps，回應自由街62號台南二空涼麵。店名及地址不同，沒有證據證明搬遷或同店，不合併也不刪除華中街原OSM，身份與點餐保留待查。",["https://www.google.com/maps/search/二空新村+新店+華中街/"],google_maps_verified=False,address_verified=False,coordinates_verified=False),
    row("maps-erkong-freedom","新店自由街台南二空涼麵","麵食","新北市新店區自由街62號1樓",[24.9734552,121.5341407],
        "主Agent實際開Maps商家，核對自由街62號1樓與02-8665-6020；未列官網或可用自主訂餐入口，未從電話或外帶標籤推論可線上點餐。與CSV華中街二空新村同店身份未明，分開保留待核。",[QUERY]),
    row("maps-oops-zhonghua","歐浮找餐","早餐","新北市新店區中華路109號",[24.9692308,121.5387957],
        "主Agent由Maps讀地址與02-2918-8285，開新店中華店官方FB，核對同址；再由聚焦搜尋進品牌官網新店中華分店頁，地址電話相符。官網LINE @491rkjco實際公開頁是新竹品牌帳號，僅聊天、電話及社群，未能確認新店可選的商品與自取流程；不能用其他分店或食物外送平台替代。",[QUERY,"https://www.facebook.com/61568741210445/","https://www.oopsfoody.com/products/info.php?id=19603&title_id=","https://page.line.me/491rkjco"],branch="新店中華店",line_url="https://page.line.me/491rkjco"),
    row("maps-xiuying-noodles","秀英壹零麵食","麵食","新北市新店區中華路54巷10號",[24.9688658,121.5400657],
        "主Agent從一般道路餐飲Maps結果找到麵店，再由一次聚焦搜尋進官方FB in.noodles。公開頁列中華路54巷10號及營業資訊，未見線上訂購入口。2022年疫情暫休公告不能當2026年永久歇業，保留待查。未把搜尋中泛用點餐系統結果當本店網址。",[QUERY,"https://www.facebook.com/in.noodles/"]),
    row("sunfood-sanmin","三富便當","便當","新北市新店區三民路99號1樓",[24.9717699,121.535266],
        "主Agent讀Maps三富便當三民路99號、02-2910-0835，從搜尋的店家點餐連結進你訂4015，地址電話相同。訂購資訊→怎取餐列自取、外送、七日內預訂及距離最低消費；自取週一至六14:00–16:30暫停，外送週一至五14:05–16:30暫停。開雞胸肉便當130元，可選套餐及數量，顯示登入後訂購。未登入、未送單或付款。另讀官方FB同址，FB舊官網webnode實際404，不當訂餐入口。原已上架，僅補外送與最新證據。",[QUERY,url,"https://www.facebook.com/sunfoodbendon/","https://sanfubiandang.webnode.tw/"],
        branch="新店三民店",ordering_urls=[url],system="你訂",qualification="confirmed",status="已確認：線上自取與店家外送；網站原已收錄，本輪補外送",
        pickup="已確認：分店自取與七日內預訂設定；下單需登入",delivery="已確認：分店外送設定與距離門檻；地址適用待試算",min_order=minimum,website_action="updated-delivery"),
    row("osm-node-4524343995","姑媽早餐","早餐","新北市新店區中華路1號",[24.9671761,121.541004],
        "主Agent由一般Maps道路搜尋找到新店中華店，再用店名開商家詳情確認中華路1號，未找到網站、電話或自主點餐入口。原OSM同名定位相近，本輪補分店地址與Maps定位，點餐仍待查。",[QUERY],branch="新店中華店"),
    row("osm-node-9776303089","風和家 Say Cheese Cake","甜點","新北市新店區中正路223號",[24.9729345,121.5395528],
        "主Agent依CSV風和家查Maps，商家名為風和家Say Cheese Cake，地址中正路223號、02-2914-0374，所列網站m.facebook.com/saycheese374/。本輪只核對商家身份與甜點類型，尚未開社群或確認自主訂購，保留待查，不當早餐已驗證店。",["https://m.facebook.com/saycheese374/"]),
    row("maps-meiermei-huazhong","美而美","早餐","新北市新店區中正路145號後棟",[24.9714394,121.5413427],
        "主Agent在不含訂餐關鍵字的Maps道路餐飲結果實際讀到華中店、地址與商家定位。本輪補母清單，尚未開詳情或查官方點餐；不能套用其他美而美分店的服務。",[QUERY],branch="華中店",status="待確認：Maps搜尋補漏，尚未逐店查點餐"),
    row("maps-yilite-breakfast","一立特","早餐","新北市新店區北新路一段297巷29號",[24.9682115,121.5404726],
        "主Agent在不含訂餐關鍵字的Maps道路餐飲結果實際讀到店名、地址與商家連結定位。本輪補母清單，尚未逐店開官方點餐。原附近真味食堂名稱不同，未推論同店或改名。",[QUERY],status="待確認：Maps搜尋補漏，尚未逐店查點餐"),
]

for path in [ROOT/"audit/census/api-browser-findings.json",ROOT/"audit/pipeline-browser-reviews.json"]:
    merged={r["id"]:r for r in json.loads(path.read_text(encoding="utf-8"))}
    merged.update({r["id"]:r for r in records})
    path.write_text(json.dumps(list(merged.values()),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

path=ROOT/"stores.json"
data=json.loads(path.read_text(encoding="utf-8"))
s=next(s for s in data["stores"] if s["id"]=="sunfood-sanmin")
f=next(r for r in records if r["id"]==s["id"])
s.update(services=["pickup","store-delivery"],verifiedAt=DAY,
    notes="已核對分店線上自取與店家外送；可預訂七日內訂單，下單需登入你訂。自取週一至六14:00–16:30暫停。",
    deliveryNotes=minimum+" 外送週一至五14:05–16:30暫停；運費、額外服務費及地址適用依分店系統確認。")
s["sources"]=list(dict.fromkeys([*s.get("sources",[]),*f["source_urls"]]))
for m in s["ordering"]:
    if m.get("url")==url:
        m.update(services=["pickup","store-delivery"],serviceScope="store",verifiedAt=DAY,source=url,
                 verification=dict(method="browser",checkedAt=DAY,scope="store",pageExists=True,evidence=f["evidence"]))
path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
report=dict(checked_at=DAY,agent="root",queries=[QUERY],review_ids=[r["id"] for r in records],new_website_stores=0,
    updated_website_stores=["sunfood-sanmin"],grid_complete=False,category_complete=False,notes="道路搜尋當頁與分店查核；尚未完成網格，待查不刪除。")
(ROOT/"audit/census/huazhong-review-20261130.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(f"Saved {len(records)} reviews/discoveries; updated Sun Food delivery; website {len(data['stores'])}")
