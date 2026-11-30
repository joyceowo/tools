# 自主線上點餐平行查核

範圍沿用大坪林站 `(24.982899, 121.541351)` 直線三公里，不按行政區截斷。母清單保留所有餐飲候選、身分疑義與未定位資料，不預先用訂餐能力篩選。

## 分派與資料

- 北側：緯度 >= 24.982899；東南：緯度較低、經度 >= 121.541351；西南：其餘範圍內候選。
- 完成南東初搜的代理另協助北側359筆，分派保存在 `parallel-north-help-assignment.json`；北側原代理跳過這批，合併按穩定ID去重。
- `parallel-{north,south,west}-assignment.json` 保存完整分派 ID；`findings.json` 只寫實際研究過的店家；`search-log.json` 保存真實查詢、開啟結果與限制。
- `parallel-root-findings.json` 是主代理動態操作證據。代理的 pending 不會抹除舊結論，代理研究也不能直接升級服務；主代理 confirmed 必須有分店服務、訂餐入口及來源。
- `parallel-run-context.json` 記錄本次能力限制，不含金鑰。先前 API 成功不代表本次環境有金鑰。
- `workflow-stage-events.csv` 保留階段觀察；`dynamic-review-queue.csv` 包含未複查與複查仍待確認的候選。主 CSV 的「五階段查核紀錄」提供每階段原因、來源及日期。

## 搜尋順序與狀態

1. Places API `websiteUri`：由主流程統一配額與呼叫，不讓多代理各跑 pipeline。缺金鑰或超限記 blocked 後續查其他來源；無官網不排除店家。
2. Maps 網頁訂餐入口：供應商列表只是線索，媒合平台不納入自主訂餐。
3. 官網、Facebook、Instagram、LINE：會員、客服、好友、電話、內用桌邊點餐與訂位不等於分店線上自取或店家外送。
4. 你訂/Nidin、微碧、快一點、iCHEF、inline 等平台反查；inline 訂位不合格。
5. 僅在允許的存取方式下查 Maps 最新評論、公告及菜單照片，網址/QR Code 解碼後仍須核對分店與取餐流程。API 相關性評論不冒充最新評論。

關鍵字：線上點餐、網路訂餐、LINE點餐、LINE訂餐、加LINE、你訂、Nidin、微碧、快一點、提前點餐、預訂自取、外帶自取、店家外送。

階段 `pending` = 尚未完成；`checked` = 已做紀錄中明列的查詢或來源閱讀，**不表示所有平台、社群及關鍵字都搜過**；`blocked` = 該方法當次受限；`not_applicable` 須有具體理由。初搜覆蓋率、階段嘗試數與服務確認率分開，任何一項都不能冒充全區普查完成。

## 判定與保存

不依 API takeout/delivery 判定；HTTP 200、搜尋摘要、菜單、評論及好友頁都不單獨通過。動態入口核對分店名稱/地址、可選商品、取餐方式和有效日期時間。暫停接單、登入、403、憑證、CAPTCHA、機器人限制等保留當次原因，不繞過、不推定永久無服務。

「LINE ID」只保存有可追溯依據的識別碼；「LINE ID線索」保存未核實轉載，不從短網址猜 ID。點餐模式區分自助線上點餐、人工接單與未確認。服務費、運費、最低消費分開記，未知不填0；免運門檻、低消補差額也分開說明。測試地址僅用已公開商業地址，費用必須附地址/時段/購物車條件，不代表任意地址。

Google 內容不大量抓取或複製匯出；正式網站坐標優先採既有 OSM 等獨立來源，缺獨立定位不新增 Google 坐標到 Leaflet。不要保存登入 token、完整 HTML、評論全文或菜單照片。不得送出訂單、付款或傳訊店家。

## 統一合併與檢查

在 `food-map` 目錄執行：

```powershell
python -X utf8 audit/build_audit.py
python -X utf8 audit/census/publish_workflow.py
python -X utf8 audit/build_audit.py
python -X utf8 audit/census/verify_census.py --offline
python -X utf8 -m unittest discover -s audit/census -p test_workflow.py -q
```

出版腳本只新增主代理已確認、三公里內、ID未重複的服務入口；不會把研究代理的 pending 批次上架。`--offline` 驗證來源保留、地理範圍、費用及兩份CSV一致性；不宣稱HTTP下載驗證成功。需要測下載時在8081提供網站並省略該參數。

## 候選入口第二輪

`entrance-round2-snapshot.json` 凍結本次95筆範圍；三份assignment與findings必須逐ID完整一致。`entrance-round2-root-findings.json` 的 `review_method=browser_review` 表示主代理實際開啟／操作（仍可能待查），`evidence_review` 只表示複核代理證據，不能升級服務。`qualification=confirmed` 仍須通過三公里範圍與入口條件才能新上架。

`invalid_entrance=true` 只停用被證實失效的指定URL，設`active:false`並保存latestReview原因、來源與日期，保留歷史及其他有效入口。暫時打烊、登入或CAPTCHA不自動視為永久失效。

網站缺獨立座標不回填Google座標。凍結分派不因網站坐標清理而刪除；定位變更須另列原因，當前範圍內仍不可漏派。第二輪結果CSV同時列服務判定、地理範圍與網站狀態，避免將服務驗證當成地理驗證。

## 候選入口第三輪與獨立定位

`entrance-round3-snapshot.json` 凍結77筆待查範圍，3組分派26／26／25筆；各組findings與search-log只記本輪實際搜尋和開啟，不補造未做階段。主代理統一讀取 `entrance-round3-root-findings.json`，不得由子代理pending直接發布。`browser_review` 與 `evidence_review` 的差異沿用第二輪規則：前者可記實際操作，仍須依分店、商品、取餐方式及有效時段判定；後者只複核證據，不算動態完成。最終數字由合併結果計算，不在文件預填新增數。

定位另走 `entrance-round3-location-findings.json` → `entrance-round3-root-locations.json` 的批准流程。本輪5筆採新北市政府民政局門牌位置資料11511；保留完整raw_row、下載URL、資料集頁、版本、日期、授權與分店identity_sources。地址只允許NFKC、去樓層及明列別名（例如北新路一段／北新一段），道路、巷、弄、號碼須精確相同，不能模糊近址。EPSG:3826原始X/Y須以獨立CRS工具（如pyproj／PROJ）轉EPSG:4326並與批准座標比對。門牌定位確認不升級服務判定；發布只使用主代理批准的定位，不把Google資料改標為政府或OSM來源。

季節表單可作為特定套餐的自主預購入口，須保存官方分店連結、實際可選商品／數量／取餐日期時段與付款條件；不得提交表單或付款。以 `public_notes` 明列受理及取貨期間，以 `valid_until` 保存入口受理期限，合併為網站入口的 `validUntil`，期限以台灣日期判讀。僅確認季節預購，不延伸為日常外帶，也不把內用服務費套用外帶。其餘費用未知維持未確認。

本輪完成分派嘗試不代表五階段全部完成；沒有實做的階段維持pending或記明blocked，亦不得宣稱三公里所有店家盤點完成。
