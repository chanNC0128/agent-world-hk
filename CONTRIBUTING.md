# 貢獻指南 — 如何為 Agent World 開發 Drop-in DLC（外掛模組）

歡迎一起把 **Agent World** 打造成最真實、最有生命力的 2026 香港開放式人工文明沙盒！

本專案採用 **「零業務邏輯純核心（`kernel/`）+ 單資料夾即插即用 DLC（`packs/<your_id>/`）」** 架構。  
你只需在 `packs/` 裡新增**一個自己的資料夾**，就能加入完整的香港後端模擬邏輯、互動 API、底部工具列分頁與 MapLibre 原生 WebGL 地圖圖層——**一行核心主程式（`kernel/`、`server/app.py`、`web/app.js`）都不用改，零 Git 合併衝突！**

---

## 一、5 分鐘快速開發第一個 DLC

### 1. 安裝依賴與跑通測試
```bash
pip install -r requirements.txt
pytest -v
```

### 2. 用 CLI 一鍵產生 DLC 骨架
```bash
python tools/dlc_cli.py new hk_happy_valley --name "跑馬地夜馬文化" --author "你的名字"
```
工具會自動複製 `packs/_template_dlc/` 建立好以下目錄結構：
```text
packs/hk_happy_valley/
├── manifest.json     # DLC 中繼資料與 depends_on 依賴聲明
├── defs/
│   └── config.json   # 純資料定義（地點、價格、事件表——80% 內容放這裡！）
├── plugin.py         # 後端模擬邏輯（register(world, defs)）
└── web.js            # （選配）前端自動載入的 UI 分頁與 WebGL 地圖圖層
```

### 3. 驗證你的 DLC 並啟動觀察
```bash
# 自動體檢你的 DLC（獨立載入 + 跑 15 步 + JSON 快照 + 存檔還原）
python tools/dlc_cli.py validate hk_happy_valley

# 啟動本機伺服器，打開 http://127.0.0.1:8000 即可看到你的新分頁與圖層！
python -m uvicorn server.app:app --host 127.0.0.1 --port 8000
```

---

## 二、必須遵守的 5 條工程鐵律

1. **嚴禁修改 `kernel/`**：所有領域邏輯只寫在 `packs/<your_id>/`。
2. **狀態隔離與 `_` 私有前綴**：
   - 市民個人資料一律用 `agent.component(PACK_ID, {...})` 存到 `agent.ext[PACK_ID]`。
   - 全域資料存到 `world.world_ext[PACK_ID]`。
   - 凡是**不可 JSON 序列化**的函式、快取或物件引用（例如 `"_actions": {...}`），鍵名**必須加底線 `_` 開頭**，`kernel/world.py` 會自動過濾。
3. **跨 DLC 解耦（嚴禁互相 `import`）**：
   - 想回應其他 DLC 的事件（例如打風、開罰單、市民自然創作出書），一律使用 `world.bus.subscribe(topic, handler)`。
   - 讀取其他 DLC 的狀態請用安全 `.get(...)`（例如 `world.world_ext.get("hk_weather", {})`），確保別人關掉該 DLC 時你的模組依然不報錯。
4. **前端嚴格遵守 WebGL 零飄移原則**：
   - **禁止使用 HTML `maplibregl.Marker`**（放大到 Zoom 19 會飄移）。
   - 一律呼叫 `window.AgentWorldUI.registerMapLayer(...)` 使用 2x Canvas + MapLibre 原生 WebGL `symbol` 圖層。
5. **支援存檔與無損還原**：
   - 不要把動態狀態藏在模組全域變數（module globals）裡，全部放進 `world.world_ext[PACK_ID]` 或 `agent.ext[PACK_ID]`，存檔系統（`export_state` / `restore_state`）就會自動幫你保存與續關！

---

## 三、全系統 EventBus 標準事件字典

你的 DLC 可以訂閱以下任何既有事件，也可以發布 `<pack_id>.<event_name>` 供其他 DLC 聯動：

| 事件主題 (Topic) | 發布者 | 關鍵 Payload 欄位 | 常見聯動用途 |
| :--- | :--- | :--- | :--- |
| `agent.acted` | `kernel` | `agent_id`, `agent_name`, `action`, `location_id`, `day`, `time` | 薪資、八達通消費、MPF、交通統計 |
| `traffic.jaywalk` | `core_life` | `agent_id`, `node_id`, `lng`, `lat` | 交通法例偵測與執法 |
| `relationship.formed` | `core_life` | `agent_id`, `other_id`, `agent_name`, `other_name` | 更新關係圖、創作靈感火花 |
| `law.violation` | `hk_law` | `agent_id`, `title`, `fine_ac`, `node_id`, `lng`, `lat` | 警車調度出勤 |
| `police.ticket_issued` | `hk_police` | `officer`, `target`, `law`, `fine_ac`, `day`, `time` | 寫入 HKID 紀錄、市民情緒 |
| `emergency.dispatched` / `resolved` | `hk_emergency` | `unit`, `kind`, `title`, `node_id`, `location_name` | 急症室輪候波動、新聞頭條 |
| `weather.changed` | `hk_weather` | `code` (`SUNNY`/`SHOWER`/`BLACK_RAIN`/`T3`/`T8`), `label`, `signal` | 停駛地面交通、股市／市民行為變化 |
| `housing.daily_settlement` | `hk_housing` | `ccl_index`, `avg_housing_stress`, `total_rent_ac` | 樓市新聞、創作生活壓力題材 |
| `culture.landmark_visited` | `hk_daily_culture` | `agent_id`, `landmark_name`, `category`, `experience` | 文化積澱、自然創作火花 |
| `culture.city_moment` | `hk_daily_culture` | `moment_id`, `title`, `participants`, `memory` | 20:00 幻彩詠香江、兩餸飯等日常時刻 |
| `gov.policy_enacted` | `hk_government` | `policy_id`, `title`, `bureau`, `enabled` | 全城政策響應（消費券、津貼、藝發局） |
| `gta.incident` | `npc_gta_ai` | `stimulus_id`, `title`, `location_id`, `witnesses` | 街頭突發事件目擊與靈感 |
| `mirofish.event_triggered` | `mirofish_oracle` | `title`, `category`, `probability`, `location_id`, `impact` | 城市宏觀事件與頭條 |
| `work.naturally_created` | `natural_creation` | `id`, `is_first`, `title`, `form_name`, `author_name`, `quality` | 文化頭條、版稅、市民讀後感 |

---

## 四、Drop-in API 與前端 `AgentWorldUI` SDK 速查

### 後端免改 `server/app.py`
只要在 `plugin.py` 把函式放進 `world.world_ext[PACK_ID]["_actions"]`，前端或外部程式就能直接呼叫：
```http
POST /api/packs/<pack_id>/action/<action_name>
Content-Type: application/json

{"params": {"key": "value"}}
```

### 前端 `packs/<pack_id>/web.js` 自動載入 SDK
```js
// 1. 呼叫自己 DLC 的後端動作（自動刷新地圖與面板）
await window.AgentWorldUI.callPackAction("my_dlc", "my_action", { amount: 100 });

// 2. 在底部 Dock 自動註冊一個新抽屜分頁
window.AgentWorldUI.registerTab({
  id: "my_dlc",
  icon: "🐎",
  label: "夜馬",
  title: "🐎 跑馬地夜馬控制台",
  render(state, ui) {
    return `<div>...</div>`;
  },
});

// 3. 註冊原生 WebGL 零飄移地圖圖層
window.AgentWorldUI.registerMapLayer({
  id: "my_dlc_spots",
  iconId: "my-dlc-pin",
  iconSize: [18, 18],
  layerGroup: "landmarks",
  drawIcon(ctx, w, h) { /* 2x Canvas 繪圖 */ },
  getFeatures(state) { /* 回傳 GeoJSON Point Feature 陣列 */ },
  popupHtml(props, state) { return `<div>${props.name}</div>`; },
});

// 4. 往右上角「城市即時動態」推送事件卡片
window.AgentWorldUI.registerFeedProvider((state) => [
  `<div class="feed-item">🐎 跑馬地今晚舉行夜馬賽事！</div>`,
]);
```

---

## 五、歡迎認領的「現實香港 DLC」與「Unreal Engine 5 串接」靈感清單

### 🎬 Unreal Engine 5 影片／遊戲串接方向（重點長期目標！）
我們的長期願景是把 Agent World 作為 **Unreal Engine 5（UE5）的模擬大腦**，讓這座活生生的香港城市能用來**自動拍出 3D 影片（Machinima / 虛擬拍攝）**或直接**當成開放世界遊戲遊玩**：
- **`ue5_websocket_bridge`**：新增即時 WebSocket 串流端點，把 100 位市民、港鐵／巴士／天星小輪／警車的 WGS84 座標轉換為 UE5 相對公尺座標 `(X, Y, Z, Yaw)` 與動畫狀態（`walk`、`wait_light`、`react:cheer`、`create_work` 等）。
- **`ue5_cinema_director`**：自動偵測高張力事件（八號風球、999 救援、市民完成自然作品、20:00 幻彩詠香江），輸出鏡頭腳本（Camera Cut / Focus Target）供 UE5 Sequencer 自動取景拍片！
- **`ue5_player_avatar`**：讓 UE5 遊戲玩家作為一位真實市民連線進入 Agent World，與其餘 100 位 AI 市民對話、乘車、影響新聞與自然創作。

### 🇭🇰 現實香港系統 DLC（Good First DLCs）
- **`hk_happy_valley`**：跑馬地星期三夜馬（Happy Wednesday）賽馬文化、啤酒園社交與馬會慈善基金回饋。
- **`hk_mtr_disruption`**：港鐵突發信號故障、接駁巴士應變與市民紅隧大塞車反應。
- **`hk_education_dse`**：香港中學 DSE 放榜、大學聯招 JUPAS、補習天王與校園社團生活。
- **`hk_festivals`**：維園年宵花市、七月會展香港書展、中秋大坑舞火龍、農曆新年維港煙花匯演。
- **`hk_cantopop_live`**：紅磡香港體育館（紅館）演唱會搶飛潮、啟德體育園大型賽事與樂迷散場人潮。
- **`hk_hiking_trails`**：週末麥理浩徑／龍脊／太平山晨運與漁護署郊野公園生態。
- **`hk_wet_market`**：街市買餸物價波動（豬肉、菜心、海鮮）、大牌檔與冰室餐牌通脹。

---

## 六、提交 Pull Request 前的檢查清單
```bash
python tools/dlc_cli.py validate
pytest -v
```
確認所有檢查皆為 **PASS**，且 PR 內不包含本機存檔（`data/world_save.json`、`data/works/` 等）即可送出！
