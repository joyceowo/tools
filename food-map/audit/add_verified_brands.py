"""Apply attributed brand reviews from 2026-11-30; preserve earlier audit rows."""
import hashlib
import json
from pathlib import Path
import build_audit as audit

ROOT = Path(__file__).resolve().parent.parent
DATE = "2026-11-30"
def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))
def save(path, data):
    (ROOT / path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

data, manual = read("stores.json"), read("audit/manual-audit.json")
new = [
    dict(id="osm-node-3835317073", name="拉亞漢堡", branch="北市木新店", categories=["早餐", "麵食"], address="臺北市文山區木新路三段308號1樓", coordinates=[24.9809507,121.5572131], phone="02-8661-2968", url="https://iding.tw/store/b53371b5", label="微碧線上點餐", type="website", services=["pickup"], sources=["https://istore.laya.com.tw/brands/d8ab3a44/stores", "https://www.laya.com.tw/news-detail/20261001/"], evidence="開啟微碧實際分店頁，核對木新路三段308號1F及02-8661-2968；自取分頁已選取，顯示11/30當日可訂時間，餐點有可選按鈕（部分品項售完）。店家詳情列週一線上訂購06:50–13:30。", notes="線上預約自取；部分餐點可能售完，取餐時間依訂餐頁為準。", logo="laya.png", background="#ffffff", original="https://weiby-breakfast-store.s3-us-west-2.amazonaws.com/Weiby_Breakfast_Store_143840459911164E/logo.png?t=1795973109338"),
    dict(id="osm-node-3809467542", name="Q Burger", branch="新店中興店", categories=["早餐", "漢堡"], address="新北市新店區中興路三段156號1樓", coordinates=[24.9806264,121.5445956], phone="02-2918-6005", url="https://apps.apple.com/tw/app/q-burger%E7%B7%9A%E4%B8%8A%E8%A8%82%E9%A4%90/id6738704034", label="官方 APP（iOS）", type="app", services=["pickup"], sources=["https://www.qburger.com.tw/article/40-%E3%80%90%E6%96%B0%E5%BA%97%E4%B8%AD%E8%88%88%E5%BA%97-0", "https://www.qburger.com.tw/"], evidence="本次開啟官方分店文章，核對中興路三段156號1樓，明載APP點餐快取；開啟文章提供的iOS下載連結，實際到達仍有效的Q Burger線上訂餐App Store頁，開發者為饗樂餐飲。屬官方分店服務說明與下載入口查核；未登入APP，未確認分店即時接單與可選品項。", notes="須下載官方 APP 並選擇新店中興店；此入口為 iOS，Android 下載方式可參閱官方網站。分店接單與品項請以 APP 為準。", logo="qburger.svg", background="#274b3b", original="https://www.qburger.com.tw/assets/images/logo-cw-h.svg"),
    dict(id="osm-node-9613222163", name="福勝亭", branch="新店店", categories=["便當", "麵食"], address="新北市新店區北新路三段113號2樓", coordinates=[24.9823201,121.5412797], phone="02-2916-1348", url="https://online.order.erptaiwan.com/TonKatsu/", label="官方線上點餐", type="website", services=["pickup"], sources=["https://www.tonkatsu.com.tw/"], evidence="從福勝亭官網核對線上訂購連結；實際選擇新北市→新店區→新店店，系統顯示北新路三段113號2樓與02-2916-1348。以非會員進入當日外帶自取餐點選單，列日式味噌烏龍麵定食170元等可選品項；購物車仍空白，沒有提交訂單、付款。對外保存通用入口，未保存暫存訂餐識別碼。", notes="進入官方系統後選新北市／新店區／新店店。線上訂餐11:00–20:00，須線上付款並以訂單確認簡訊為準。", logo="tonkatsu.png", background="#59492f", original="https://www.tonkatsu.com.tw/assets/img/index/logo.png"),
    dict(id="osm-node-3522835293", name="少點鹽健康餐盒專賣", branch="文山萬隆店", categories=["便當"], address="臺北市文山區羅斯福路五段186號", coordinates=[25.0039338,121.5384149], phone="02-3234-0212", url="https://lin.ee/hA7TbNJ", resolved="https://line.me/R/ti/p/@081tckgm", label="LINE 訂餐洽詢", type="line", services=["store-delivery"], sources=["https://www.healthittaipei.com.tw/page/news/show.aspx?kind=8&num=48&lang=TW", "https://www.healthittaipei.com.tw/page/about/index.aspx?kind=3&lang=TW", "https://www.healthittaipei.com.tw/page/cart/help.aspx"], evidence="開啟官方萬隆店頁核對羅斯福路五段186號，明確標『訂餐在這』並提供該LINE；實際開啟短連結可到LINE加好友頁。官網明示品牌配送0–3公里滿600元免運，購物須知區分現做便當的大台北配送與冷凍宅配，需填地點及日期時間。本次未登入LINE、未取得店家回覆，未驗證LINE內自助菜單與即時接單；僅收錄官方明示的LINE受理及品牌外送，未確認自取。", notes="由官方門市頁提供的 LINE 洽詢訂餐，需店家回覆確認；不是已驗證可立即結帳的自助菜單。", delivery="品牌公告距門市0–3公里滿600元免運；實際可送地址、門檻與出餐安排須由門市確認，未保證目前接單。", logo="healthit.png", background="#557342", original="https://www.healthittaipei.com.tw/upload/admin/202006171333260.png"),
]
logos = read("assets/logos/sources.json")
for item in new:
    assert audit.distance(audit.CENTER,item["coordinates"])<=3000
    method={"label":item["label"],"url":item["url"],"type":item["type"],"services":item["services"],"verifiedAt":DATE,"verification":{"method":"browser","checkedAt":DATE,"pageExists":True,"evidence":item["evidence"]}}
    if item.get("resolved"):method["resolvedUrl"]=item["resolved"]
    store={k:item[k] for k in ["id","name","branch","categories","address","coordinates","phone","notes"]}
    store.update(category=item["categories"][0],services=item["services"],ordering=[method],verifiedAt=DATE,coordinateSource="https://www.openstreetmap.org/node/"+item["id"].split("-")[-1],sources=[*item["sources"],item["url"]],logo={"url":"assets/logos/"+item["logo"],"source":item["sources"][0],"originalUrl":item["original"],"background":item["background"],"verifiedAt":DATE})
    if item.get("delivery"):store["deliveryNotes"]=item["delivery"]
    data["stores"]=[s for s in data["stores"] if s["id"]!=store["id"]]+[store]
    row={"id":store["id"],"match_id":store["id"],"name":store["name"],"branch":store["branch"],"categories":["麵店" if c=="麵食" else c for c in store["categories"]],"address":store["address"],"coordinates":store["coordinates"],"official_website":item["sources"][0],"sources":store["sources"],"ordering_urls":[item["url"]],"status":"已確認","pickup":"已確認" if "pickup" in item["services"] else "未確認","store_delivery":"已確認（品牌公告；需門市確認）" if "store-delivery" in item["services"] else "未確認","evidence":item["evidence"],"checked_at":DATE,"current_review":True,"website_listed":True,"next_step":"已收錄；定期複查。"+item["notes"]}
    manual=[r for r in manual if r["id"]!=row["id"]]+[row]
    blob=(ROOT/"assets/logos"/item["logo"]).read_bytes()
    record={"brand":item["name"],"file":item["logo"],"source":item["sources"][0],"originalUrl":item["original"],"verifiedAt":DATE,"sha256":hashlib.sha256(blob).hexdigest(),"bytes":len(blob)}
    logos=[s for s in logos if s["file"]!=item["logo"]]+[record]

reviews=[
    ("osm-node-2772751587","十里安手麵","未確認",["https://www.shihliannoodle.com.tw/"],"實際開啟CSV官網線索，瀏覽器回報ERR_NAME_NOT_RESOLVED，無法取得網頁；不能因此推定店家歇業或沒有其他訂餐方式。","查找目前官方社群與有效的新訂餐入口"),
    ("osm-node-13937542926","梁社漢排骨","暫停接單",["https://www.google.com/maps/search/梁社漢排骨新店建國店/","https://order.quickclick.cc/tw/portals/buygood/","https://ezorder.8way.com.tw/231002,9"],"舊快一點總頁建國店標暫不供應；Google Maps目前提供ezorder.8way官方網域入口，分店頁核對建國路114號，有餐點但當下明示『暫時停止點餐，目前無法提供點餐服務』。不作為可用訂餐店上架。","於營業時段重查新官方系統；勿用舊總頁的外送標籤推定可接單"),
    ("osm-node-11392563202","禾牧麵食料理","未確認",["https://www.google.com/maps/search/禾牧麵食料理/"],"核對Google Maps景美街118號商家及線上點餐選擇頁，取貨目前只列Uber Eats。尚未找到店家官方自取或店家外送入口；不代表不存在其他服務。","繼續找官方網站／LINE的有效訂餐入口"),
    ("osm-node-2307723073","麥味登","未確認",["https://weborder.youngqin.com.tw/Login.aspx?ReturnUrl=/","https://www.mwd.com.tw/index.php?code=list&ids=832"],"研究時實際讀取原網站線索，重新導向『加盟店訂購網』，屬加盟端後台。品牌官方APP說明支援取餐但僅限指定門市，尚未取得北市文山木柵店適用證據。","需確認該店列於消費者APP可點門市；不要使用加盟後台連結"),
]
for id,name,status,sources,evidence,next_step in reviews:
    row={"id":"review-brands-"+id,"match_id":id,"name":name,"status":status,"pickup":"未確認","store_delivery":"未確認","current_review":True,"checked_at":DATE,"sources":sources,"evidence":evidence,"next_step":next_step}
    manual=[r for r in manual if r["id"]!=row["id"]]+[row]
save("stores.json",data);save("audit/manual-audit.json",manual);save("assets/logos/sources.json",logos)
print("Applied 4 new brands and 4 unresolved/suspended reviews.")
