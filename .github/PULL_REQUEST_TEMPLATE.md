## 新增／改進內容說明
- DLC ID（如適用）：`packs/<your_dlc_id>/`
- 一句話介紹這個改動為真實香港模擬世界帶來了什麼：

## 類型
- [ ] 新增獨立 Drop-in DLC（`packs/<id>/`）
- [ ] 現有 DLC 功能擴充或資料豐富（`defs/*.json`）
- [ ] 前端體驗／視覺優化（`web/`）
- [ ] Bug 修復或文件更新

## 送出前自動檢查清單
- [ ] 未修改 `kernel/` 加入領域業務邏輯
- [ ] 所有私有函式／快取鍵皆以 `_` 開頭
- [ ] 前端未新增 HTML `maplibregl.Marker`（全部使用原生 WebGL 圖層）
- [ ] 已執行 `python tools/dlc_cli.py validate` 全數 PASS
- [ ] 已執行 `pytest -v` 全數 PASS
- [ ] 未提交本機執行期存檔（`data/world_save.json`、`data/works/` 等）
