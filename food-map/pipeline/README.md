# 免費優先的店家搜尋與驗證流程

## 免費方案的範圍

預設不呼叫Google、不需要API Key、不需要安裝套件。Python標準函式庫會從既有CSV／OSM／店家自行公開的結構資料查找官方訂餐入口；不收費的公開網站仍可能有使用限制、robots規則或配額，遇到限制保留待查，不繞過。

需要Google搜尋時，優先使用 **Maps Demo Key**：不需輸入計費資料，超過每日配額會停止，限測試原型，不適合正式營運。需個人Google帳號，Workspace帳號不適用；資格與額度以Google頁面為準。

參考（查核日期2026-11-30）：

- [Demo Key申請及限制](https://developers.google.com/maps/demo-key)
- [Places設定](https://developers.google.com/maps/documentation/places/web-service/get-api-key)
- [目前價目表](https://developers.google.com/maps/billing-and-pricing/pricing)
- [Places資料使用政策](https://developers.google.com/maps/documentation/places/web-service/policies)

正式Key採用量計費，即使有免費額度，也不是無條件免費。Text Search Pro及Nearby Search Pro目前每月各5,000次免費；Place Details Enterprise（含websiteUri）每月1,000次免費。只要求ID的Text Search Essentials IDs Only目前免費上限為Unlimited。SKU依FieldMask變動，不能把所有查詢都當免費。本工具的`ids-only`固定只取ID，不允許取得websiteUri；沒有自動升級欄位或切換付費Key。

## 申請及設定Demo Key

1. 用個人Google帳號開啟上述Demo Key官方頁面，按 **Get a Demo Key**，依頁面完成資格及專案步驟，自行閱讀條款。不要升級或連結計費帳戶來解除配額。
2. 在Google Cloud專案的API與服務確認Places API (New)可用。可設定API限制時只允許需要的API；本機伺服器呼叫與網頁HTTP referrer限制不同，不要把網頁限定Key拿來跑Python。
3. Key只放目前PowerShell的環境變數，**不要貼到聊天、stores.json、config.json或前端JS**。本機HTTP server會提供food-map目錄內檔案，所以連`.env`也不要放該目錄。

在PowerShell執行：

```powershell
Set-Location C:\_Flutters\Code\tools\food-map
$taskDemoSecret = Read-Host '貼上 Google Maps Demo Key' -AsSecureString
$env:GOOGLE_PLACES_API_KEY = [System.Net.NetworkCredential]::new('', $taskDemoSecret).Password
$env:FOOD_MAP_KEY_KIND = 'demo'
python -X utf8 pipeline/run.py discover --mode demo --details-demo --limit 5
```

程式無法從Key字串辨認它是否真的為Demo Key。`FOOD_MAP_KEY_KIND=demo`只是你對Key來源的設定，不會把正式Key變免費；要避免計費，請確定使用未連結帳單的Demo專案。Key不會寫入程式、CSV、執行紀錄或瀏覽器。

執行完可清除本次環境變數：

```powershell
Remove-Item Env:GOOGLE_PLACES_API_KEY
Remove-Item Env:FOOD_MAP_KEY_KIND
```

## 平常如何執行

```powershell
# 完全不呼叫Google：查核網站線索、加入驗證通過者、重建CSV
python -X utf8 pipeline/run.py run --limit 10

# 建立全部484格×34類待辦，優先區公所周邊；不發網路請求
python -X utf8 pipeline/run.py plan

# Demo搜尋＋官方頁面驗證＋更新網站/CSV，總Google請求最多5次
python -X utf8 pipeline/run.py run --mode demo --details-demo --limit 5

# 查看進度，不發網路請求
python -X utf8 pipeline/run.py status
```

`config.json`預設Google關閉，單次最多10次Google請求、本機每日最多50次（含失敗、分頁、Details），網站每次10家、每家最多4頁、每主機間隔1秒。`--limit`只會收緊單次Google上限；每日上限仍受設定限制。429或403立即停止Google階段，剩餘工作留待下輪；網站階段可繼續。不自動重試Google失敗請求。不因查完一批而宣稱全量完成。

本機計數按台北日期，不是Google帳務配額；不能阻止其他程式／其他Key共用專案的用量。正式Key的預算警示也不是硬性停止付款。免費優先請保留Demo模式及不連結帳單。

## 實際處理流程

1. Google Text Search (New)使用250公尺方格的矩形邊界與餐飲分類，取得ID及分頁token，按Place ID去重。一次20筆，讀取分頁；總數達60時產生125公尺子格，仍滿額則再細分至31.25公尺。查詢回傳完也不等同普查完成。
2. `--details-demo`僅在Demo模式讀取官網連結於記憶體。從店家網頁自己的Restaurant JSON-LD擷取名稱、地址與座標，才建立獨立來源候選；若頁面無足夠資料，僅保留Place ID待後續研究，不捏造店家資料。這個欄位對正式Key可能計費，所以ids-only模式禁止呼叫。
3. 既有CSV候選及新候選逐家讀取網站、robots與點餐連結；不登入、不送出訂單、不付款、不繞過憑證或反機器人限制。排除UE、FP及inline訂位頁。
4. HTTP200、菜單、LINE好友頁、品牌APP公告、動態JS空殼都維持待查。自動上架需要核對分店與獨立地址，以及同站POST訂餐表單內可選商品、未過期日期、可用時段及送出控制；外送另需配送地址欄。只辨識這種可明確驗證的靜態表單，不能完整驗證所有第三方系統。
5. 通過者使用獨立來源座標再次檢查大坪林直線3公里、依ID去重加入stores.json，再重建主CSV。未知費用維持未確認。**多數你訂／Oddle／iCHEF等動態服務仍需主Agent瀏覽器複查**；程式輸出待查入口，沒有假裝完整操作動態取餐流程。

自動管理的訂餐入口日後複查未通過時，保留母清單與舊證據，暫停該自動入口的網站顯示；不因此刪除人工已確認的其他入口。不同來源ID但同店名／分店與地址也不重複上架。流程須執行命令才會跑，尚未設定背景排程。

## 檔案與Google資料邊界

- `audit/pipeline-checks.json`：官方頁面連線結果、實際原因、候選網址；不保存完整HTML。
- `audit/pipeline-review-queue.csv`：下一輪瀏覽器複查清單。
- `audit/pipeline-browser-reviews.json`：主Agent實際操作瀏覽器的獨立人工紀錄。重新執行流程會將結果合併到兩份待查CSV的「瀏覽器」欄位，保留原自動檢查結果以便追溯。
- `audit/census/api-browser-findings.json`：同步主CSV的人工查核證據；未確認者維持pending。每筆記錄有來源、查核日期及實際觀察。
- `audit/pipeline-google-review.csv`：Google找到的Place ID、Maps入口與後續處理階段。尚未取得獨立店家資料時不虛構名稱，也不等同已上架。
- `audit/pipeline-candidates.json`：店家網頁自行公開的獨立來源候選。
- `audit/pipeline-verified.json`：可用靜態訂餐表單的驗證證據。
- `audit/restaurant-audit.csv`：原母清單加上自動檢查欄位，待查不刪除，也不把自動HTTP結果覆蓋人工結論。
- `audit/pipeline-status.json`：本流程實際狀態，不宣稱已完成Google連線或普查。
- `C:\_Flutters\Code\tools\.food-map-private\state.json`：網站目錄外的Place IDs、進度、分頁token與用量；不含API Key，Git已忽略。只允許同一個流程執行，避免平行超額。

Google名稱、地址、座標、照片或評論不透過此流程存入Leaflet/OSM地圖或CSV。Google回傳官網僅作瞬時查找，正式記錄須來自店家自己的頁面或原有獨立來源；沒有獨立來源就保留待查。Google原始商家資料的長期匯出與非Google地圖呈現受政策限制，不能把本工具視為Google地圖資料庫匯出器。Demo Key亦不解除這些資料使用限制。

2026-11-30已由使用者完成真實Places呼叫，紀錄有5次請求與5個Place ID。這不是新增5家已驗證店家：當時僅3個ID做過官網查詢，沒有取得足夠獨立候選資料，沒有新增上架。舊版沒有保存這3筆失敗的具體原因，不能回填臆測結果。新版會先續查未處理ID、再補查舊版缺漏的原因，然後才搜尋新網格；每個階段都另外計數。單次5次上限包含搜尋與Details，不是5次搜尋加上不限量Details。

在你已設定Demo Key的PowerShell中重新執行 `python -X utf8 pipeline/run.py run --mode demo --details-demo --limit 5` 即可續查。若執行時只用 `run --limit 10`，Google仍預設關閉，只跑免費官網查核；status的google_mode是本次模式，google_last_success是歷史連線成功時間，兩者不矛盾。

2026-11-30使用者重跑後累計10次Google請求、5個ID的官網查詢均已嘗試。主Agent逐一開啟Maps與相關官網後，意享為已上架的重複候選，其餘4家保留待查。另由既有待確認清單驗證拾汣茶屋新店大坪林店的DUDOO分店、預訂自取及商品規格介面後新增網站，總數47家。這是人工確認，不列為靜態檢查器的自動通過；未完成的網格與分類查核不因此標為完成。

測試：`python -m unittest discover -s pipeline -p test_pipeline.py -v`。


## 已查核店家的去重與續查

`check_seeds` 讀取唯一判定主檔 `audit/qualification-registry.json`，比對固定ID或唯一的店名、分店及地址。`pending`以及舊版`not_qualified`不會因初搜過就略過；它們繼續查未完成的入口。只有`confirmed_unqualified`且附有店家聲明／官方公告證據的紀錄，在沒有新網址時略過例行重查；新網址、明確指定重查或有新店家公告時重新查核。

`recheck_known_unqualified: true` 可強制重查已確認不符合者。後續紀錄持續寫入主檔的判定歷史與workflow，CSV及網站索引由主檔自動產生。沒有新增背景排程。
