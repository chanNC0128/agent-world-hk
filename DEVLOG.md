# Agent World — 完整工程開發日誌與 DLC 架構交接手冊 (DEVLOG)

> 最後更新：2026-12-09  
> 專案路徑：`C:\Users\User\.gemini\antigravity\scratch\agent-world`  
> 原構想文件庫（Obsidian Vault，僅供參考，程式碼已獨立於此以避開 iCloud 同步衝突）：  
> `c:\Users\User\iCloudDrive\iCloud~md~obsidian\hermes agent\Agent World`

---

## 一、快速啟動與驗證指令

### 1. 環境需求
- 使用本機 **Python 3.12**：`C:\Users\User\AppData\Local\Programs\Python\Python312\python.exe`
- 已安裝套件：`fastapi`、`uvicorn`、`pydantic`、`pytest`、`PyYAML`、`python-frontmatter`、`python-dotenv`（**零重型 C++ 依賴**，HTTP 請求皆使用 Python 標準庫 `urllib.request`）。

### 2. 啟動本機 Web 伺服器（給本機 Chrome 連 `http://127.0.0.1:8000`）
> 注意：在 Antigravity Windows 環境中，要讓使用者的本機 Chrome 連到伺服器，必須以 `BypassSandbox: true` 且 `IsDaemon: true` 啟動。
```powershell
C:\Users\User\AppData\Local\Programs\Python\Python312\python.exe -m uvicorn server.app:app --app-dir C:\Users\User\.gemini\antigravity\scratch\agent-world --host 127.0.0.1 --port 8000
```

### 3. 執行自動化測試（目前 8/8 全數通過）
```powershell
Set-Location 'C:\Users\User\.gemini\antigravity\scratch\agent-world'
C:\Users\User\AppData\Local\Programs\Python\Python312\python.exe -m pytest tests\test_kernel_and_packs.py -v --rootdir='C:\Users\User\.gemini\antigravity\scratch\agent-world'
```

---

## 二、核心架構：三層混合 DLC / Pack 系統

本專案參考 **RimWorld（Data-Driven Defs）+ ECS（組件資料解耦）+ Factorio（EventBus / Hook 外掛）** 設計，核心鐵律如下：

1. **核心引擎 `kernel/` 嚴格零業務邏輯**
   - [kernel/clock.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/kernel/clock.py)：確定性世界時鐘（每 tick = 15 分鐘，含 Day / Weekday / `HH:MM`）。
   - [kernel/rng.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/kernel/rng.py)：可重現 Seed 隨機數（`weighted_pick`）。
   - [kernel/event_bus.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/kernel/event_bus.py)：Pub/Sub 事件總線（保留最近 500 筆歷史）。
   - [kernel/scheduler.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/kernel/scheduler.py)：按優先級（priority）執行的 Tick 排程器。
   - [kernel/entities.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/kernel/entities.py)：極簡 `Agent` 與 `Memory` 殼，所有 DLC 狀態一律寫在 `agent.ext[pack_id]`（透過 `agent.component(pack_id, defaults)`）。
   - [kernel/pack_loader.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/kernel/pack_loader.py)：自動掃描 `packs/*/manifest.json`、依 `depends_on` 拓撲排序載入 `defs/*.json` 與 `plugin.py`。
   - [kernel/world.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/kernel/world.py)：純模擬核心。**`snapshot()` 會自動過濾 `world_ext` 中所有 `_` 開頭的私有鍵**（如 `_actions`、`_nodes_by_id`），確保 API JSON 序列化永不報錯。

2. **如何新增一個新 DLC（標準 SOP）**
   1. 建立資料夾 `packs/<new_pack_id>/`
   2. 新增 `manifest.json`：
      ```json
      {
        "id": "my_new_dlc",
        "name": "顯示名稱",
        "version": "0.1.0",
        "description": "一句話說明",
        "enabled_by_default": true,
        "depends_on": ["core_life"]
      }
      ```
   3. （可選）在 `packs/<new_pack_id>/defs/*.json` 放純資料定義（80% 新內容靠 JSON 擴充，免改程式）。
   4. 新增 `plugin.py`，實作 `def register(world: World, defs: dict[str, Any]) -> None:`：
      - 市民個人狀態放 `agent.component(PACK_ID, {...})`
      - 全域狀態放 `world.world_ext[PACK_ID] = {...}`（要給 API 調用的函式放進 `"_actions": {...}`）
      - 透過 `world.scheduler.add(name, fn, priority=...)` 掛載每 tick 邏輯
      - 透過 `world.bus.subscribe(topic, handler)` / `world.bus.publish(...)` 與其他 DLC 解耦互動
      - 透過 `world.register_action_provider(...)` 與 `world.register_action_executor(...)` 擴充市民行為
   5. 若需前端互動，在 [server/app.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/server/app.py) 加 API，並在 [web/app.js](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/web/app.js) 渲染 WebGL 圖層或抽屜面板。
   6. 在 [tests/test_kernel_and_packs.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/tests/test_kernel_and_packs.py) 加測試確認可獨立開關且不破壞零 Pack 運行。

---

## 三、全部 20 個已實作 DLC 清單與詳細內容

| # | Pack ID | 依賴 | `defs/` 資料檔 | 核心內容與機制 | EventBus 關鍵事件 |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | `core_life` | 無 | `locations.json`、`institutions.json`、`road_network.json` | 100 位港九市民（港島+九龍 12 分區）、**28 條 OpenStreetMap 真實香港道路折線**（含紅隧 316 點、西隧 215 點、彌敦道、軒尼詩道、英皇道、堅道等）與維港天星小輪航道、紅綠燈控制、弧長插值 `_sample_edge`（附車道方向角 `bearing`）、人行道步行（~5m 偏移）、日常作息、交友與規則寫作。 | `agent.acted`、`traffic.jaywalk`、`relationship.formed`、`book.released` |
| 2 | `economy_basic` | `core_life` | `economy.json` | Agent Coin (`AC`) 基礎錢包（`agent.ext["economy_basic"]`）：工作薪資、學習津貼、餐飲消費、出書版稅、城市累計 GDP 與交易筆數。 | 訂閱 `agent.acted`、`book.released` |
| 3 | `zoning_city` | `core_life` | `city_plan.json` | Cities: Skylines 城市規劃系統：R/C/I 需求條動態計算、市庫（AC）與稅收、幸福度、路況指數；支援玩家在地圖點兩點鋪路（`add_road`）與點擊劃分 R/C/I/娛樂/公園區（`add_zone`）。 | `city.road_built`、`city.zone_created` |
| 4 | `transport_sim` | `core_life` | `lines.json` | 參考《狂熱運輸》/ Bus & Train Simulator：港鐵港島線、港鐵荃灣線過海段、過海隧巴 101（紅隧）、綠色專線小巴 22 號、香港叮叮電車、**天星小輪（中環↔尖沙咀）**。具尖峰候車、紅綠燈停車、靠左行駛偏移、盈虧計算；**掛八號風球時自動停駛巴士／電車／小巴／天星小輪，港鐵維持運行**。 | 讀取 `hk_weather.suspend_surface_transit` |
| 5 | `hk_taxi` | `core_life` | `taxis.json` | 香港三色的士（13 輛）：**綠的新界的士**（HK$25.5 起，指定外圍區）、**紅的全地圖的士**（HK$29 起）、**黑的網約／隨機接客**（HK$38 起，支援路邊揮手＋手機 App 即時派單 `hail_black_taxi`）。沿真實香港道路行駛並接載市民。 | `taxi.app_hailed`、`taxi.trip_completed`、`traffic.red_light` |
| 6 | `hk_law` | `core_life` | `laws.json` | 香港現實法例（可逐條即時開關）：《道路交通規例 Cap. 374G》亂過馬路（2,000 AC）、衝紅燈（600 AC / 記 5 分）、超速（450 AC / 記 3 分）、《公安條例 Cap. 245》公眾地方擾亂秩序（1,500 AC）。 | 訂閱 `traffic.*` & `gta.incident` → 發布 `law.violation` |
| 7 | `hk_police` | `core_life`, `hk_law` | `police.json` | 7 支香港警力（中區／灣仔／北角／西區警署＋**西九龍衝鋒隊**）：沿真實港九道路巡邏，收到 `law.violation` 後最近警車出勤趕往現場、**先查身份證（僅能讀公開 `public_hkid`）**再開定額罰單（扣市民 AC 入市庫）。 | 訂閱 `law.violation` → 發布 `police.id_checked`、`police.ticket_issued` |
| 8 | `hk_emergency` | `core_life` | `emergency.json` | 香港消防處與醫管局 999 救援：依真實座標納入**瑪麗醫院、律敦治醫院、伊利沙伯醫院**與**中區／上環／尖沙咀消防局**；派出 3 輛救護車與 2 輛消防車沿真實街道處理中暑／火警／交通意外。 | `emergency.dispatched`、`emergency.resolved` |
| 9 | `citizen_identity` | `core_life` | （內建） | 依 `AGENT IDENTITY.md` / `TALENT.md` / `RELATIONSHIP.md`：公開 **香港身份證 `public_hkid`**（`AW-000000001`、Mod-11 真實格式證號如 `K482910(3)`、年齡、職業、違例紀錄——警察可查）＋ **市民不可見的隱藏檔案 `hidden_profile`**（10 項天生天賦 0–100 與星級、雙向父母／配偶／老師／同事／朋友關係圖）。 | 訂閱 `relationship.formed`、`police.ticket_issued` |
| 10 | `citizen_phone` | `core_life` | （內建） | 市民智能手機後端：同步世界時鐘、日曆行程與記憶、聯絡人通訊（發訊息自動回覆並結交好友）、呼叫網約黑的 App、並整合八達通餘額與紀錄。 | `phone.message_sent` |
| 11 | `npc_gta_ai` | `core_life` | `stimuli.json` | GTA 風格 NPC 感知與中斷反應狀態機：街頭快閃樂隊、黑雨、塞車、港產警匪片拍戲、街頭爭執；附近市民依性格即時圍觀／幫忙／歡呼／抱怨／逃離，產出街頭氣泡台詞、靈感值與記憶。 | `gta.incident` |
| 12 | `mirofish_oracle` | `core_life` | `scenarios.json` | 參考 `666ghj/MiroFish`：輸入新聞／政策／題材種子 → 群體立場辯論（可選連本地 Ollama 或離線群體模型）→ 生成**帶發生概率（%）的未來事件池** → 每 Tick 按概率自動投入城市，影響市民記憶與寫書靈感。 | `mirofish.predicted`、`mirofish.event_triggered` |
| 13 | `ai_department` | `core_life` | `providers.json` | 遵守 **Skill First** 原則（日常零 AI）：自動偵測本地 **Ollama (`11434`)** / **LM Studio (`1234`)** / 可選 **xAI Grok API (`XAI_API_KEY`)**；將市民的身份、性格與真實經歷記憶組裝成 Prompt 寫出短篇小說並存成 `data/books/LLM-BK-xxxx.md`（離線時自動降級輸出記憶草稿）。 | `book.llm_written` |
| 14 | `hk_weather` | `core_life` | （內建） | 香港天文台天氣與風球系統（天晴／驟雨／黑雨／三號風球／**八號風球 T8**），支援一鍵呼叫官方 Open Data API `data.weather.gov.hk` 同步此刻真實香港氣溫、濕度與警告。 | `weather.changed` |
| 15 | `hk_finance` | `core_life`, `economy_basic` | （內建） | **2026 香港真實經濟**：法定最低工資 **HK$43.1/hr**、市民專屬**八達通**（60 歲+自動配備**樂悠咭**享 \$2／兩折優惠、自動增值、茶餐廳凍檸茶波蘿油消費）、**港交所恒生指數 HSI** 與 5 隻港股（實施香港最新**「打風不停市」**）。 | 訂閱 `agent.acted` |
| 16 | `hk_media` | `core_life` | （內建） | 《香江日報》即時頭條與市民討論區熱話：監聽 MiroFish 大事件、天文台風球、999 救援、市民本地 LLM 出書、自然作品首作誕生、特區政府政策與樓市 CCL 動態，自動生成帶街坊留言的新聞。 | 訂閱 `mirofish.event_triggered`、`weather.changed`、`emergency.dispatched`、`book.llm_written`、`work.naturally_created`、`gov.policy_enacted`、`housing.daily_settlement` |
| 17 | `hk_housing` | `core_life` | `estates.json` | **真實香港住屋與物業生態**：公屋（觀龍樓／家維邨）／居屋（康山花園／駿發花園）／私人屋苑（太古城／黃埔花園）／**2026 簡樸房與劏房**（旺角／灣仔唐樓）／半山及西九豪宅共 10 個真實座標屋苑、**中原城市領先指數 CCL**、公屋輪候（5.3 年）、每晚 21:30 租金／供樓結算與住屋壓力記憶。 | 訂閱 `gov.policy_enacted` → 發布 `housing.daily_settlement` |
| 18 | `hk_daily_culture` | `core_life` | `culture.json` | **香港 24 小時民生節律與 8 大真實文化地標**：晨運飲茶、午市 HK$38 兩餸飯、三點三下午茶、**每晚 20:00 幻彩詠香江**、西九 Busking／廟街宵夜；市民自主走訪香港中央圖書館、西九 M+、香港故宮、中環大館、PMQ、灣仔藝術中心、油麻地百老匯電影中心與旺角二樓書店。 | 訂閱 `gov.policy_enacted` → 發布 `culture.landmark_visited`、`culture.city_moment` |
| 19 | `hk_government` | `core_life` | `policies.json` | **香港公共治理與民生福利**：醫管局公立醫院急症室實時輪候時間（瑪麗／律敦治／伊利沙伯）、打工仔**強積金 MPF** 自動供款、**公共交通費用補貼計劃**八達通自動回贈，以及 5 項可即時切換的香港政策（消費券、簡樸房津貼、藝發局創作資助、香港夜繽紛等）。 | 訂閱 `agent.acted`、`emergency.dispatched` → 發布 `gov.policy_enacted` |
| 20 | `natural_creation` | `core_life` | `forms.json` | **市民自然創作生態與第一份自然作品觀測站**：零人手點擊干預，市民從真實香港生活火花中自然經歷「靈感萌芽 → 取材醞釀 → 自然動筆 → 作品誕生」，依隱藏天賦產出短篇小說／散文／粵語歌詞／港產電影分場稿／視覺繪本／社會紀實並永久存檔 `data/works/NAT-xxxx.md`，同步觸發同城讀者書評與《香江日報》文化頭條。 | 訂閱多項城市生活事件 → 發布 `work.sparked`、`work.naturally_created`、`work.reader_reviewed` |

---

## 四、演進開發日誌（本次對話完成的所有階段）

1. **階段 1｜從 0 建立三層 DLC 核心與安全快照**
   - 脫離 `iCloudDrive` 解決高頻寫入衝突（改用記憶體熱模擬＋手動快照 [server/vault_export.py](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/server/vault_export.py)）。
   - 完成純核心 `kernel/` + 首批 DLC（`core_life`、`economy_basic`）。
   - 研究 `wangwailok/hong-kong-open-map` 與 `WNKK256/ENJO_MAP`，實作 [web/map_converter.js](file:///C:/Users/User/.gemini/antigravity/scratch/agent-world/web/map_converter.js)（瀏覽器端 PDF/PNG/JPG 分色向量化 → 香港地政總署 2D 風格＋程序生成街區建築，絕不破壞原圖）。

2. **階段 2｜Cities: Skylines 2D 面板 + 交通模擬 + GTA NPC + 本地 LLM 寫書**
   - 打造底部 Dock（速度控制、7+ 工具抽屜、R/C/I 需求條、市庫／市民／幸福／路況）與左上圖層檢視。
   - 新增 `zoning_city`、`transport_sim`、`npc_gta_ai`、`ai_department`。

3. **階段 3｜修復香港地政總署 2D 底圖顯示道路與建築**
   - 排查出 ArcGIS Vector Tile `root.json` 相對路徑導致 MapLibre 空白。
   - 改為官方標準 XYZ 瓦片：
     - 底圖：`https://mapapi.hkmapservice.gov.hk/gs/api/v1.0.0/xyz/basemap/WGS84/{z}/{x}/{y}.png`
     - 繁體中文地名：`https://mapapi.hkmapservice.gov.hk/gs/api/v1.0.0/xyz/label/hk/tc/WGS84/{z}/{x}/{y}.png`
   - 並提供「香港地政 2D / 香港航拍圖 / OSM 街道 / 手繪島」4 模式一鍵切換。

4. **階段 4｜香港法例 DLC、香港警察 DLC、三色的士幾何形狀與市民手機**
   - 新增 `hk_law`、`hk_police`、`hk_taxi`、`citizen_phone`。
   - 所有載具統一改用乾淨幾何形狀：
     - **新界的士**：綠長方形＋白橫條
     - **全地圖紅的**：紅長方形＋白橫條
     - **網約／隨機黑的**：黑長方形＋白橫條（接單亮藍框）
     - **警察**：縮成極小 `16×9px` 白底藍紅警燈方塊（零文字不遮地圖）
   - 市民手機支援時鐘、日曆、聯絡發訊與 Call 網約黑的。

5. **階段 5｜修復手機選單跳開 + 真實 OSM 道路 + HKID 身份證與關係圖 + MiroFish + 天文台**
   - 修復手機下拉選單跳開 Bug：名單僅載入一次、焦點在 `<select>/<input>` 時禁止重繪 DOM，並加入 `◀` / `▶` 切換鈕。
   - 透過 OSRM 抓取真實 OpenStreetMap 香港街道折線並離線存檔，所有角色與車輛改走真實彎道。
   - 新增 `citizen_identity`（HKID 公開證件＋上帝視角隱藏天賦＋互動式 SVG 人物關係圖）、`mirofish_oracle`、`hk_weather`。

6. **階段 6｜根治地圖放大時 Agent 與車輛飄移（全面改寫為原生 WebGL 圖層）**
   - 將所有實體從 HTML `maplibregl.Marker`（DOM 元素會與 WebGL 瓦片產生縮放飄移）**全面遷移為 MapLibre 原生 WebGL `circle` + `symbol` 圖層**（2x Retina Canvas 圖示 + `icon-rotate` 貼齊路向），並收緊車道偏移（車 ~2.5m、行人 ~5m），放大到 `zoom 19` 零飄移。

7. **階段 7｜跨海九龍擴展與真實 2026 香港系統**
   - 透過 OSRM 擴充至 **28 條港島＋紅隧／西隧＋九龍（尖沙咀／紅磡／佐敦／油麻地／旺角／西九）** 真實路網，市民增至 100 人。
   - 加入 **天星小輪（白綠菱形渡輪）**、**港鐵荃灣線過海**、**過海隧巴 101**、**黃身綠頂專線小巴**、**西九龍衝鋒隊**。
   - 新增 `hk_emergency`（真實醫院／消防局、救護車、消防車）、`hk_finance`（八達通、60+ 樂悠咭、2026 HK$43.1 最低工資、恒指打風不停市）、`hk_media`（《香江日報》與熱話）、以及香港天文台官方即時 API 同步。

8. **階段 8｜全面深化現實香港民生政經 + 市民自然創作生態觀測站（累計 20 個 DLC）**
   - 嚴格遵守「純核心不動 + 新增獨立 DLC + 原生 WebGL 零飄移」原則，新增 4 個深度模擬現實香港的 DLC：`hk_housing`、`hk_daily_culture`、`hk_government`、`natural_creation`。
   - 前端新增 WebGL 文化地標與香港屋苑圖層（`aw-landmarks-layer`，零 HTML Marker 飄移）、實時香港 24 小時節律徽章、「🏘️ 民生政經」抽屜與「🎨 自然作品觀測站」＋「完整原稿與創作溯源閱讀視窗」。
   - 成功在不做任何人手寫書干預下，從 Day 1 07:00 持續觀測 100 位港九市民生活直到歷史第一份自然作品自然誕生並永久存檔至 `data/works/NAT-0001.md`。

---

## 五、FastAPI 後端端點一覽（`server/app.py`）

- `GET /health`：健康檢查與目前啟用的 DLC 列表
- `GET /api/state`：完整世界快照（供前端 0.9s 輪詢）
- `POST /api/step` / `POST /api/play` / `POST /api/pause` / `POST /api/speed`：模擬時間控制
- `POST /api/packs`：熱切換啟用的 DLC 並以指定 Seed 重載
- `POST /api/city/road` / `POST /api/city/zone`：Cities: Skylines 鋪路與劃地
- `POST /api/gta/incident`：觸發 GTA 街頭突發事件
- `POST /api/law/toggle`：逐條開關香港法例
- `POST /api/police/check-id`：模擬香港警察查身份證（僅回傳 `public_hkid`）
- `GET /api/identity/{agent_id}`：上帝視角完整檔案（公開身份證＋隱藏天賦＋關係圖）
- `POST /api/taxi/hail`：手機呼叫網約黑的
- `GET /api/phone/{agent_id}` / `POST /api/phone/message`：市民手機資料與發送訊息
- `POST /api/mirofish/predict`：執行 MiroFish 群體推演並加入概率事件池
- `POST /api/weather/set` / `POST /api/weather/sync-hko`：切換或同步香港天文台實時天氣
- `POST /api/emergency/dispatch`：模擬 999 派出救護車或消防車
- `POST /api/gov/policy`：即時啟用／停用香港特區政府民生政策（消費券、簡樸房津貼、藝發局資助、交通補貼、夜繽紛）
- `GET /api/works` / `GET /api/works/{work_id}` / `POST /api/works/observe`：市民自然創作觀測站狀態、閱讀完整原稿與溯源、持續觀測直到自然作品誕生
- `GET /api/ai/models` / `POST /api/ai/write-book`：偵測本地 Ollama/LM Studio 與市民寫書
- `POST /api/map/custom` / `GET /api/map/custom` / `POST /api/export/snapshot`：自訂地圖存取與安全 Markdown 快照匯出

---

## 六、重要工程避坑備忘（新對話必讀）

1. **禁止使用 HTML `maplibregl.Marker` 畫移動實體**：一律透過 `registerMapIcons()` 畫 2x Canvas 圖示並放進 MapLibre 原生 WebGL `symbol`/`circle` 圖層，否則放大地圖會飄移。
2. **`world_ext` 私有函式必須加底線 `_`**：例如 `_actions`、`_nodes_by_id`，`kernel/world.py` 會自動濾掉，避免 JSON 序列化崩潰。
3. **手機介面定時刷新**：`loadAndRenderPhone()` 必須檢查 `document.activeElement` 是否在 `#phoneModal` 的 `<select>`/`<input>` 內，且用簽名比對，避免打斷使用者操作。
4. **切勿高頻寫入 iCloudDrive**：模擬熱狀態留在記憶體，匯出 Markdown 只做手動或每日一次。
5. **測試注意**：目前 Python 3.12 未裝 `httpx2`，故 `tests/test_kernel_and_packs.py` 直接呼叫 FastAPI 路由函式驗證，不依賴 `TestClient`。

---

## 七、開新對話框時的交接提示詞（可直接複製貼上）

```text
請先閱讀 @[C:\Users\User\.gemini\antigravity\scratch\agent-world\DEVLOG.md] 了解 Agent World 目前的完整架構、20 個 DLC 清單與啟動方式。
我們要繼續以「純核心不動 + 新增 DLC（packs/）」與「WebGL 零飄移」的原則往下開發，並持續讓它更像真實的香港。
先幫我確認專案測試與伺服器狀態，然後跟我討論下一步要加哪個 DLC！
```
