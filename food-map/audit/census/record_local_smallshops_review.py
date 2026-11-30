"""Main-agent browser checks on Zhongxing Road and Beixin Road alleys."""
import json
from pathlib import Path
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[2]
DAY="2026-11-30"
Q1="https://www.google.com/maps/search/新店+中興路一段+早餐+便當/"
Q2="https://www.google.com/maps/search/新店+北新路一段297巷+麵食/"


def row(key,name,category,address,coords,evidence,sources=None,**extra):
    maps="https://www.google.com/maps/search/"+quote(name+" "+address)+"/"
    return dict(id=key,match_id=key,name=name,category=category,address=address,address_verified=True,
        coordinates=coords,coordinates_verified=bool(coords),google_maps_verified=True,google_maps_url=maps,
        source_urls=[maps,*(sources or [])],ordering_urls=[],pickup="未確認",delivery="未確認",system="未確認",
        service_fee="未確認",delivery_fee="未確認",min_order="未確認",qualification="pending",checked_at=DAY,
        status="待確認：尚未確認可用的店家自主點餐",evidence=evidence)|extra


records=[
    row("maps-mn-breakfast","MN 早安食光","早餐","新北市新店區中興路一段290號",[24.9689896,121.5460417],
        "主Agent由一般Maps道路餐飲搜尋開商家，核對中興路一段290號、02-2910-1755及官方FB分享連結。FB公開頁地址電話相符，展開貼文，找到日常營業資訊及IG，未見可用的自主點餐入口；通用外送外帶標籤不能當線上下單證據。",[Q1,"https://www.facebook.com/people/Mn早安食光/61580994111618/"]),
    row("maps-bloom-zhongxing","綻放手作早午餐","早餐","新北市新店區中興路一段189號",[24.9651508,121.5431275],
        "主Agent實際讀Maps分店，地址189號、02-8914-5063，官網連結lin.ee/1xtHhL1。實際開啟為LINE @649jpoxu加好友QR，無可讀取的商品、取餐設定或送單流程；未登入或傳訊，保留待查。",[Q1,"https://lin.ee/1xtHhL1"],branch="新店中興店",line_url="https://lin.ee/1xtHhL1"),
    row("maps-women-pasta-alley","我們這一家義大利麵","麵食","新北市新店區北新路一段297巷37號之1號",[24.9684409,121.5402936],
        "主Agent讀Maps商家及電話0917-284-968，未列官網；一次聚焦搜尋後開同名新北FB公開頁。此次只讀到營業貼文及節慶糕點預訂，未確認本店日常餐點的線上自取流程。搜尋中的Ocard為其他品牌與外縣市店家，未當成本店點餐入口。",[Q2,"https://www.facebook.com/p/我們這一家義大利麵-100063968403604/"]),
    row("osm-node-3590042797","老莊牛肉麵","麵食","新北市新店區中正路128巷4號",[24.9714246,121.5422469],
        "主Agent讀Maps地址與電話0983-803-320；Maps網站欄連到FB pages/老莊牛肉麵/206048416073521。實際進公開頁明確寫非官方粉絲專頁、不附屬亦未獲背書，故不當官方訂餐證據。未因Maps網站欄就認定官方。座標保留原OSM。",["https://www.facebook.com/pages/老莊牛肉麵/206048416073521"],coordinates_verified=False),
    row("maps-no18-noodles","18號麵館","麵食","新北市新店區北新路二段66巷12號",[24.9722952,121.5434859],
        "主Agent從一般巷弄麵食搜尋開Maps店家，核對地址及FB頁連結。尚未讀到可操作的官方線上點餐流程，本輪只確認商家位置與官網線索，保留待查。",[Q2,"https://www.facebook.com/pages/18號麵館/432513417115992"]),
    row("maps-weiyi-jpfood","威益食堂","便當","新北市新店區檳榔路9之1號",[24.9648318,121.5412139],
        "延續前輪官方FB與LINE加好友線索，本輪由搜尋實際進iCHEF Ymz_p5ur訂餐頁。頁面顯示打烊中、明天11:00開始營業及不接受訂餐；無可選自取時段。不把有菜單、商品價格或既有LINE頁當可下單，維持待查。",["https://www.facebook.com/weiyi.jpfood/","https://lin.ee/vXgi3e2","https://shop.ichefpos.com/store/Ymz_p5ur/ordering"],ordering_urls=["https://shop.ichefpos.com/store/Ymz_p5ur/ordering"],line_url="https://lin.ee/vXgi3e2",system="iCHEF 候選",status="待確認：已找到iCHEF，但現行頁顯示不接受訂餐",google_maps_verified=False),
    row("maps-haoshizai-jianan","好食在小吃店","麵食","新北市新店區建安街8號",None,
        "主Agent實際讀iCHEF資訊頁地址、02-2917-4253、統編87498049，再進ordering頁。現行頁僅供瀏覽菜單，提醒事項寫2024/5/2線上點餐系統合約到期停止使用，改電話訂購；電話不符合納入。該入口不再上架，店家仍保留待查其他自主系統，地址定位尚未補查。",["https://shop.ichefpos.com/store/cmIv_k4a/information","https://shop.ichefpos.com/store/cmIv_k4a/ordering"],ordering_urls=["https://shop.ichefpos.com/store/cmIv_k4a/ordering"],system="iCHEF（此入口停用）",google_maps_verified=False,status="待確認：舊iCHEF已公告停用，其他自主訂餐與定位待查"),
    row("maps-jamkitchen-xindian","jam kitchen","便當","新北市新店區中興路三段167號",None,
        "主Agent從搜尋進iCHEF H0HLV98j/ordering，讀新北新店站及餐盒菜單；現行頁明確標示僅供瀏覽菜單，沒有取餐時段或送單控制。搜尋資訊頁線索地址中興路三段167號尚未在店家資訊頁重新核對，故地址也維持待核，未加網站。",["https://shop.ichefpos.com/store/H0HLV98j/ordering","https://www.google.com/search?q=新店區公所+iCHEF+點餐"],branch="新北新店站",address_verified=False,google_maps_verified=False,ordering_urls=["https://shop.ichefpos.com/store/H0HLV98j/ordering"],system="iCHEF 候選",status="待確認：iCHEF僅供瀏覽菜單，地址定位待核"),
    row("maps-hao-lunchbox","皓古早味餐盒","便當","新北市新店區中興路三段233號",[24.9835241,121.54276],
        "主Agent讀Maps商家地址與02-8914-5946，沒有列網站。一次聚焦搜尋只找到訂便當公用菜單等線索；實際開快一點搜尋結果後要求LINE登入，尚未確認是否本店，不記錄登入跳轉或token，不視為本店官方點餐。未登入、授權或傳訊。保留待查。",[Q1,"https://www.google.com/search?q=皓古早味餐盒+線上訂餐"]),
]

for key,name,category,address,coords,source,note in [
    ("maps-roufanwan","揉飯丸","早餐","新北市新店區中興路三段180號",[24.9813764,121.5442229],Q1,""),
    ("maps-everyday-breakfast","每天吃早餐","早餐","新北市新店區中興路二段27號1樓",[24.9696519,121.5458737],Q1,""),
    ("maps-zhongxingze","中興澤腿庫飯便當","便當","新北市新店區中興路一段285號",[24.9686199,121.545324],Q1,"既有母清單條目，本輪補讀Maps結果，未確認點餐。"),
    ("maps-fanmian-297","飯麵小吃店","麵食","新北市新店區北新路一段297巷21號",[24.9679275,121.5406621],Q2,"鄰近原OSM飯麵osm-node-6969436654，原紀錄缺地址且名稱通用；同店身份待核，暫不合併或刪除舊來源。"),
    ("maps-huizhu-tomato","惠筑番茄麵","麵食","新北市新店區北新路一段297巷16號左側",[24.9678301,121.5409435],Q2,"鄰近原惠築經濟美食osm-node-6969436656，但店名不同且原紀錄缺地址；是否改名或不同店待核，未直接合併。"),
    ("maps-mianzhiyuan","麵之緣","麵食","新北市新店區北新路二段97巷9弄16號",[24.9737022,121.5420767],Q2,""),
    ("maps-zhangxiaoping","張小平古早味","麵食","新北市新店區北新路一段297巷25號",[24.9680756,121.540538],Q2,""),
]:
    records.append(row(key,name,category,address,coords,"主Agent實際讀到不含訂餐關鍵字的Maps道路／巷弄分類搜尋結果，名稱、地址、商家連結座標已記錄。本輪僅母清單補漏，尚未逐店驗證官方自主點餐。"+note,[source],status="待確認：Maps母清單補漏，尚未查核訂餐"))

for path in [ROOT/"audit/census/api-browser-findings.json",ROOT/"audit/pipeline-browser-reviews.json"]:
    merged={r["id"]:r for r in json.loads(path.read_text(encoding="utf-8"))}
    merged.update({r["id"]:r for r in records})
    path.write_text(json.dumps(list(merged.values()),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
report=dict(checked_at=DAY,agent="root",queries=[Q1,Q2],review_ids=[r["id"] for r in records],
    new_website_stores=0,grid_complete=False,category_complete=False,
    notes="未找到本輪可新增且完成點餐驗證的店家；未以搜尋結果或菜單作為上架證據。保留待查，兩筆疑似舊店不同名條目待去重。")
(ROOT/"audit/census/local-smallshops-20261130.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(f"Saved {len(records)} reviews/discoveries; no unverified stores published")
