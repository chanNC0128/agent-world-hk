/**
 * Optional Drop-in Frontend Plugin for Agent World (`packs/<PACK_ID>/web.js`).
 * Automatically loaded by the browser when this DLC is enabled — ZERO edits to web/app.js needed!
 */
(function () {
  if (!window.AgentWorldUI) return;
  const PACK_ID = "my_sample_dlc";

  // 1. Register a bottom-dock Tool Drawer Tab
  window.AgentWorldUI.registerTab({
    id: PACK_ID,
    icon: "✨",
    label: "範例DLC",
    title: "✨ 範例 Drop-in DLC 控制台（零修改主程式自動載入）",
    render(state) {
      const ext = state.world_ext?.[PACK_ID];
      if (!ext) return "此 DLC 目前未啟用。";
      return `
        <div class="form-row">
          <span>累計事件：<strong>${ext.events_triggered || 0}</strong> 次</span>
          <button class="action-btn primary" onclick="window.AgentWorldUI.callPackAction('${PACK_ID}','trigger_custom_event',{note:'玩家手動觸發了社群 DLC 事件！'})">⚡ 觸發範例事件</button>
        </div>
        <div class="grid-cards">
          ${(ext.recent_logs || []).slice().reverse().map((l) => `
            <div class="sub-card">
              <strong>${l.id} · Day ${l.day} ${l.time}</strong>
              <small>${l.note}</small>
            </div>
          `).join("") || `<div style="font-size:11px;color:#94a3b8">尚未觸發事件，按上方按鈕試試！</div>`}
        </div>
      `;
    },
  });

  // 2. Register a Native WebGL Zero-Drift Map Layer (NEVER use HTML maplibregl.Marker!)
  window.AgentWorldUI.registerMapLayer({
    id: PACK_ID,
    iconId: `dlc-icon-${PACK_ID}`,
    iconSize: [16, 16],
    layerGroup: "landmarks",
    drawIcon(ctx, w, h) {
      ctx.fillStyle = "#ec4899";
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(w / 2, h / 2, w / 2 - 2, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    },
    getFeatures(state) {
      const spots = state.world_ext?.[PACK_ID]?.spots || [];
      return spots.map((s) => ({
        type: "Feature",
        properties: { name: s.name, note: s.note },
        geometry: { type: "Point", coordinates: [s.lng, s.lat] },
      }));
    },
    popupHtml(p) {
      return `<div style="color:#0f172a;font-size:12px"><strong>✨ ${p.name}</strong><br/>${p.note || ""}</div>`;
    },
  });
})();
