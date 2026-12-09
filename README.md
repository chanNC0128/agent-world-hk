# Agent World — Real Hong Kong Civilization Sandbox & Future Unreal Engine 5 World Brain

[繁體中文](#繁體中文介紹) | [English](#english-overview)

> **v1.0 Open Collaboration Release** — A pure-kernel, 20-DLC living simulation of **2026 Hong Kong (HK Island + Kowloon)** with real-time **繁體中文 / English** UI switching, organic citizen creative works, and a **Drop-in DLC SDK**.  
> **Long-Term Vision**: Connect this autonomous Hong Kong simulation brain to **Unreal Engine 5 (UE5)** to render **living cinematic films / machinima** and **playable 3D open-world Hong Kong games**!

---

## 繁體中文介紹

### 專案願景：從「真實香港 2D 模擬大腦」走向「Unreal Engine 5 影片與遊戲」
**Agent World** 目前處於 **v1.0 初版**，已經完整打造出一個會自主運轉的 **2026 真實香港人工文明大腦**（100 位港九市民、28 條真實 OpenStreetMap 街道與紅隧／西隧、港鐵／過海巴／叮叮／小巴／天星小輪、三色的士、香港法例與警務查身份證、999 消防救護、天文台實時 API 與八號風球、八達通與樂悠咭、港交所恒指打風不停市、公屋／居屋／私樓／簡樸房與 CCL 樓價、24 小時民生與 8 大文化地標、醫管局急症室輪候與政策、以及**市民零干預自然產出原創文字與音樂作品**）。

**我們未來的核心目標**：
1. **串接 Unreal Engine 5（UE5）製作影片（虛擬拍攝 / AI 電影 / Machinima）**：透過即時狀態與事件串流（REST / WebSocket），讓 UE5 攝影機導演自動跟拍香港街頭自然發生的突發故事、颱風夜歸、維港夜景，甚至直接把市民自然寫出的《港產電影分場劇本》與《原創粵語旋律》拍成 3D 影片！
2. **串接 Unreal Engine 5 當成開放世界遊戲遊玩**：將這套「純核心 + DLC」後端作為 3D 香港城市的 AI 大腦，讓玩家以第一人稱走進香港街頭，或以上帝視角化身市長干預法例、政策與城市規劃。
3. **開放社群共同擴充（Drop-in DLC 生態）**：現在即可在程式內 **一鍵切換繁體中文 / English**，並歡迎所有對模擬引擎、香港文化、AI Agent 或 Unreal Engine 5 有興趣的開發者一起寫 DLC 或打造 UE5 橋接器！

### 架構與核心特色
- **純核心 + 20 個可熱插拔香港 DLC**：`kernel/` 嚴格零業務邏輯，所有玩法都獨立在 `packs/<id>/`。
- **即時中英文自由切換（繁體中文 / EN）**：網頁左上角一鍵切換介面語言（`🌐 EN` / `🌐 繁中`），免重整即時生效。
- **市民自然創作觀測站（`natural_creation`）**：零人手干預，市民從真實香港經歷自然萌芽、醞釀並發表完整作品，內建 **Web Audio 原創香港旋律合成器、粵語朗讀、維港生成式插畫與創作溯源時間軸**。
- **原生 WebGL 零飄移地圖**：使用香港地政總署官方 2D 底圖與繁中地名，全移動載具採用 MapLibre 原生 WebGL 圖層（Zoom 19 零飄移）。
- **離線續跑 & 暫停續關存檔**：支援自動無損存檔，可切換「離開時暫停並原地接續」或「不開網頁／重啟也自動補跑追趕」。
- **零改檔 Drop-in DLC SDK**：只需在 `packs/<your_dlc>/` 新增一個資料夾，免改 `kernel/`、`server/app.py`、`web/app.js` 即可自動掛載後端 API、底部抽屜面板與 WebGL 圖層。

### 快速啟動（Python 3.12+）
```bash
pip install -r requirements.txt
python -m uvicorn server.app:app --host 127.0.0.1 --port 8000
```
打開瀏覽器造訪 http://127.0.0.1:8000（點左上角 **`🌐 EN`** / **`🌐 繁中`** 可自由切換中英文）。

### 參與開發與寫 DLC
```bash
# 1. 一鍵產生新 DLC 範本
python tools/dlc_cli.py new hk_happy_valley --name "跑馬地夜馬文化" --author "YourName"

# 2. 自動體檢全部 DLC 與跑測試
python tools/dlc_cli.py validate
pytest -v
```
詳見 [CONTRIBUTING.md](CONTRIBUTING.md)（完整 DLC SDK、EventBus 事件表與 UE5 串接合作方向）與 [DEVLOG.md](DEVLOG.md)。

---

## English Overview

### Vision: Autonomous Hong Kong Simulation Brain → Unreal Engine 5 Films & Games
**Agent World (v1.0)** is an open-source, modular 2D autonomous civilization simulator modeled after **real-world 2026 Hong Kong (Hong Kong Island + Victoria Harbour + Kowloon)**.

**Why we built it & where it is heading**:
- **Today (v1.0)**: A deterministic, zero-domain-logic Python simulation kernel (`kernel/`) powering **20 hot-swappable Hong Kong DLCs** (100 autonomous citizens, 28 real OpenStreetMap roads + cross-harbour tunnels, MTR / cross-harbour buses / trams / minibuses / Star Ferry, 3-color HK taxis, HK Ordinances & Police HKID checks, 999 Ambulance & Fire Services, live Hong Kong Observatory API & Typhoon T8 rules, Octopus / Senior JoyYou cards, HK\$43.1 minimum wage, HKEX Hang Seng Index trading through typhoons, PRH/HOS/Private/Subdivided Housing + CCL Property Index, 24-hour HK daily culture & 8 real landmarks including 20:00 A Symphony of Lights, Hospital Authority A&E waits & MPF policies, MiroFish swarm oracle, GTA-style NPC reactions, HK Daily News, and an **Organic Natural Creation Observatory** where citizens spontaneously write stories, film scripts, essays, visual zines, and procedural Cantopop melodies from their lived Hong Kong memories).
- **Future Goal — Unreal Engine 5 Integration (Films & Playable Games)**:
  1. **AI-Driven Cinematic Films / Virtual Production (UE5)**: Stream live citizen coordinates, actions, weather, lighting, and citizen-authored screenplays/music into Unreal Engine 5 to auto-direct and render living 3D Hong Kong short films & machinima.
  2. **Interactive 3D Open-World Game (UE5)**: Use Agent World's pure-kernel + DLC backend as the living AI simulation engine behind a playable 3D Hong Kong game.

### Roadmap
- [x] **Phase 1 (v1.0)**: Pure kernel + 20 real-HK DLCs + WebGL zero-drift 2D map + Organic Creative Works (with Web Audio music synth & voice reading) + World Persistence (Pause/Resume & Offline Catch-up) + Bilingual UI (`繁中 / EN`) + Drop-in DLC SDK & CI.
- [ ] **Phase 2 (Community Expansion)**: More real-world Hong Kong DLCs + real-time WebSocket entity/event streaming protocol + automated scene/camera director metadata.
- [ ] **Phase 3 (Unreal Engine 5 Bridge)**: UE5 Blueprint / C++ / Python connector mapping live WGS84 simulation state to 3D Hong Kong environments, MetaHumans, vehicles, weather, and cinematic film / playable game modes.

### Quickstart (Python 3.12+)
```bash
pip install -r requirements.txt
python -m uvicorn server.app:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000 and click **`🌐 EN`** in the top-left HUD bar to switch between English and Traditional Chinese live!

### Build & Validate a Drop-in DLC (Zero Core Edits)
```bash
python tools/dlc_cli.py list
python tools/dlc_cli.py new my_hk_dlc --name "My HK DLC" --author "YourName"
python tools/dlc_cli.py validate
pytest -v
```
Every DLC lives in its own folder under `packs/<id>/` (`manifest.json`, `defs/*.json`, `plugin.py`, and optional auto-loaded `web.js`). See [CONTRIBUTING.md](CONTRIBUTING.md) for the complete EventBus dictionary, `AgentWorldUI` SDK, and Unreal Engine 5 collaboration ideas!
