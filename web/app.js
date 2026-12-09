/**
 * Agent World — Cities: Skylines 2D Command HUD
 * Integrates:
 *   1. Hong Kong Lands Dept 2D Vector Map + Custom PDF-to-HK-2D Map
 *   2. Cities: Skylines Road / Zone Drawing + RCI Demand + Treasury
 *   3. Transport Fever / Bus & Train Simulator Live Moving Vehicles
 *   4. GTA-style NPC Perception & Street Chatter
 *   5. AI Department Local LLM (Ollama / LM Studio / Grok API) Book Studio
 */

/**
 * Official Hong Kong Lands Department (地政總署) XYZ Basemap + Traditional Chinese Labels.
 * Verified standard XYZ raster tiles (zero ArcGIS vector style parsing issues):
 * Shows EVERY road, highway, building footprint, park, MTR station & Chinese label in Hong Kong!
 */
function buildHKLandsDeptStyle() {
  return {
    version: 8,
    name: "Hong Kong Lands Department 2D Basemap",
    sources: {
      "hk-basemap": {
        type: "raster",
        tiles: [
          "https://mapapi.hkmapservice.gov.hk/gs/api/v1.0.0/xyz/basemap/WGS84/{z}/{x}/{y}.png",
        ],
        tileSize: 256,
        maxzoom: 20,
        attribution: "Map from Lands Department",
      },
      "hk-labels-tc": {
        type: "raster",
        tiles: [
          "https://mapapi.hkmapservice.gov.hk/gs/api/v1.0.0/xyz/label/hk/tc/WGS84/{z}/{x}/{y}.png",
        ],
        tileSize: 256,
        maxzoom: 20,
      },
    },
    layers: [
      { id: "bg", type: "background", paint: { "background-color": "#aad3df" } },
      { id: "hk-basemap-layer", type: "raster", source: "hk-basemap" },
      { id: "hk-labels-tc-layer", type: "raster", source: "hk-labels-tc" },
    ],
  };
}

function buildHKImageryStyle() {
  return {
    version: 8,
    name: "Hong Kong Lands Department Imagery",
    sources: {
      "hk-imagery": {
        type: "raster",
        tiles: [
          "https://mapapi.hkmapservice.gov.hk/gs/api/v1.0.0/xyz/imagery/WGS84/{z}/{x}/{y}.png",
        ],
        tileSize: 256,
        maxzoom: 19,
      },
      "hk-labels-tc": {
        type: "raster",
        tiles: [
          "https://mapapi.hkmapservice.gov.hk/gs/api/v1.0.0/xyz/label/hk/tc/WGS84/{z}/{x}/{y}.png",
        ],
        tileSize: 256,
        maxzoom: 20,
      },
    },
    layers: [
      { id: "hk-imagery-layer", type: "raster", source: "hk-imagery" },
      { id: "hk-labels-tc-layer", type: "raster", source: "hk-labels-tc" },
    ],
  };
}

function buildOSMStyle() {
  return {
    version: 8,
    name: "OpenStreetMap Standard",
    sources: {
      osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        maxzoom: 19,
      },
    },
    layers: [{ id: "osm-layer", type: "raster", source: "osm" }],
  };
}

const HK_CENTER = [114.1685, 22.2925]; // Victoria Harbour: HK Island + Kowloon together!

let map;
let currentMode = "hk";
let customGeoJSON = null;
let lastState = null;
let activeTab = null;
let drawerHovered = false;
let currentModalWork = null;

// Drop-in DLC Frontend Plugin Registry (packs/<id>/web.js registers tabs, WebGL layers & feed items!)
const customTabs = {};
const customMapLayers = [];
const customFeedProviders = [];
const boundCustomLayerIds = new Set();
const loadedPackScripts = new Set();

// Interactive map placement tool: null | { type: "road", roadType, startPoint } | { type: "zone", kind }
let mapTool = null;

// Info View visibility toggles
const visibleLayers = { roads: true, zones: true, transit: true, police: true, landmarks: true, agents: true };

let activePopup = null;

function createCanvasIcon(w, h, drawFn) {
  const scale = 2; // 2x Retina crisp icons
  const c = document.createElement("canvas");
  c.width = w * scale;
  c.height = h * scale;
  const ctx = c.getContext("2d");
  ctx.scale(scale, scale);
  drawFn(ctx, w, h);
  return { width: c.width, height: c.height, data: ctx.getImageData(0, 0, c.width, c.height).data };
}

function registerMapIcons() {
  const add = (id, w, h, fn) => {
    if (map.hasImage(id)) map.removeImage(id);
    map.addImage(id, createCanvasIcon(w, h, fn), { pixelRatio: 2 });
  };

  // Three-color HK Taxis: Rectangle + centered horizontal white stripe
  const drawTaxi = (bg, border = "#ffffff") => (ctx, w, h) => {
    ctx.fillStyle = bg;
    ctx.strokeStyle = border;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.roundRect(1, 1, w - 2, h - 2, 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(4, h / 2 - 1.5, w - 8, 3);
  };
  add("taxi-green", 22, 11, drawTaxi("#16a34a"));
  add("taxi-red", 22, 11, drawTaxi("#dc2626"));
  add("taxi-black", 22, 11, drawTaxi("#111827"));
  add("taxi-black-busy", 22, 11, drawTaxi("#111827", "#38bdf8"));

  // MTR Train (blue capsule), Bus (amber rect), Tram (emerald rect)
  add("veh-train", 26, 9, (ctx, w, h) => {
    ctx.fillStyle = "#0075c2";
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.roundRect(1, 1, w - 2, h - 2, 4);
    ctx.fill();
    ctx.stroke();
  });
  add("veh-bus", 20, 10, (ctx, w, h) => {
    ctx.fillStyle = "#f59e0b";
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.roundRect(1, 1, w - 2, h - 2, 2);
    ctx.fill();
    ctx.stroke();
  });
  add("veh-tram", 18, 9, (ctx, w, h) => {
    ctx.fillStyle = "#059669";
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.roundRect(1, 1, w - 2, h - 2, 2);
    ctx.fill();
    ctx.stroke();
  });
  // Hong Kong Green Minibus: iconic cream-yellow body + green roof stripe
  add("veh-minibus", 18, 9, (ctx, w, h) => {
    ctx.fillStyle = "#fef08a";
    ctx.strokeStyle = "#15803d";
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.roundRect(1, 1, w - 2, h - 2, 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#16a34a";
    ctx.fillRect(3, 1.5, w - 6, 3);
  });
  // Star Ferry: classic double-ended white & deep-green harbour ferry diamond/hull
  add("veh-ferry", 26, 12, (ctx, w, h) => {
    ctx.fillStyle = "#ffffff";
    ctx.strokeStyle = "#065f46";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(1, h / 2);
    ctx.lineTo(6, 1);
    ctx.lineTo(w - 6, 1);
    ctx.lineTo(w - 1, h / 2);
    ctx.lineTo(w - 6, h - 1);
    ctx.lineTo(6, h - 1);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#047857";
    ctx.fillRect(6, h / 2 - 2, w - 12, 4);
  });
  // HKFSD Ambulance (white + yellow/red stripe) & Fire Truck (bright red + white stripe)
  add("emg-ambulance", 18, 9, (ctx, w, h) => {
    ctx.fillStyle = "#ffffff";
    ctx.strokeStyle = "#f59e0b";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.roundRect(1, 1, w - 2, h - 2, 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#ef4444";
    ctx.fillRect(5, h / 2 - 1.5, w - 10, 3);
  });
  add("emg-fire", 20, 10, (ctx, w, h) => {
    ctx.fillStyle = "#dc2626";
    ctx.strokeStyle = "#fde047";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.roundRect(1, 1, w - 2, h - 2, 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(4, h / 2 - 1.5, w - 8, 3);
  });

  // Compact non-obstructive Police Car (white body + blue/red micro lightbar)
  const drawPolice = (border) => (ctx, w, h) => {
    ctx.fillStyle = "#ffffff";
    ctx.strokeStyle = border;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.roundRect(1, 1, w - 2, h - 2, 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#2563eb";
    ctx.fillRect(3, h / 2 - 1.5, 4.5, 3);
    ctx.fillStyle = "#ef4444";
    ctx.fillRect(8.5, h / 2 - 1.5, 4.5, 3);
  };
  add("police-patrol", 16, 9, drawPolice("#1d4ed8"));
  add("police-responding", 16, 9, drawPolice("#ef4444"));

  // Real HK Cultural Landmarks (purple-gold diamond) & Housing Estates (teal-amber house)
  add("lm-culture", 18, 18, (ctx, w, h) => {
    ctx.fillStyle = "#7c3aed";
    ctx.strokeStyle = "#fde047";
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.moveTo(w / 2, 1.5);
    ctx.lineTo(w - 1.5, h / 2);
    ctx.lineTo(w / 2, h - 1.5);
    ctx.lineTo(1.5, h / 2);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.arc(w / 2, h / 2, 2.5, 0, Math.PI * 2);
    ctx.fill();
  });
  add("lm-estate", 16, 16, (ctx, w, h) => {
    ctx.fillStyle = "#0f766e";
    ctx.strokeStyle = "#5eead4";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.roundRect(2, 4, w - 4, h - 6, 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#fde68a";
    ctx.fillRect(5, 6.5, 2.2, 2.2);
    ctx.fillRect(8.8, 6.5, 2.2, 2.2);
    ctx.fillRect(5, 10, 2.2, 2.2);
    ctx.fillRect(8.8, 10, 2.2, 2.2);
  });
}

let phoneOpen = false;
let phoneOwnerId = "AG-001";
let phoneApp = "calendar"; // calendar | contacts | black_taxi
let lastPhoneSignature = "";
let phoneOwnerPopulatedCount = 0;

let dossierOpen = false;
let dossierAgentId = "AG-001";

const ROLE_COLOR = { student: "#a855f7", worker: "#2563eb", creator: "#ec4899", commuter: "#0ea5e9", citizen: "#10b981" };
const ZONE_COLOR = {
  residential: "#22c55e",
  commercial: "#3b82f6",
  industrial_tech: "#f59e0b",
  entertainment: "#ec4899",
  park: "#15803d",
};

async function api(path, method = "GET", body = null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return res.json();
}

function initMap() {
  map = new maplibregl.Map({
    container: "map",
    style: buildHKLandsDeptStyle(),
    center: HK_CENTER,
    zoom: 13.4,
    attributionControl: false,
  });
  map.addControl(new maplibregl.NavigationControl(), "bottom-right");

  map.on("style.load", () => {
    registerMapIcons();
    ensureOverlaySources();
    if (lastState) {
      renderGeoOverlays(lastState);
      renderLandmarks(lastState);
      renderCustomMapLayers(lastState);
      renderVehicles(lastState);
      renderTaxis(lastState);
      renderPolice(lastState);
      renderEmergency(lastState);
      renderAgentsAndDistricts(lastState);
      applyLayerVisibility();
    }
  });

  // Native WebGL click popups (zero DOM marker drift!)
  const bindPopupLayer = (layerId, htmlBuilder) => {
    map.on("mouseenter", layerId, () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", layerId, () => { map.getCanvas().style.cursor = ""; });
    map.on("click", layerId, (e) => {
      if (mapTool) return;
      const feat = e.features?.[0];
      if (!feat) return;
      const coords = feat.geometry.coordinates.slice();
      if (activePopup) activePopup.remove();
      activePopup = new maplibregl.Popup({ offset: 10 })
        .setLngLat(coords)
        .setHTML(htmlBuilder(feat.properties))
        .addTo(map);
    });
  };

  bindPopupLayer("aw-agents-layer", (p) => {
    const a = lastState?.agents?.find((x) => x.id === p.id);
    if (!a) return p.name || "";
    const gta = a.ext?.npc_gta_ai || {};
    const eco = a.ext?.economy_basic;
    const hsg = a.ext?.hk_housing;
    const nc = a.ext?.natural_creation;
    const stageLabels = { dormant: "日常生活中", sparked: "🌱 靈感萌芽", incubating: "📝 取材醞釀", drafting: "✍️ 自然動筆中", published: "🎉 已發表自然作品" };
    return `
      <div style="color:#0f172a;font-size:12px;line-height:1.45;min-width:215px">
        <strong>${a.name}</strong> (${a.ext?.citizen_identity?.public_hkid?.occupation || a.role})<br/>
        身份證：<code>${a.ext?.citizen_identity?.public_hkid?.hkid || "--"}</code> · ${a.ext?.citizen_identity?.public_hkid?.age || "--"}歲<br/>
        ${hsg ? `居所：<b>${hsg.estate_name}</b> (${hsg.sqft}呎 · ${hsg.tier_label})<br/>` : ""}
        行動：<b>${a.action}</b> · 靈感：<b>${gta.inspiration ?? 20}</b> · ${eco ? eco.ac + " AC" : "--"}<br/>
        ${nc ? `創作狀態：<b>${stageLabels[nc.stage] || nc.stage}</b>${nc.progress > 0 ? ` (${Math.round(nc.progress)}%)` : ""}<br/>` : ""}
        ${gta.last_chatter ? `<div style="margin:4px 0;padding:4px;background:#f1f5f9;border-radius:4px">💬「${gta.last_chatter}」</div>` : ""}
        <div style="display:flex;gap:4px;margin-top:5px;flex-wrap:wrap">
          <button onclick="window.openDossierForAgent('${a.id}')" style="padding:4px 7px;background:#0284c7;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:11px">🪪 身份/關係圖</button>
          <button onclick="window.openPhoneForAgent('${a.id}')" style="padding:4px 7px;background:#0f766e;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:11px">📱 手機</button>
          <button onclick="window.triggerBookForAgent('${a.id}')" style="padding:4px 7px;background:#2563eb;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:11px">📖 寫書</button>
        </div>
      </div>
    `;
  });

  bindPopupLayer("aw-landmarks-layer", (p) => {
    if (p.kind === "culture") {
      const lm = lastState?.world_ext?.hk_daily_culture?.landmarks?.find((x) => x.id === p.id);
      if (!lm) return p.name || "";
      return `
        <div style="color:#0f172a;font-size:12px;line-height:1.45;max-width:240px">
          <strong>🏛️ ${lm.name}</strong><br/>
          類型：香港文化地標 (${lm.category}) · 累計到訪：<b>${lm.visits_total}</b> 人次<br/>
          <div style="margin-top:4px;color:#334155">${lm.experience}</div>
        </div>
      `;
    }
    const est = lastState?.world_ext?.hk_housing?.estates?.find((x) => x.id === p.id);
    if (!est) return p.name || "";
    return `
      <div style="color:#0f172a;font-size:12px;line-height:1.45;max-width:240px">
        <strong>🏘️ ${est.name}</strong><br/>
        類型：<b>${est.tier_label}</b> · 平均 <b>${est.avg_sqft} 呎</b> · 月租/供款約 <b>HK$${est.monthly_hkd.toLocaleString()}</b><br/>
        <div style="margin-top:4px;color:#334155">${est.atmosphere}</div>
      </div>
    `;
  });

  bindPopupLayer("aw-taxis-layer", (p) => {
    const t = lastState?.world_ext?.hk_taxi?.taxis?.find((x) => x.id === p.id);
    if (!t) return "";
    const typeDesc = { green: "新界的士（指定區域接客）", red: "市區紅的（全地圖接客）", black: "網約黑的（路邊隨機 + 手機 App 叫車）" };
    const statusMap = { cruising: "空車巡遊中", dispatched: "📱 趕往接載 App 乘客", carrying: "載客行駛中" };
    return `
      <div style="color:#0f172a;font-size:12px;line-height:1.45">
        <strong>${t.label}</strong><br/>
        類型：${typeDesc[t.taxi_type] || t.taxi_type}<br/>
        狀態：<b>${statusMap[t.status] || t.status}</b>${t.passenger_name ? `（乘客：${t.passenger_name}）` : ""}<br/>
        起錶車資：${t.fare_base_ac} AC · 累計接單：${t.trips_completed} 次
      </div>
    `;
  });

  bindPopupLayer("aw-vehicles-layer", (p) => {
    const v = lastState?.world_ext?.transport_sim?.vehicles?.find((x) => x.id === p.id);
    if (!v) return "";
    const statusLabel =
      v.status === "suspended_t8" ? "🌀 八號風球停駛" :
      v.status === "waiting_red_light" ? "🔴 等紅燈" :
      `🟢 ${v.speed_kmh || 40} km/h`;
    return `
      <div style="color:#0f172a;font-size:12px;line-height:1.45">
        <strong>${v.line_name}</strong> (${v.id})<br/>
        狀態：<b>${statusLabel}</b><br/>
        載客：<b>${v.passengers} / ${v.capacity}</b> (${Math.round((v.passengers / v.capacity) * 100)}%)<br/>
        下一站：${v.next_stop}
      </div>
    `;
  });

  bindPopupLayer("aw-police-layer", (p) => {
    const u = lastState?.world_ext?.hk_police?.units?.find((x) => x.id === p.id);
    if (!u) return "";
    const statusTxt = u.status === "responding" ? "🚨 趕赴違例現場" : "巡邏中";
    return `
      <div style="color:#0f172a;font-size:12px;line-height:1.45">
        <strong>🚓 ${u.callsign}</strong><br/>
        狀態：<b>${statusTxt}</b><br/>
        累計開立罰單：${u.tickets_issued} 張 · 查證次數：${u.id_checks_done || 0} 次
      </div>
    `;
  });

  bindPopupLayer("aw-emergency-layer", (p) => {
    const u = lastState?.world_ext?.hk_emergency?.units?.find((x) => x.id === p.id);
    if (!u) return "";
    const icon = u.kind === "fire_truck" ? "🚒" : "🚑";
    return `
      <div style="color:#0f172a;font-size:12px;line-height:1.45">
        <strong>${icon} ${u.callsign}</strong><br/>
        狀態：<b>${u.status === "responding" ? "🚨 999 緊急出勤中" : "駐守待命"}</b><br/>
        ${u.active_call ? `任務：${u.active_call.title} (${u.active_call.location_name})<br/>` : ""}
        累計救援：${u.rescues_done} 次
      </div>
    `;
  });

  map.on("click", async (e) => {
    if (!mapTool) return;
    const { lng, lat } = e.lngLat;

    if (mapTool.type === "zone") {
      await api("/api/city/zone", "POST", {
        kind: mapTool.kind,
        name: `${mapTool.label} (${lng.toFixed(3)}, ${lat.toFixed(3)})`,
        lng,
        lat,
      });
      await refreshState();
      return;
    }

    if (mapTool.type === "road") {
      if (!mapTool.startPoint) {
        mapTool.startPoint = [lng, lat];
        setToolBanner(`🛣️ 起點已定！請點擊第二個點完成「${mapTool.label}」鋪設`);
      } else {
        await api("/api/city/road", "POST", {
          name: `${mapTool.label}`,
          road_type: mapTool.roadType,
          points: [mapTool.startPoint, [lng, lat]],
        });
        mapTool.startPoint = null;
        setToolBanner(`✅ 道路已建成！可繼續點擊新起點，或按取消退出`);
        await refreshState();
      }
    }
  });
}

function ensureOverlaySources() {
  if (!map.hasImage("taxi-green")) registerMapIcons();
  if (!map.getSource("aw-roads")) {
    map.addSource("aw-roads", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({
      id: "aw-roads-casing",
      type: "line",
      source: "aw-roads",
      paint: { "line-color": "#0f172a", "line-width": 7, "line-opacity": 0.65 },
    });
    map.addLayer({
      id: "aw-roads-line",
      type: "line",
      source: "aw-roads",
      paint: { "line-color": "#fbbf24", "line-width": 4, "line-opacity": 0.9 },
    });
  }

  if (!map.getSource("aw-transit")) {
    map.addSource("aw-transit", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({
      id: "aw-transit-line",
      type: "line",
      source: "aw-transit",
      paint: {
        "line-color": ["get", "color"],
        "line-width": 3.5,
        "line-dasharray": [2, 1.5],
        "line-opacity": 0.9,
      },
    });
  }

  if (!map.getSource("aw-zones")) {
    map.addSource("aw-zones", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({
      id: "aw-zones-circle",
      type: "circle",
      source: "aw-zones",
      paint: {
        // Real ground-proportional radius scaling smoothly with zoom
        "circle-radius": ["interpolate", ["exponential", 2], ["zoom"], 12, 8, 15, 36, 18, 160],
        "circle-color": ["get", "color"],
        "circle-opacity": 0.22,
        "circle-stroke-color": ["get", "color"],
        "circle-stroke-width": 1.8,
      },
    });
  }

  // Native WebGL Entity Layers (100% locked to exact WGS84 coordinates at all zoom levels!)
  if (!map.getSource("aw-landmarks")) {
    map.addSource("aw-landmarks", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({
      id: "aw-landmarks-layer",
      type: "symbol",
      source: "aw-landmarks",
      layout: {
        "icon-image": ["get", "icon"],
        "icon-allow-overlap": true,
        "icon-ignore-placement": true,
      },
    });
  }

  if (!map.getSource("aw-agents")) {
    map.addSource("aw-agents", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({
      id: "aw-agents-layer",
      type: "circle",
      source: "aw-agents",
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 12, 3.2, 15, 5, 18, 7],
        "circle-color": ["get", "color"],
        "circle-stroke-color": "#ffffff",
        "circle-stroke-width": 1.5,
      },
    });
  }

  if (!map.getSource("aw-vehicles")) {
    map.addSource("aw-vehicles", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({
      id: "aw-vehicles-layer",
      type: "symbol",
      source: "aw-vehicles",
      layout: {
        "icon-image": ["get", "icon"],
        "icon-rotate": ["get", "bearing"],
        "icon-rotation-alignment": "map",
        "icon-pitch-alignment": "map",
        "icon-allow-overlap": true,
        "icon-ignore-placement": true,
      },
    });
  }

  if (!map.getSource("aw-taxis")) {
    map.addSource("aw-taxis", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({
      id: "aw-taxis-layer",
      type: "symbol",
      source: "aw-taxis",
      layout: {
        "icon-image": ["get", "icon"],
        "icon-rotate": ["get", "bearing"],
        "icon-rotation-alignment": "map",
        "icon-pitch-alignment": "map",
        "icon-allow-overlap": true,
        "icon-ignore-placement": true,
      },
    });
  }

  if (!map.getSource("aw-police")) {
    map.addSource("aw-police", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({
      id: "aw-police-layer",
      type: "symbol",
      source: "aw-police",
      layout: {
        "icon-image": ["get", "icon"],
        "icon-rotate": ["get", "bearing"],
        "icon-rotation-alignment": "map",
        "icon-pitch-alignment": "map",
        "icon-allow-overlap": true,
        "icon-ignore-placement": true,
      },
    });
  }

  if (!map.getSource("aw-emergency")) {
    map.addSource("aw-emergency", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({
      id: "aw-emergency-layer",
      type: "symbol",
      source: "aw-emergency",
      layout: {
        "icon-image": ["get", "icon"],
        "icon-rotate": ["get", "bearing"],
        "icon-rotation-alignment": "map",
        "icon-pitch-alignment": "map",
        "icon-allow-overlap": true,
        "icon-ignore-placement": true,
      },
    });
  }

  for (const ldef of customMapLayers) {
    const srcId = `aw-dlc-src-${ldef.id}`;
    const layerId = `aw-dlc-layer-${ldef.id}`;
    if (ldef.iconId && ldef.drawIcon && !map.hasImage(ldef.iconId)) {
      const [w, h] = ldef.iconSize || [18, 18];
      map.addImage(ldef.iconId, createCanvasIcon(w, h, ldef.drawIcon), { pixelRatio: 2 });
    }
    if (!map.getSource(srcId)) {
      map.addSource(srcId, { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({
        id: layerId,
        type: "symbol",
        source: srcId,
        layout: {
          "icon-image": ldef.iconId || "lm-culture",
          "icon-rotate": ["coalesce", ["get", "bearing"], 0],
          "icon-rotation-alignment": "map",
          "icon-pitch-alignment": "map",
          "icon-allow-overlap": true,
          "icon-ignore-placement": true,
        },
      });
    }
    if (ldef.popupHtml && !boundCustomLayerIds.has(layerId)) {
      boundCustomLayerIds.add(layerId);
      map.on("mouseenter", layerId, () => { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", layerId, () => { map.getCanvas().style.cursor = ""; });
      map.on("click", layerId, (e) => {
        if (mapTool) return;
        const feat = e.features?.[0];
        if (!feat) return;
        const html = ldef.popupHtml(feat.properties || {}, lastState);
        if (!html) return;
        if (activePopup) activePopup.remove();
        activePopup = new maplibregl.Popup({ offset: 10 })
          .setLngLat(feat.geometry.coordinates.slice())
          .setHTML(html)
          .addTo(map);
      });
    }
  }

  applyLayerVisibility();
}

function applyLayerVisibility() {
  const vis = (b) => (b ? "visible" : "none");
  const setVis = (id, b) => { if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", vis(b)); };
  setVis("aw-roads-casing", visibleLayers.roads);
  setVis("aw-roads-line", visibleLayers.roads);
  setVis("aw-zones-circle", visibleLayers.zones);
  setVis("aw-transit-line", visibleLayers.transit);
  setVis("aw-vehicles-layer", visibleLayers.transit);
  setVis("aw-taxis-layer", visibleLayers.transit);
  setVis("aw-police-layer", visibleLayers.police);
  setVis("aw-emergency-layer", visibleLayers.police);
  setVis("aw-landmarks-layer", visibleLayers.landmarks);
  setVis("aw-agents-layer", visibleLayers.agents);
  for (const ldef of customMapLayers) {
    const grp = ldef.layerGroup || "landmarks";
    setVis(`aw-dlc-layer-${ldef.id}`, visibleLayers[grp] !== false);
  }
}

function renderCustomMapLayers(state) {
  if (!map || !map.isStyleLoaded()) return;
  for (const ldef of customMapLayers) {
    const src = map.getSource(`aw-dlc-src-${ldef.id}`);
    if (!src || !ldef.getFeatures) continue;
    try {
      const features = ldef.getFeatures(state) || [];
      src.setData({ type: "FeatureCollection", features });
    } catch (err) {
      console.warn(`[AgentWorldUI] layer ${ldef.id} render error:`, err);
    }
  }
}

function renderGeoOverlays(state) {
  if (!map.isStyleLoaded()) return;
  ensureOverlaySources();

  const zoning = state.world_ext?.zoning_city;
  const realRoads = state.world_ext?.core_life?.road_edges_geom || [];
  const customRoads = zoning?.roads || [];
  map.getSource("aw-roads")?.setData({
    type: "FeatureCollection",
    features: [
      ...realRoads.map((r) => ({
        type: "Feature",
        properties: { name: r.name, road_type: "real_hk" },
        geometry: { type: "LineString", coordinates: r.points },
      })),
      ...customRoads.map((r) => ({
        type: "Feature",
        properties: { name: r.name, road_type: r.road_type },
        geometry: { type: "LineString", coordinates: r.points },
      })),
    ],
  });
  if (zoning) {
    map.getSource("aw-zones")?.setData({
      type: "FeatureCollection",
      features: (zoning.zones || []).map((z) => ({
        type: "Feature",
        properties: { name: z.name, kind: z.kind, color: ZONE_COLOR[z.kind] || "#38bdf8" },
        geometry: { type: "Point", coordinates: [z.lng, z.lat] },
      })),
    });
  }

  const transport = state.world_ext?.transport_sim;
  if (transport) {
    map.getSource("aw-transit")?.setData({
      type: "FeatureCollection",
      features: (transport.lines || []).map((ln) => ({
        type: "Feature",
        properties: { name: ln.name, color: ln.color },
        geometry: { type: "LineString", coordinates: ln.coords },
      })),
    });
  }
}

function renderVehicles(state) {
  if (!map.getSource("aw-vehicles")) return;
  const vehicles = state.world_ext?.transport_sim?.vehicles || [];
  const iconMap = { train: "veh-train", bus: "veh-bus", tram: "veh-tram", minibus: "veh-minibus", ferry: "veh-ferry" };
  map.getSource("aw-vehicles").setData({
    type: "FeatureCollection",
    features: vehicles.map((v) => ({
      type: "Feature",
      properties: { id: v.id, icon: iconMap[v.mode] || "veh-bus", bearing: v.bearing || 0 },
      geometry: { type: "Point", coordinates: [v.lng, v.lat] },
    })),
  });
}

function renderTaxis(state) {
  if (!map.getSource("aw-taxis")) return;
  const taxis = state.world_ext?.hk_taxi?.taxis || [];
  map.getSource("aw-taxis").setData({
    type: "FeatureCollection",
    features: taxis.map((t) => ({
      type: "Feature",
      properties: {
        id: t.id,
        icon: t.taxi_type === "black" && t.status !== "cruising" ? "taxi-black-busy" : `taxi-${t.taxi_type}`,
        bearing: t.bearing || 0,
      },
      geometry: { type: "Point", coordinates: [t.lng, t.lat] },
    })),
  });
}

function renderPolice(state) {
  if (!map.getSource("aw-police")) return;
  const units = state.world_ext?.hk_police?.units || [];
  map.getSource("aw-police").setData({
    type: "FeatureCollection",
    features: units.map((u) => ({
      type: "Feature",
      properties: {
        id: u.id,
        icon: u.status === "responding" ? "police-responding" : "police-patrol",
        bearing: u.bearing || 0,
      },
      geometry: { type: "Point", coordinates: [u.lng, u.lat] },
    })),
  });
}

function renderEmergency(state) {
  if (!map.getSource("aw-emergency")) return;
  const units = state.world_ext?.hk_emergency?.units || [];
  map.getSource("aw-emergency").setData({
    type: "FeatureCollection",
    features: units.map((u) => ({
      type: "Feature",
      properties: {
        id: u.id,
        icon: u.kind === "fire_truck" ? "emg-fire" : "emg-ambulance",
        bearing: u.bearing || 0,
      },
      geometry: { type: "Point", coordinates: [u.lng, u.lat] },
    })),
  });
}

function renderLandmarks(state) {
  if (!map.getSource("aw-landmarks")) return;
  const lms = state.world_ext?.hk_daily_culture?.landmarks || [];
  const ests = state.world_ext?.hk_housing?.estates || [];
  map.getSource("aw-landmarks").setData({
    type: "FeatureCollection",
    features: [
      ...ests.map((e) => ({
        type: "Feature",
        properties: { id: e.id, name: e.name, kind: "estate", icon: "lm-estate" },
        geometry: { type: "Point", coordinates: [e.lng, e.lat] },
      })),
      ...lms.map((l) => ({
        type: "Feature",
        properties: { id: l.id, name: l.name, kind: "culture", icon: "lm-culture" },
        geometry: { type: "Point", coordinates: [l.lng, l.lat] },
      })),
    ],
  });
}

function renderAgentsAndDistricts(state) {
  if (!map.getSource("aw-agents")) return;
  const agents = state.agents || [];
  map.getSource("aw-agents").setData({
    type: "FeatureCollection",
    features: agents.map((a) => ({
      type: "Feature",
      properties: {
        id: a.id,
        name: a.name,
        color: ROLE_COLOR[a.role] || "#10b981",
      },
      geometry: { type: "Point", coordinates: [a.lng, a.lat] },
    })),
  });
}

const tr = (key) => (window.AWI18n ? window.AWI18n.t(key) : key);

function renderDockAndFeed(state) {
  const c = state.clock;
  const policyTxt = state.time_policy === "continue_offline" ? tr("policyClockContinue") : tr("policyClockPause");
  const saveTxt = state.last_saved_at ? ` · ${tr("savedPrefix")} ${state.last_saved_at.slice(11, 16)}` : "";
  document.getElementById("clockBox").textContent =
    `Day ${c.day} · ${c.weekday} ${c.time} · ${policyTxt}${saveTxt}`;

  document.getElementById("btnPause")?.classList.toggle("active", !state.running);
  document.getElementById("btnSpeed1")?.classList.toggle("active", state.running && state.interval_sec >= 0.7);
  document.getElementById("btnSpeed2")?.classList.toggle("active", state.running && state.interval_sec < 0.7);

  const policyBtn = document.getElementById("btnTimePolicy");
  if (policyBtn) {
    const isContinue = state.time_policy === "continue_offline";
    policyBtn.classList.toggle("continue", isContinue);
    policyBtn.textContent = isContinue ? tr("policyContinue") : tr("policyPause");
  }

  const z = state.world_ext?.zoning_city;
  if (z) {
    document.getElementById("barR").style.height = `${z.rci_demand.residential}%`;
    document.getElementById("barC").style.height = `${z.rci_demand.commercial}%`;
    document.getElementById("barI").style.height = `${z.rci_demand.industrial_tech}%`;
    document.getElementById("kpiTreasury").textContent = `${(z.treasury_ac / 1000).toFixed(1)}k AC`;
    document.getElementById("kpiHappy").textContent = `${z.happiness}%`;
    document.getElementById("kpiTraffic").textContent = `${z.traffic_flow}%`;
  }
  document.getElementById("kpiPop").textContent = `${state.agents.length}`;

  const feedEl = document.getElementById("chatterFeed");
  const chatter = state.world_ext?.npc_gta_ai?.chatter_feed || [];
  const books = state.world_ext?.ai_department?.llm_books || [];
  const tickets = state.world_ext?.hk_police?.recent_tickets || [];
  const mfEvents = state.world_ext?.mirofish_oracle?.triggered_events || [];
  const nc = state.world_ext?.natural_creation;
  const natWorks = nc?.works || [];
  const natReviews = nc?.recent_reviews || [];
  const hkCulture = state.world_ext?.hk_daily_culture;
  const hkMoments = hkCulture?.recent_moments || [];
  const weather = state.world_ext?.hk_weather;

  const phaseEl = document.getElementById("hkPhaseBadge");
  if (phaseEl && hkCulture?.current_phase) {
    phaseEl.textContent = window.AWI18n ? window.AWI18n.phaseLabel(hkCulture.current_phase) : hkCulture.current_phase.label;
  }
  const tabNatBtn = document.getElementById("btnTabNaturalWorks");
  if (tabNatBtn) {
    tabNatBtn.classList.toggle("has-milestone", Boolean(nc?.first_natural_work));
  }

  if (weather) {
    const wSel = document.getElementById("weatherSelect");
    if (wSel && document.activeElement !== wSel && wSel.value !== weather.code) {
      wSel.value = weather.code;
    }
  }
  const items = [];
  if (state.offline_summary && state.offline_summary.catchup_ticks > 0) {
    const os = state.offline_summary;
    items.push(
      `<div class="feed-item" style="border-left-color:#2dd4bf">⏱️ <b>離線自動續跑完成</b>：離線 ${Math.round(os.elapsed_sec)} 秒期間自動推進 ${os.catchup_ticks} 步${os.new_natural_works ? `，誕生 ${os.new_natural_works} 份自然作品！` : "。"}</div>`
    );
  }
  for (const w of natWorks.slice(-2).reverse()) {
    items.push(
      `<div class="feed-item book" style="cursor:pointer;border-left-color:#c084fc" onclick="window.openWorkModal('${w.id}')">🎉 <b>${w.is_first ? "【全城第一份自然作品】" : "自然作品誕生"}</b> ${w.author_name} 寫成 ${w.form_icon}《${w.title}》<br/><small style="color:#e9d5ff">Day ${w.day} ${w.time} @ ${w.district} · 點擊閱讀原稿與溯源</small></div>`
    );
  }
  for (const rv of natReviews.slice(-1).reverse()) {
    items.push(`<div class="feed-item" style="border-left-color:#f59e0b">💬 <b>${rv.reader_name}</b> 評《${rv.work_title}》：「${rv.comment}」</div>`);
  }
  for (const mom of hkMoments.slice(-2).reverse()) {
    items.push(`<div class="feed-item" style="border-left-color:#14b8a6">🇭🇰 <b>${mom.title}</b><br/><small style="color:#cbd5e1">${mom.time} · ${mom.participant_names.slice(0, 3).join("、")}等市民親歷</small></div>`);
  }
  for (const mf of mfEvents.slice(-2).reverse()) {
    items.push(`<div class="feed-item" style="border-left-color:#a855f7">🐟 <b>MiroFish 事件觸發 (${Math.round(mf.probability * 100)}%)</b>：${mf.title}<br/><small style="color:#cbd5e1">${mf.impact}</small></div>`);
  }
  for (const b of books.slice(-1).reverse()) {
    items.push(`<div class="feed-item book">📖 <b>${b.author_name}</b> 出版《${b.title}》（${b.used_llm ? "本地 LLM" : "記憶草稿"}）</div>`);
  }
  for (const t of tickets.slice(-2).reverse()) {
    items.push(`<div class="feed-item" style="border-left-color:#3b82f6">🚓 <b>${t.officer}</b> 對 <b>${t.target}</b> 開罰單 ${t.fine_ac} AC（${t.law}）</div>`);
  }
  for (const fn of customFeedProviders) {
    try {
      const extra = fn(state);
      if (Array.isArray(extra)) items.push(...extra);
    } catch (err) {
      console.warn("[AgentWorldUI] feed provider error:", err);
    }
  }
  for (const ch of chatter.slice(-4).reverse()) {
    items.push(`<div class="feed-item gta">🎭 <b>${ch.agent_name}</b> [${ch.reaction}]：「${ch.line}」<br/><small style="color:#94a3b8">${ch.time} · ${ch.incident}</small></div>`);
  }
  if (!items.length) {
    items.push(`<div class="feed-item">${tr("feedEmpty")}</div>`);
  }
  feedEl.innerHTML = items.join("");
}

function setToolBanner(text) {
  const b = document.getElementById("toolBanner");
  if (!text) { b.classList.add("hidden"); return; }
  document.getElementById("toolBannerText").textContent = text;
  b.classList.remove("hidden");
}

function cancelMapTool() {
  mapTool = null;
  setToolBanner(null);
}

function openDrawer(tab) {
  if (activeTab === tab) { closeDrawer(); return; }
  activeTab = tab;
  document.querySelectorAll(".tool-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.getElementById("toolDrawer").classList.remove("hidden");
  renderDrawerContent();
}

function closeDrawer() {
  activeTab = null;
  document.querySelectorAll(".tool-tab").forEach((b) => b.classList.remove("active"));
  document.getElementById("toolDrawer").classList.add("hidden");
}

function renderDrawerContent() {
  if (!activeTab || !lastState) return;
  const titleEl = document.getElementById("drawerTitle");
  const bodyEl = document.getElementById("drawerBody");

  if (activeTab === "roads") {
    titleEl.textContent = tr("drawerRoadsTitle");
    const roads = lastState.world_ext?.zoning_city?.roads || [];
    bodyEl.innerHTML = `
      <div class="form-row">
        <button class="action-btn primary" onclick="window.startRoadTool('arterial','Arterial')">${tr("btnBuildArterial")}</button>
        <button class="action-btn" onclick="window.startRoadTool('avenue','Avenue')">${tr("btnBuildAvenue")}</button>
        <button class="action-btn" onclick="window.startRoadTool('street','Street')">${tr("btnBuildStreet")}</button>
      </div>
      <div class="grid-cards">
        ${roads.map((r) => `<div class="sub-card"><strong>${r.name}</strong><small>${r.road_type} · ${r.points.length} pts</small></div>`).join("")}
      </div>
    `;
  } else if (activeTab === "zoning") {
    titleEl.textContent = tr("drawerZoningTitle");
    const zones = lastState.world_ext?.zoning_city?.zones || [];
    bodyEl.innerHTML = `
      <div class="form-row">
        <button class="action-btn" style="border-color:#22c55e" onclick="window.startZoneTool('residential','Residential')">${tr("btnZoneR")}</button>
        <button class="action-btn" style="border-color:#3b82f6" onclick="window.startZoneTool('commercial','Commercial')">${tr("btnZoneC")}</button>
        <button class="action-btn" style="border-color:#f59e0b" onclick="window.startZoneTool('industrial_tech','Tech')">${tr("btnZoneI")}</button>
        <button class="action-btn" style="border-color:#ec4899" onclick="window.startZoneTool('entertainment','Arts')">${tr("btnZoneE")}</button>
        <button class="action-btn" style="border-color:#15803d" onclick="window.startZoneTool('park','Park')">${tr("btnZoneP")}</button>
      </div>
      <div class="grid-cards">
        ${zones.map((z) => `<div class="sub-card"><strong>${z.name}</strong><small>${z.kind} · Lv.${z.level}</small></div>`).join("")}
      </div>
    `;
  } else if (activeTab === "transport") {
    titleEl.textContent = tr("drawerTransportTitle");
    const trp = lastState.world_ext?.transport_sim;
    if (!trp) { bodyEl.innerHTML = "transport_sim DLC inactive"; return; }
    bodyEl.innerHTML = `
      <div class="form-row">
        <span>${tr("lblRidership")}: <strong>${trp.total_ridership}</strong></span>
        <span>${tr("lblNetProfit")}: <strong>${trp.net_profit_ac} AC</strong></span>
        <span>${tr("lblAvgLoad")}: <strong>${Math.round(trp.avg_load_factor * 100)}%</strong></span>
      </div>
      <div class="grid-cards">
        ${trp.lines.map((ln) => `
          <div class="sub-card" style="border-left:4px solid ${ln.color}">
            <strong>${ln.name}</strong>
            <small>${ln.fare_ac} AC · ${ln.ridership} pax</small>
            <small>+${ln.revenue_ac} / -${ln.cost_ac} AC (${ln.revenue_ac - ln.cost_ac})</small>
          </div>
        `).join("")}
      </div>
    `;
  } else if (activeTab === "law_police") {
    titleEl.textContent = tr("drawerLawPoliceTitle");
    const lawExt = lastState.world_ext?.hk_law;
    const polExt = lastState.world_ext?.hk_police;
    if (!lawExt) { bodyEl.innerHTML = "hk_law DLC inactive"; return; }
    bodyEl.innerHTML = `
      <div class="form-row">
        <span>${tr("lblViolations")}: <strong>${lawExt.violations_total}</strong></span>
        <span>${tr("lblTickets")}: <strong>${polExt ? polExt.tickets_total : "--"}</strong></span>
        <span>${tr("lblFines")}: <strong>${polExt ? polExt.fines_collected_ac + " AC" : "--"}</strong></span>
        <span>${tr("lblOrderIndex")}: <strong>${polExt ? polExt.order_index + "%" : "--"}</strong></span>
      </div>
      <div class="grid-cards">
        ${lawExt.laws.map((l) => `
          <label class="sub-card" style="cursor:pointer">
            <div><input type="checkbox" ${l.enabled ? "checked" : ""} onchange="window.toggleLaw('${l.id}', this.checked)" /> <strong>${l.title}</strong></div>
            <small>${l.ordinance}</small>
            <small><b>${l.fine_ac} AC</b>${l.demerit_points ? ` · ${l.demerit_points} pts` : ""}</small>
          </label>
        `).join("")}
      </div>
    `;
  } else if (activeTab === "hk_city") {
    titleEl.textContent = tr("drawerHKCityTitle");
    const fin = lastState.world_ext?.hk_finance;
    const med = lastState.world_ext?.hk_media;
    const emg = lastState.world_ext?.hk_emergency;
    bodyEl.innerHTML = `
      <div class="form-row">
        <span>${tr("lblHSI")}: <strong>${fin ? fin.hsi_index : "--"}</strong> (${fin ? (fin.hsi_change_pct >= 0 ? "+" : "") + fin.hsi_change_pct + "%" : ""})</span>
        <span>${fin ? fin.market_status : ""}</span>
        <span>${tr("lblMinWage")}: <strong>HK$${fin ? fin.min_wage_hkd : 43.1}/hr</strong></span>
        <button class="action-btn" style="border-color:#ef4444" onclick="window.dispatch999('medical_heat')">${tr("btnCallAmbulance")}</button>
        <button class="action-btn" style="border-color:#f59e0b" onclick="window.dispatch999('fire_alarm')">${tr("btnCallFire")}</button>
      </div>
      <div class="grid-cards">
        ${(fin?.stocks || []).map((s) => `
          <div class="sub-card">
            <strong>${s.code} ${s.name}</strong>
            <small><b>HK$${s.price}</b> · <span style="color:${s.change_pct >= 0 ? "#22c55e" : "#ef4444"}">${s.change_pct >= 0 ? "+" : ""}${s.change_pct}%</span></small>
          </div>
        `).join("")}
        ${(med?.headlines || []).slice().reverse().slice(0, 4).map((h) => `
          <div class="sub-card" style="border-left:3px solid #38bdf8">
            <strong>[${h.tag}] ${h.title}</strong>
            <small>${h.time} · 💬 ${(h.comments || []).join(" / ")}</small>
          </div>
        `).join("")}
      </div>
      ${emg ? `<div style="margin-top:8px;font-size:11px;color:#94a3b8">${emg.hospitals.map((x) => x.name).join(" / ")} ｜ 999: <b>${emg.rescues_total}</b></div>` : ""}
    `;
  } else if (activeTab === "hk_society") {
    titleEl.textContent = tr("drawerHKSocietyTitle");
    const hsg = lastState.world_ext?.hk_housing;
    const cul = lastState.world_ext?.hk_daily_culture;
    const gov = lastState.world_ext?.hk_government;
    const tierNames = { prh: tr("tierPrh"), hos: tr("tierHos"), private: tr("tierPrivate"), bhu: tr("tierBhu"), luxury: tr("tierLuxury") };
    bodyEl.innerHTML = `
      <div class="form-row">
        <span>${tr("lblCCL")}: <strong>${hsg ? hsg.ccl_index : "--"}</strong> (${hsg ? (hsg.ccl_change_pct >= 0 ? "+" : "") + hsg.ccl_change_pct + "%" : ""})</span>
        <span>${tr("lblPRHWait")}: <strong>${hsg ? hsg.prh_wait_years + " yr" : "--"}</strong></span>
        <span>${tr("lblHousingStress")}: <strong>${hsg ? hsg.avg_housing_stress + "/100" : "--"}</strong></span>
        <span>${tr("lblMPFTotal")}: <strong>HK$${gov ? Math.round(gov.mpf_total_hkd).toLocaleString() : "--"}</strong></span>
        <span>${tr("lblSubsidies")}: <strong>HK$${gov ? Math.round(gov.subsidies_paid_hkd).toLocaleString() : "--"}</strong></span>
      </div>
      <div class="grid-cards">
        ${hsg ? `
          <div class="sub-card" style="border-left:3px solid #14b8a6">
            <strong>${tr("lblHousingDist")}</strong>
            <small>${Object.entries(hsg.tier_counts || {}).map(([k, v]) => `${tierNames[k] || k} ${v}`).join(" · ")}</small>
            <small>${tr("lblCurrentPhase")}: <b>${window.AWI18n ? window.AWI18n.phaseLabel(cul?.current_phase) : (cul?.current_phase?.label || "--")}</b></small>
          </div>
        ` : ""}
        ${gov ? `
          <div class="sub-card" style="border-left:3px solid #ef4444">
            <strong>${tr("lblAEWaits")}</strong>
            ${gov.ae_waits.map((w) => `<small>${w.name}: <b>${w.wait_hours}h</b> (${w.status})</small>`).join("")}
          </div>
        ` : ""}
        ${(gov?.policies || []).map((p) => `
          <label class="sub-card" style="cursor:pointer;border-left:3px solid ${p.enabled ? "#22c55e" : "#475569"}">
            <div><input type="checkbox" ${p.enabled ? "checked" : ""} onchange="window.toggleGovPolicy('${p.id}', this.checked)" /> <strong>${p.title}</strong></div>
            <small>${p.bureau} · ${p.effect_summary}</small>
          </label>
        `).join("")}
        ${(cul?.landmarks || []).slice(0, 4).map((lm) => `
          <div class="sub-card" style="border-left:3px solid #a855f7">
            <strong>🏛️ ${lm.name}</strong>
            <small><b>${lm.visits_total}</b> visits · ${lm.experience.slice(0, 34)}…</small>
          </div>
        `).join("")}
      </div>
    `;
  } else if (activeTab === "natural_works") {
    titleEl.textContent = tr("drawerWorksTitle");
    const nc = lastState.world_ext?.natural_creation;
    if (!nc) { bodyEl.innerHTML = "natural_creation DLC inactive"; return; }
    const first = nc.first_natural_work;
    const sc = nc.stage_counts || {};
    const worksList = (nc.works || []).slice().reverse();
    const creatorsList = (nc.active_creators || []).filter((c) => c.stage !== "published").slice(0, 6);
    const stageMap = { dormant: tr("stageDormant"), sparked: tr("stageSparked"), incubating: tr("stageIncubating"), drafting: tr("stageDrafting"), published: tr("stagePublished") };
    bodyEl.innerHTML = `
      <div class="work-milestone-banner">
        <div>
          ${first
            ? `<strong>${tr("workMilestoneReady")}《${first.title}》</strong><br/><small style="color:#e9d5ff">${first.author_name} (${first.author_occupation}, ${first.author_estate}) · Day ${first.day} ${first.weekday} ${first.time} @ ${first.district} · ${first.quality}/100 · ${first.readers_count} readers</small>`
            : `<strong>${tr("workMilestoneWait")}</strong><br/><small style="color:#cbd5e1">${tr("stageSparked")} ${sc.sparked || 0} ｜ ${tr("stageIncubating")} ${sc.incubating || 0} ｜ ${tr("stageDrafting")} ${sc.drafting || 0}</small>`
          }
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          ${first ? `<button class="action-btn primary" data-open-work="${first.id}">${tr("btnReadFirstWork")}</button>` : ""}
          ${first && first.form_id === "cantopop_lyrics" ? `<button class="action-btn" style="border-color:#2dd4bf" data-play-work="${first.id}">${tr("btnPlayFirstWork")}</button>` : ""}
          <button id="btnObserveWork" class="action-btn" style="border-color:#c084fc" onclick="window.observeUntilFirstWork()">${first ? tr("btnObserveNext") : tr("btnObserveFirst")}</button>
        </div>
      </div>
      ${worksList.length ? `
        <div class="works-section-label">${tr("worksPublishedSection")} (${worksList.length})</div>
        <div class="grid-cards">
          ${worksList.map((w) => `
            <div class="sub-card clickable-card" style="border-left:4px solid #f59e0b" data-open-work="${w.id}">
              <strong>${w.form_icon} 《${w.title}》${w.is_first ? " 🏆#1" : ""}</strong>
              <small>${w.author_name} (${w.author_occupation}) · Day ${w.day} ${w.time} · ${w.form_name}</small>
              <small>${w.quality}/100 · ${w.sparks.length} sparks · 💬 ${w.reader_reviews.length}</small>
              <div style="display:flex;gap:5px;margin-top:4px;flex-wrap:wrap">
                <button class="mini-btn" style="background:#1d4ed8;border-color:#60a5fa;color:#fff" data-open-work="${w.id}">${tr("btnReadFull")}</button>
                <button class="mini-btn" style="background:#0f766e;border-color:#2dd4bf;color:#fff" data-play-work="${w.id}">${w.form_id === "cantopop_lyrics" ? tr("btnPlayMusicShort") : tr("btnPlayBGMShort")}</button>
              </div>
            </div>
          `).join("")}
        </div>
      ` : ""}
      ${creatorsList.length ? `
        <div class="works-section-label">${tr("worksCreatorsSection")}</div>
        <div class="grid-cards">
          ${creatorsList.map((c) => `
            <div class="sub-card clickable-card" style="border-left:3px solid #38bdf8" data-open-draft="${c.agent_id}">
              <div style="display:flex;justify-content:space-between"><strong>${c.form_icon} ${c.agent_name}</strong><small>${stageMap[c.stage] || c.stage}</small></div>
              <small>${c.occupation} · ${c.form_name} (${c.sparks_count} · ${c.progress}%)</small>
              <div class="progress-track"><div class="progress-fill" style="width:${c.progress}%"></div></div>
              ${c.latest_spark ? `<small style="color:#cbd5e1">${c.latest_spark.slice(0, 38)}…</small>` : ""}
              <small style="color:#38bdf8">${tr("hintClickDraft")}</small>
            </div>
          `).join("")}
        </div>
      ` : ""}
    `;
  } else if (activeTab === "mirofish") {
    titleEl.textContent = tr("drawerMirofishTitle");
    const mf = lastState.world_ext?.mirofish_oracle;
    if (!mf) { bodyEl.innerHTML = "mirofish_oracle DLC 未啟用"; return; }
    const latestRun = mf.runs?.length ? mf.runs[mf.runs.length - 1] : null;
    bodyEl.innerHTML = `
      <div class="form-row">
        <input id="mfSeedInput" type="text" style="flex:1;min-width:260px" value="${mf.presets?.[0] || ""}" placeholder="輸入種子新聞、政策草案或小說題材…" />
        <label style="font-size:11px;display:flex;align-items:center;gap:4px"><input id="mfUseLlm" type="checkbox" /> 連本地 Ollama</label>
        <button class="action-btn primary" onclick="window.runMiroFishNow()">🐟 啟動推演並加入概率池</button>
      </div>
      <div class="form-row" style="gap:5px">
        ${(mf.presets || []).map((p) => `<button class="mini-btn" onclick="document.getElementById('mfSeedInput').value='${p.replace(/'/g, "")}'">${p.slice(0, 18)}…</button>`).join("")}
      </div>
      ${latestRun ? `<div style="font-size:11px;color:#cbd5e1;margin-bottom:8px;padding:6px 8px;background:rgba(30,41,59,0.7);border-radius:8px"><strong>最新群體推演（${latestRun.used_llm ? "本地 LLM" : "群體模型"}）：</strong>${latestRun.debate_log.join(" ｜ ")}</div>` : ""}
      <div class="grid-cards">
        ${(mf.probability_pool || []).slice().reverse().slice(0, 8).map((ev) => `
          <div class="sub-card" style="border-left:4px solid ${ev.triggered ? "#22c55e" : "#a855f7"}">
            <strong>${ev.title}</strong>
            <small>預測概率：<b>${Math.round(ev.probability * 100)}%</b> · 狀態：${ev.triggered ? "✅ 已在城市爆發" : "🎲 概率池待機中"}</small>
            <small>${ev.impact}</small>
          </div>
        `).join("")}
      </div>
    `;
  } else if (activeTab === "gta") {
    titleEl.textContent = "🎭 GTA 街頭突發事件導演台（測試 NPC 感知、反應與靈感記憶）";
    const gta = lastState.world_ext?.npc_gta_ai;
    if (!gta) { bodyEl.innerHTML = "npc_gta_ai DLC 未啟用"; return; }
    bodyEl.innerHTML = `
      <div class="form-row">
        <select id="gtaLocSelect">
          <option value="">隨機有市民的區域</option>
          ${(lastState.locations || []).map((l) => `<option value="${l.id}">${l.name}</option>`).join("")}
        </select>
        ${gta.available_stimuli.map((s) => `
          <button class="action-btn primary" onclick="window.fireGtaIncident('${s.id}')">⚡ ${s.title}</button>
        `).join("")}
      </div>
      <div class="grid-cards">
        ${(gta.active_incidents || []).slice().reverse().slice(0, 4).map((inc) => `
          <div class="sub-card">
            <strong>${inc.title}</strong>
            <small>${inc.time} @ ${inc.location_name} · 目擊市民 ${inc.witnesses.length} 人</small>
          </div>
        `).join("")}
      </div>
    `;
  } else if (activeTab === "ai_books") {
    titleEl.textContent = tr("drawerAIBooksTitle");
    const ai = lastState.world_ext?.ai_department || {};
    const books = ai.llm_books || [];
    bodyEl.innerHTML = `
      <div class="form-row">
        <select id="bookAgentSelect">
          <option value="">自動挑選靈感最高的市民</option>
          ${(lastState.agents || []).map((a) => `<option value="${a.id}">${a.name} (${a.role} · 靈感 ${a.ext?.npc_gta_ai?.inspiration ?? 20})</option>`).join("")}
        </select>
        <select id="bookProviderSelect">
          <option value="ollama">Ollama 本地 (11434)</option>
          <option value="lm_studio">LM Studio 本地 (1234)</option>
          <option value="grok">xAI Grok API (需 XAI_API_KEY)</option>
        </select>
        <input id="bookModelInput" type="text" value="${ai.default_model || "qwen2.5:7b"}" placeholder="模型名稱 (如 qwen2.5:7b)" />
        <button class="action-btn" onclick="window.detectLocalLLMs()">${tr("btnDetectLLM")}</button>
        <button class="action-btn primary" onclick="window.writeBookNow()">${tr("btnWriteBook")}</button>
      </div>
      <div id="llmStatusLine" style="font-size:11px;color:#38bdf8;margin-bottom:8px">提示：先讓市民經歷幾次 GTA 街頭事件，寫出來的書會直接融入他的真實記憶！</div>
      ${books.length ? `<div class="book-preview">${books[books.length - 1].full_text}</div>` : `<div style="font-size:11px;color:#94a3b8">尚未生成書籍。點擊「讓市民寫書」即可體驗（即使沒開 Ollama 也會先產出記憶草稿）。</div>`}
    `;
  } else if (activeTab === "map_import") {
    titleEl.textContent = tr("drawerMapImportTitle");
    bodyEl.innerHTML = `
      <div class="form-row">
        <label class="action-btn primary">
          ${tr("btnUploadMap")}
          <input type="file" id="drawerMapFile" accept=".pdf,image/png,image/jpeg,image/webp" hidden />
        </label>
        <button id="drawerSaveMap" class="action-btn" ${customGeoJSON ? "" : "disabled"}>${tr("btnSaveMap")}</button>
        <button id="drawerDlMap" class="action-btn" ${customGeoJSON ? "" : "disabled"}>${tr("btnDlMap")}</button>
      </div>
      <div id="drawerMapStatus" style="font-size:12px;color:#38bdf8">不改動你的原圖，自動依藍海、白地、綠山轉成香港地政總署 2D 風格向量圖層。</div>
    `;
    document.getElementById("drawerMapFile").onchange = async (ev) => {
      const file = ev.target.files?.[0];
      if (!file) return;
      const st = document.getElementById("drawerMapStatus");
      st.textContent = `正在轉換 ${file.name}…`;
      try {
        const res = await window.MapConverter.convertFile(file, 120);
        customGeoJSON = res.geojson;
        st.textContent = `✅ 完成！共 ${res.stats.featureCount} 個區塊（陸地 ${res.stats.counts.land} / 山地 ${res.stats.counts.mountain}）`;
        document.getElementById("drawerSaveMap").disabled = false;
        document.getElementById("drawerDlMap").disabled = false;
        switchMapMode("custom");
      } catch (e) { st.textContent = `❌ 失敗：${e.message || e}`; }
    };
    document.getElementById("drawerSaveMap").onclick = async () => {
      if (!customGeoJSON) return;
      const r = await api("/api/map/custom", "POST", { geojson: customGeoJSON });
      document.getElementById("drawerMapStatus").textContent = `💾 已存至：${r.path}`;
    };
    document.getElementById("drawerDlMap").onclick = () => {
      if (!customGeoJSON) return;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(customGeoJSON)], { type: "application/geo+json" }));
      a.download = "agent_world_custom_hk_style.geojson";
      a.click();
    };
  } else if (activeTab === "packs") {
    titleEl.textContent = tr("drawerPacksTitle");
    bodyEl.innerHTML = `
      <div class="grid-cards" id="drawerPackGrid">
        ${(lastState.packs || []).map((p) => `
          <label class="sub-card" style="cursor:pointer">
            <div><input type="checkbox" value="${p.id}" ${p.active ? "checked" : ""} /> <strong>${p.name}</strong></div>
            <small>${p.description}</small>
          </label>
        `).join("")}
      </div>
      <div class="form-row" style="margin-top:10px">
        <button class="action-btn primary" onclick="window.applyPacksFromDrawer()">${tr("btnApplyPacks")}</button>
      </div>
    `;
  } else if (customTabs[activeTab]) {
    const tab = customTabs[activeTab];
    titleEl.textContent = tab.title || tab.label || activeTab;
    try {
      const html = tab.render(lastState, window.AgentWorldUI);
      if (typeof html === "string") bodyEl.innerHTML = html;
    } catch (err) {
      bodyEl.innerHTML = `<div style="color:#fda4af">DLC 面板渲染錯誤：${err.message || err}</div>`;
    }
  }
}

// Global hooks for inline drawer buttons
window.startRoadTool = (roadType, label) => {
  mapTool = { type: "road", roadType, label, startPoint: null };
  setToolBanner(`🛣️ 道路模式（${label}）：請在地圖上點擊起點與終點`);
  closeDrawer();
};
window.startZoneTool = (kind, label) => {
  mapTool = { type: "zone", kind, label };
  setToolBanner(`🏗️ 分區模式（${label}）：點擊香港地圖任意處劃定新區域`);
  closeDrawer();
};
window.toggleLaw = async (lawId, enabled) => {
  await api("/api/law/toggle", "POST", { law_id: lawId, enabled });
  await refreshState();
  renderDrawerContent();
};
window.toggleGovPolicy = async (policyId, enabled) => {
  await api("/api/gov/policy", "POST", { policy_id: policyId, enabled });
  await refreshState();
  renderDrawerContent();
};
window.observeUntilFirstWork = async () => {
  const btn = document.getElementById("btnObserveWork");
  if (btn) { btn.disabled = true; btn.textContent = "⏳ 正在自然模擬並觀測城市…"; }
  const res = await api("/api/works/observe", "POST", { max_ticks: 260 });
  await refreshState();
  renderDrawerContent();
  if (res.ok && res.latest_work) {
    window.openWorkModal(res.latest_work.id);
  }
};
window.closeWorkModal = () => {
  window.HKWorkMedia?.audio?.stopAll();
  currentModalWork = null;
  document.getElementById("workModal").classList.add("hidden");
};

function updateWorkAudioUI(st) {
  const btnM = document.getElementById("btnWorkPlayMusic");
  const btnS = document.getElementById("btnWorkSpeak");
  const eq = document.getElementById("workEqBars");
  const prog = document.getElementById("workMusicProgress");
  if (btnM) btnM.textContent = st.playing ? tr("btnStopMelody") : tr("btnPlayMelody");
  if (btnS) btnS.textContent = st.speaking ? tr("btnStopSpeak") : tr("btnSpeak");
  if (eq) eq.classList.toggle("playing", Boolean(st.playing));
  if (prog) prog.style.width = st.playing ? `${Math.round((st.step / Math.max(1, st.totalSteps)) * 100)}%` : "0%";
}

window.toggleWorkMusic = () => {
  if (!currentModalWork || !window.HKWorkMedia) return;
  const audio = window.HKWorkMedia.audio;
  if (audio.playing) audio.stopMusic();
  else audio.playMusic(currentModalWork, updateWorkAudioUI);
};

window.toggleWorkSpeech = () => {
  if (!currentModalWork || !window.HKWorkMedia) return;
  const audio = window.HKWorkMedia.audio;
  if (audio.speaking) audio.stopSpeech();
  else audio.speakWork(currentModalWork, updateWorkAudioUI);
};

window.downloadCurrentWork = () => {
  if (!currentModalWork) return;
  const w = currentModalWork;
  const blob = new Blob([w.full_text || ""], { type: "text/markdown;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${w.id}_${w.title}.md`;
  a.click();
};

window.openWorkModal = async (workId, autoPlayMusic = false) => {
  window.HKWorkMedia?.audio?.stopAll();
  // Instant lookup from live state first (zero lag), fallback to API
  const nc = lastState?.world_ext?.natural_creation;
  let w = nc?.works?.find((x) => x.id === workId) || (nc?.first_natural_work?.id === workId ? nc.first_natural_work : null);
  if (!w) {
    try {
      const res = await api(`/api/works/${workId}`);
      if (res.ok && res.work) w = res.work;
    } catch {}
  }
  if (!w) return;
  currentModalWork = w;

  const metaMusic = window.HKWorkMedia ? window.HKWorkMedia.audio.describe(w) : null;
  const renderedHtml = window.HKWorkMedia ? window.HKWorkMedia.renderWorkMarkdown(w.full_text) : `<pre>${w.full_text}</pre>`;
  const isMusic = w.form_id === "cantopop_lyrics";
  const isVisual = w.form_id === "hk_visual_zine";

  document.getElementById("workModalTitle").textContent = `${w.form_icon} ${w.is_first ? "【歷史第一份自然作品】" : ""}${w.title}`;
  document.getElementById("workModalBody").innerHTML = `
    <div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;font-size:11px;color:#93c5fd;margin-bottom:8px">
        <span>👤 ${w.author_name}（${w.author_age}歲 · ${w.author_occupation}）</span>
        <span>🏠 ${w.author_estate}</span>
        <span>🗓️ Day ${w.day} ${w.weekday} ${w.time}</span>
        <span>⭐ 品質 ${w.quality}/100</span>
        <span>⚙️ ${w.engine}</span>
      </div>
      <div class="music-player-bar">
        <button id="btnWorkPlayMusic" class="action-btn primary" onclick="window.toggleWorkMusic()">${tr("btnPlayMelody")}</button>
        <button id="btnWorkSpeak" class="action-btn" style="border-color:#2dd4bf" onclick="window.toggleWorkSpeech()">${tr("btnSpeak")}</button>
        <button class="mini-btn" onclick="window.downloadCurrentWork()">${tr("btnDownloadMd")}</button>
        <span id="workEqBars" class="eq-bars"><span></span><span></span><span></span><span></span></span>
        <span style="font-size:11px;color:#cbd5e1">${metaMusic ? `${metaMusic.scale.name} · ${metaMusic.bpm} BPM` : ""}${isMusic ? "（原創歌曲編曲）" : "（沉浸式香港配樂）"}</span>
        <div class="progress-track" style="width:100%;margin-top:4px"><div id="workMusicProgress" class="progress-fill" style="width:0%"></div></div>
      </div>
      <canvas id="workArtworkCanvas" class="work-artwork-canvas" width="560" height="${isVisual ? 220 : 135}"></canvas>
      <div class="work-fulltext">${renderedHtml}</div>
      <div style="margin-top:8px;font-size:11px;color:#94a3b8">已永久存檔：<code>${w.path}</code></div>
      <div style="margin-top:10px">
        <strong style="font-size:12px">💬 同城香港市民讀後感（${w.reader_reviews.length} 則 / ${w.readers_count} 位讀者）</strong>
        <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
          ${w.reader_reviews.length ? w.reader_reviews.map((r) => `<div class="phone-card" style="font-size:11px"><b>${r.reader_name}</b>（${r.reader_occupation} · Day ${r.day} ${r.time}）：「${r.comment}」</div>`).join("") : `<div style="font-size:11px;color:#94a3b8">作品剛誕生，按播放再過幾個 Tick 就能看到街坊市民陸續閱讀與評論！</div>`}
        </div>
      </div>
    </div>
    <div>
      <strong style="font-size:12px">🌱 創作誕生溯源時間軸（${w.sparks.length} 個真實香港生活火花）</strong>
      <div style="font-size:11px;color:#94a3b8;margin:4px 0 8px">從 Day ${w.started_day} ${w.started_time} 萌芽，到 Day ${w.day} ${w.time} 自然完稿</div>
      <div class="spark-timeline">
        ${w.sparks.map((s, idx) => `
          <div class="spark-node">
            <div style="color:#c4b5fd;font-weight:700">#${idx + 1} · Day ${s.day} ${s.time} @ ${s.district}</div>
            <div style="color:#e2e8f0;margin-top:2px">${s.text}</div>
          </div>
        `).join("")}
      </div>
    </div>
  `;
  document.getElementById("workModal").classList.remove("hidden");
  if (window.HKWorkMedia) {
    window.HKWorkMedia.renderHKArtwork(document.getElementById("workArtworkCanvas"), w);
    if (autoPlayMusic) {
      window.HKWorkMedia.audio.playMusic(w, updateWorkAudioUI);
    }
  }
};

window.openCreatorDraftModal = (agentId) => {
  window.HKWorkMedia?.audio?.stopAll();
  currentModalWork = null;
  const a = lastState?.agents?.find((x) => x.id === agentId);
  if (!a) return;
  const nc = a.ext?.natural_creation || {};
  const hsg = a.ext?.hk_housing || {};
  const pub = a.ext?.citizen_identity?.public_hkid || {};
  const sparks = nc.sparks || [];
  const stageMap = { dormant: "日常生活中", sparked: "🌱 靈感萌芽", incubating: "📝 取材醞釀中", drafting: "✍️ 自然動筆撰寫中", published: "🎉 已發表" };

  document.getElementById("workModalTitle").textContent = `${nc.form_icon || "✍️"} ${a.name} 的即時創作草稿（${Math.round(nc.progress || 0)}%）`;
  document.getElementById("workModalBody").innerHTML = `
    <div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;font-size:11px;color:#93c5fd;margin-bottom:8px">
        <span>👤 ${a.name}（${pub.age || "--"}歲 · ${pub.occupation || a.role}）</span>
        ${hsg.estate_name ? `<span>🏠 ${hsg.estate_name} (${hsg.sqft}呎)</span>` : ""}
        <span>📌 階段：<b>${stageMap[nc.stage] || nc.stage}</b></span>
      </div>
      <div class="phone-card" style="margin-bottom:10px">
        <div style="display:flex;justify-content:space-between;font-size:12px">
          <strong>${nc.form_icon || "✍️"} 正在創作：${nc.form_name || "醞釀香港題材中"}</strong>
          <strong>${Math.round(nc.progress || 0)}%</strong>
        </div>
        <div class="progress-track" style="height:8px;margin-top:6px"><div class="progress-fill" style="width:${nc.progress || 0}%"></div></div>
        <div style="font-size:11px;color:#94a3b8;margin-top:6px">作品尚未達 100% 完稿，待市民繼續在香港生活沉澱後就會自動發表成完整作品（屆時可閱讀全文並播放原創配樂／朗讀）！</div>
      </div>
      <div class="work-fulltext">
        <h3 class="work-h2">📝 市民目前累積的真實草稿筆記</h3>
        ${sparks.length ? sparks.map((s, i) => `<p class="work-p"><strong>片段 ${i + 1}（Day ${s.day} ${s.time} @ ${s.district}）</strong>：${s.text}</p>`).join("") : `<p class="work-p">正在香港街頭觀察生活，等待更多靈感火花…</p>`}
      </div>
      <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap">
        <button class="action-btn primary" onclick="window.closeWorkModal();window.openDossierForAgent('${a.id}')">🪪 查看身份證與天賦關係圖</button>
        <button class="action-btn" onclick="window.closeWorkModal();map.flyTo({center:[${a.lng},${a.lat}],zoom:16.5})">📍 在地圖上追蹤他</button>
      </div>
    </div>
    <div>
      <strong style="font-size:12px">🌱 已收集的真實香港火花（${sparks.length} 個）</strong>
      <div class="spark-timeline" style="margin-top:8px">
        ${sparks.map((s, idx) => `
          <div class="spark-node">
            <div style="color:#c4b5fd;font-weight:700">#${idx + 1} · Day ${s.day} ${s.time} @ ${s.district}</div>
            <div style="color:#e2e8f0;margin-top:2px">${s.text}</div>
          </div>
        `).join("")}
      </div>
    </div>
  `;
  document.getElementById("workModal").classList.remove("hidden");
};
window.fireGtaIncident = async (stimulusId) => {
  const locId = document.getElementById("gtaLocSelect")?.value || null;
  await api("/api/gta/incident", "POST", { stimulus_id: stimulusId, location_id: locId });
  await refreshState();
  renderDrawerContent();
};
window.detectLocalLLMs = async () => {
  const el = document.getElementById("llmStatusLine");
  el.textContent = "正在掃描本地 Ollama (11434) 與 LM Studio (1234)…";
  const res = await api("/api/ai/models");
  if (!res.ok) { el.textContent = res.error; return; }
  const ol = res.providers.ollama;
  const lm = res.providers.lm_studio;
  el.textContent = `Ollama: ${ol.online ? "✅ " + (ol.models.join(", ") || "在線") : "未啟動"} ｜ LM Studio: ${lm.online ? "✅ " + (lm.models.join(", ") || "在線") : "未啟動"}`;
  if (ol.online && ol.models.length) document.getElementById("bookModelInput").value = ol.models[0];
  else if (lm.online && lm.models.length) {
    document.getElementById("bookProviderSelect").value = "lm_studio";
    document.getElementById("bookModelInput").value = lm.models[0];
  }
};
window.writeBookNow = async () => {
  const el = document.getElementById("llmStatusLine");
  el.textContent = "✍️ 市民正在根據真實記憶寫作中…";
  const res = await api("/api/ai/write-book", "POST", {
    agent_id: document.getElementById("bookAgentSelect")?.value || null,
    provider: document.getElementById("bookProviderSelect")?.value || "ollama",
    model: document.getElementById("bookModelInput")?.value || "qwen2.5:7b",
  });
  await refreshState();
  renderDrawerContent();
  const statusEl = document.getElementById("llmStatusLine");
  if (statusEl && res.book) {
    statusEl.textContent = res.book.used_llm
      ? `✅ 本地 LLM 創作完成！已存檔：${res.book.path}`
      : `⚠️ 本地 LLM 未連線（已自動生成記憶草稿並存檔：${res.book.path}）`;
  }
};
window.triggerBookForAgent = async (agentId) => {
  openDrawer("ai_books");
  setTimeout(() => {
    const sel = document.getElementById("bookAgentSelect");
    if (sel) sel.value = agentId;
    window.writeBookNow();
  }, 60);
};
window.applyPacksFromDrawer = async () => {
  const checked = Array.from(document.querySelectorAll("#drawerPackGrid input:checked")).map((i) => i.value);
  await api("/api/packs", "POST", { enabled_packs: checked });
  await refreshState();
  renderDrawerContent();
};

function switchMapMode(mode) {
  currentMode = mode;
  document.getElementById("btnModeHK").classList.toggle("active", mode === "hk");
  document.getElementById("btnModeHKImagery").classList.toggle("active", mode === "imagery");
  document.getElementById("btnModeOSM").classList.toggle("active", mode === "osm");
  document.getElementById("btnModeCustom").classList.toggle("active", mode === "custom");

  if (mode === "hk") {
    map.setStyle(buildHKLandsDeptStyle());
  } else if (mode === "imagery") {
    map.setStyle(buildHKImageryStyle());
  } else if (mode === "osm") {
    map.setStyle(buildOSMStyle());
  } else if (customGeoJSON) {
    map.setStyle(window.MapConverter.buildHKStyleForCustomGeoJSON(customGeoJSON));
    map.fitBounds([
      [window.MapConverter.HK_BOUNDS.minLng, window.MapConverter.HK_BOUNDS.minLat],
      [window.MapConverter.HK_BOUNDS.maxLng, window.MapConverter.HK_BOUNDS.maxLat],
    ], { padding: 40 });
  } else {
    openDrawer("map_import");
  }
}

async function loadAndRenderPhone(force = false) {
  if (!phoneOpen) return;
  const modal = document.getElementById("phoneModal");
  const sel = document.getElementById("phoneOwnerSelect");

  // Populate owner select ONLY ONCE when agent list loads (NEVER rebuild during polling!)
  if (lastState?.agents?.length && phoneOwnerPopulatedCount !== lastState.agents.length) {
    phoneOwnerPopulatedCount = lastState.agents.length;
    sel.innerHTML = lastState.agents.map((a) => `<option value="${a.id}">${a.name} (${a.id})</option>`).join("");
    sel.value = phoneOwnerId;
  }

  const data = await api(`/api/phone/${phoneOwnerId}`);
  if (!data.ok) return;
  document.getElementById("phoneTime").textContent = data.clock.time;

  // CRITICAL FIX: NEVER wipe screen DOM if user is currently interacting with ANY select or input inside the phone!
  const activeEl = document.activeElement;
  if (!force && activeEl && modal.contains(activeEl) && ["SELECT", "INPUT", "TEXTAREA"].includes(activeEl.tagName)) {
    return;
  }

  // Diff signature so we don't redraw unchanged screens every 0.9s
  const sig = JSON.stringify([phoneOwnerId, phoneApp, data.messages.length, data.active_ride?.status, data.calendar.length]);
  if (!force && sig === lastPhoneSignature) return;
  lastPhoneSignature = sig;

  const screen = document.getElementById("phoneScreen");
  if (phoneApp === "calendar") {
    screen.innerHTML = `
      <div class="phone-card" style="background:linear-gradient(135deg,#1e3a8a,#0f172a)">
        <div style="font-size:11px;color:#93c5fd">Day ${data.clock.day} · ${data.clock.weekday}</div>
        <div style="font-size:24px;font-weight:800;margin:2px 0">${data.clock.time}</div>
        <div style="font-size:11px;color:#cbd5e1">${data.owner.name} · 目前在 ${data.owner.location_id}</div>
      </div>
      <div style="font-size:11px;color:#94a3b8;font-weight:700">📅 今日日曆與經歷（市民看不到隱藏天賦）</div>
      ${data.calendar.map((c) => `<div class="phone-card"><strong>${c.time}</strong><div style="font-size:11px;color:#cbd5e1;margin-top:2px">${c.title}</div></div>`).join("")}
    `;
  } else if (phoneApp === "contacts") {
    screen.innerHTML = `
      <div style="font-size:11px;color:#94a3b8;font-weight:700">💬 聯絡市民（發訊息）</div>
      <div style="display:flex;gap:4px">
        <select id="phoneContactTarget" style="flex:1;font-size:11px">
          ${data.contacts.map((c) => `<option value="${c.id}">${c.is_friend ? "⭐ " : ""}${c.name} (${c.role})</option>`).join("")}
        </select>
      </div>
      <div style="display:flex;gap:4px">
        <input id="phoneMsgInput" type="text" placeholder="輸入訊息…" style="flex:1;font-size:11px" />
        <button class="action-btn primary" onclick="window.sendPhoneMsg()">傳送</button>
      </div>
      <div style="margin-top:4px">
        ${data.messages.length ? data.messages.slice(-10).map((m) => `
          <div class="chat-bubble ${m.from_id === data.owner.id ? "me" : ""}">
            <small style="opacity:0.75">${m.from_name} · ${m.time}</small><br/>${m.text}
          </div>
        `).join("") : `<div style="font-size:11px;color:#94a3b8">還沒有對話紀錄，選一位市民傳訊息吧！</div>`}
      </div>
    `;
  } else if (phoneApp === "black_taxi") {
    const ride = data.active_ride;
    screen.innerHTML = `
      <div class="phone-card" style="display:flex;align-items:center;gap:8px">
        <span class="shape-taxi black" style="flex-shrink:0"><span class="white-bar"></span></span>
        <div><strong>網約黑的 App</strong><br/><small style="color:#94a3b8">黑色白條的士 · 隨叫隨到</small></div>
      </div>
      ${ride ? `<div class="phone-card" style="border-color:#38bdf8"><strong>目前訂單：${ride.taxi_label}</strong><br/><small>${ride.pickup_name} → ${ride.dropoff_name}</small><br/><small>狀態：<b>${ride.status}</b> · 車資 ${ride.fare_ac} AC</small></div>` : ""}
      <div class="phone-card">
        <div style="font-size:11px;color:#94a3b8;margin-bottom:4px">選擇目的地：</div>
        <select id="phoneTaxiDest" style="width:100%;margin-bottom:6px">
          ${data.destinations.map((d) => `<option value="${d.id}">${d.name}</option>`).join("")}
        </select>
        <button class="action-btn primary" style="width:100%" onclick="window.callBlackTaxiFromPhone()">🚕 呼叫黑色網約的士</button>
        <div id="phoneTaxiStatus" style="font-size:11px;color:#38bdf8;margin-top:6px"></div>
      </div>
      <div style="font-size:11px;color:#94a3b8;font-weight:700">附近黑的狀態</div>
      ${data.black_taxis.map((t) => `<div class="phone-card" style="display:flex;justify-content:space-between;font-size:11px"><span>${t.label}</span><span>${t.status === "cruising" ? "🟢 空車" : "🟡 忙碌"}</span></div>`).join("")}
    `;
  } else if (phoneApp === "octopus") {
    const oc = data.octopus || {};
    screen.innerHTML = `
      <div class="phone-card" style="background:linear-gradient(135deg,#f59e0b,#d97706);color:#0f172a">
        <div style="font-size:11px;font-weight:700">💳 ${oc.card_type || "成人八達通"}</div>
        <div style="font-size:24px;font-weight:900;margin:4px 0">HK$ ${oc.octopus_hkd ?? 250}</div>
        <div style="font-size:10px;font-weight:600">${oc.is_senior ? "✅ 已啟用長者 $2 / 兩折樂悠咭優惠" : "支援港鐵、天星小輪、叮叮、茶餐廳嘟卡"}</div>
      </div>
      <div style="font-size:11px;color:#94a3b8;font-weight:700">最近八達通消費紀錄</div>
      ${(oc.history || []).length ? oc.history.slice().reverse().map((h) => `<div class="phone-card" style="display:flex;justify-content:space-between;font-size:11px"><span>${h.time} ${h.item}</span><strong>${h.amount}</strong></div>`).join("") : `<div style="font-size:11px;color:#94a3b8">按播放跑幾個 Tick，市民買凍檸茶或搭車會自動嘟卡！</div>`}
    `;
  }
}

function buildRelationshipSvg(centerName, rels) {
  const cx = 240, cy = 115, r = 82;
  const colorMap = { "父親": "#f59e0b", "母親": "#f59e0b", "兒子": "#f59e0b", "女兒": "#f59e0b", "配偶": "#ec4899", "老師 / 導師": "#a855f7", "學生": "#a855f7", "同事": "#38bdf8", "同學": "#38bdf8" };
  const list = (rels || []).slice(0, 8);
  let lines = "", nodes = "";
  list.forEach((rel, i) => {
    const angle = (2 * Math.PI * i) / Math.max(1, list.length) - Math.PI / 2;
    const nx = Math.round(cx + r * Math.cos(angle));
    const ny = Math.round(cy + r * Math.sin(angle));
    const col = colorMap[rel.relation] || "#22c55e";
    lines += `<line x1="${cx}" y1="${cy}" x2="${nx}" y2="${ny}" stroke="${col}" stroke-width="2" stroke-opacity="0.75" />`;
    lines += `<text x="${Math.round((cx + nx) / 2)}" y="${Math.round((cy + ny) / 2) - 3}" fill="#cbd5e1" font-size="9" text-anchor="middle">${rel.relation}</text>`;
    nodes += `
      <g style="cursor:pointer" onclick="window.openDossierForAgent('${rel.target_id}')">
        <circle cx="${nx}" cy="${ny}" r="18" fill="#1e293b" stroke="${col}" stroke-width="2" />
        <text x="${nx}" y="${ny + 3}" fill="#f8fafc" font-size="9" text-anchor="middle">${rel.target_name}</text>
      </g>
    `;
  });
  return `
    <svg viewBox="0 0 480 230" class="rel-svg">
      ${lines}
      <circle cx="${cx}" cy="${cy}" r="24" fill="#0284c7" stroke="#fff" stroke-width="2.5" />
      <text x="${cx}" y="${cy + 4}" fill="#fff" font-size="11" font-weight="bold" text-anchor="middle">${centerName}</text>
      ${nodes}
    </svg>
  `;
}

async function loadAndRenderDossier() {
  if (!dossierOpen) return;
  const sel = document.getElementById("dossierAgentSelect");
  if (lastState?.agents?.length && sel.options.length !== lastState.agents.length) {
    sel.innerHTML = lastState.agents.map((a) => `<option value="${a.id}">${a.name} (${a.id})</option>`).join("");
  }
  sel.value = dossierAgentId;

  const data = await api(`/api/identity/${dossierAgentId}`);
  if (!data.ok) return;
  const pub = data.public_hkid;
  const hid = data.hidden_profile;
  const talents = Object.values(hid.talents || {});
  const liveAgent = lastState?.agents?.find((x) => x.id === dossierAgentId);
  const hsg = liveAgent?.ext?.hk_housing;
  const gov = liveAgent?.ext?.hk_government;
  const nc = liveAgent?.ext?.natural_creation;

  document.getElementById("dossierBody").innerHTML = `
    <div>
      <div class="hkid-card">
        <div class="hkid-header">
          <div>
            <div style="font-size:10px;color:#93c5fd">香港特別行政區 · 市民身份證</div>
            <strong style="font-size:17px">${pub.name}</strong>
          </div>
          <span class="hkid-no">${pub.hkid}</span>
        </div>
        <div class="hkid-grid">
          <div><small>永久編號</small><strong>${pub.permanent_id}</strong></div>
          <div><small>性別 / 年齡</small><strong>${pub.gender} · ${pub.age} 歲 (${pub.life_stage})</strong></div>
          <div><small>出生日期</small><strong>${pub.dob}</strong></div>
          <div><small>登記職業</small><strong>${pub.occupation}</strong></div>
          <div style="grid-column:1/-1"><small>真實住屋與分區</small><strong>${hsg ? `${hsg.estate_name}（${hsg.tier_label} · ${hsg.sqft}呎 · 月HK$${hsg.monthly_hkd.toLocaleString()}）` : pub.home_district}</strong></div>
          ${gov ? `<div><small>強積金 MPF 結餘</small><strong>HK$${Math.round(gov.mpf_hkd).toLocaleString()}</strong></div>` : ""}
          ${nc ? `<div><small>自然創作狀態</small><strong>${nc.stage} (${Math.round(nc.progress)}%)</strong></div>` : ""}
        </div>
        <div style="margin-top:10px;padding-top:8px;border-top:1px solid rgba(148,163,184,0.2);font-size:11px">
          <strong style="color:#93c5fd">👮 警務查證紀錄（僅公開欄位可查）：</strong>
          <div id="policeCheckResult" style="color:#cbd5e1;margin-top:4px">
            ${pub.criminal_record?.length ? pub.criminal_record.slice(-4).map((r) => `• ${r}`).join("<br/>") : "✅ 良好市民，目前無違例紀錄"}
          </div>
        </div>
      </div>
      <div class="phone-card" style="margin-top:10px">
        <strong style="font-size:12px">🧠 最近真實記憶</strong>
        <div style="font-size:11px;color:#cbd5e1;margin-top:6px;line-height:1.5;max-height:150px;overflow-y:auto">
          ${data.memories?.length ? data.memories.slice().reverse().map((m) => `• [Day ${m.day} ${m.time}] ${m.text}`).join("<br/>") : "尚無重要事件記憶"}
        </div>
      </div>
    </div>

    <div>
      <div style="display:flex;justify-content:space-between;align-items:center">
        <strong style="font-size:13px">🌟 天生天賦與潛力數值</strong>
        <span class="hidden-badge">🔒 Agent 本人不可見（僅上帝視角）</span>
      </div>
      <div class="talent-grid">
        ${talents.map((t) => `
          <div class="talent-row">
            <div style="display:flex;justify-content:space-between"><span>${t.label}</span><span>${t.stars} <b>${t.value}</b></span></div>
            <div class="talent-bar"><div style="width:${t.value}%"></div></div>
          </div>
        `).join("")}
      </div>

      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:12px">
        <strong style="font-size:13px">🕸️ 人物關係圖（點擊圖上人物直接跳轉）</strong>
        <span class="hidden-badge">父母 / 配偶 / 老師 / 同事 / 朋友</span>
      </div>
      ${buildRelationshipSvg(pub.name, hid.relationships)}
    </div>
  `;
}

window.openDossierForAgent = (agentId) => {
  dossierAgentId = agentId || (lastState?.agents?.[0]?.id ?? "AG-001");
  dossierOpen = true;
  document.getElementById("dossierModal").classList.remove("hidden");
  loadAndRenderDossier();
};

window.runMiroFishNow = async () => {
  const seed = document.getElementById("mfSeedInput")?.value || "";
  const useLlm = Boolean(document.getElementById("mfUseLlm")?.checked);
  await api("/api/mirofish/predict", "POST", { seed, use_local_llm: useLlm });
  await refreshState();
  renderDrawerContent();
};

window.openPhoneForAgent = (agentId) => {
  phoneOwnerId = agentId || (lastState?.agents?.[0]?.id ?? "AG-001");
  phoneOpen = true;
  document.getElementById("phoneModal").classList.remove("hidden");
  const sel = document.getElementById("phoneOwnerSelect");
  if (sel && sel.options.length) sel.value = phoneOwnerId;
  loadAndRenderPhone(true);
};
window.sendPhoneMsg = async () => {
  const to = document.getElementById("phoneContactTarget")?.value;
  const text = document.getElementById("phoneMsgInput")?.value || "你好！你在哪裡呀？";
  if (!to) return;
  await api("/api/phone/message", "POST", { sender_id: phoneOwnerId, receiver_id: to, text });
  await loadAndRenderPhone(true);
};
window.callBlackTaxiFromPhone = async () => {
  const dest = document.getElementById("phoneTaxiDest")?.value;
  const stEl = document.getElementById("phoneTaxiStatus");
  const res = await api("/api/taxi/hail", "POST", { agent_id: phoneOwnerId, dest_node: dest });
  if (stEl) stEl.textContent = res.ok ? `✅ 已派單：${res.order.taxi_label} 正趕來接你！` : `⚠️ ${res.error}`;
  await refreshState();
  await loadAndRenderPhone(true);
};

window.dispatch999 = async (callId) => {
  await api("/api/emergency/dispatch", "POST", { call_id: callId });
  await refreshState();
  renderDrawerContent();
};

async function refreshState() {
  const state = await api("/api/state");
  lastState = state;
  renderGeoOverlays(state);
  renderLandmarks(state);
  renderCustomMapLayers(state);
  renderVehicles(state);
  renderTaxis(state);
  renderPolice(state);
  renderEmergency(state);
  renderAgentsAndDistricts(state);
  renderDockAndFeed(state);
  applyLayerVisibility();
  if (phoneOpen) loadAndRenderPhone();
  if (activeTab && !drawerHovered && (["natural_works", "hk_society", "hk_city", "transport"].includes(activeTab) || Boolean(customTabs[activeTab]))) {
    const activeEl = document.activeElement;
    const drawer = document.getElementById("toolDrawer");
    if (!activeEl || !drawer.contains(activeEl) || !["INPUT", "SELECT", "TEXTAREA"].includes(activeEl.tagName)) {
      renderDrawerContent();
    }
  }
}

function wireControls() {
  document.querySelectorAll(".tool-tab[data-tab]").forEach((b) => {
    b.onclick = () => openDrawer(b.dataset.tab);
  });
  document.getElementById("btnOpenPhone").onclick = () => {
    if (phoneOpen) {
      phoneOpen = false;
      document.getElementById("phoneModal").classList.add("hidden");
    } else {
      window.openPhoneForAgent(phoneOwnerId);
    }
  };
  document.getElementById("btnClosePhone").onclick = () => {
    phoneOpen = false;
    document.getElementById("phoneModal").classList.add("hidden");
  };
  document.getElementById("phoneOwnerSelect").onchange = (e) => {
    phoneOwnerId = e.target.value;
    loadAndRenderPhone(true);
  };
  document.getElementById("btnPhonePrev").onclick = () => {
    const agents = lastState?.agents || [];
    if (!agents.length) return;
    const idx = Math.max(0, agents.findIndex((a) => a.id === phoneOwnerId));
    const prev = agents[(idx - 1 + agents.length) % agents.length];
    window.openPhoneForAgent(prev.id);
  };
  document.getElementById("btnPhoneNext").onclick = () => {
    const agents = lastState?.agents || [];
    if (!agents.length) return;
    const idx = Math.max(0, agents.findIndex((a) => a.id === phoneOwnerId));
    const nxt = agents[(idx + 1) % agents.length];
    window.openPhoneForAgent(nxt.id);
  };
  document.querySelectorAll(".phone-tab").forEach((b) => {
    b.onclick = () => {
      phoneApp = b.dataset.app;
      document.querySelectorAll(".phone-tab").forEach((x) => x.classList.toggle("active", x.dataset.app === phoneApp));
      loadAndRenderPhone(true);
    };
  });

  // Dossier (HKID + Hidden Talents & Relationship Graph)
  document.getElementById("btnOpenDossier").onclick = () => window.openDossierForAgent(dossierAgentId);
  document.getElementById("btnCloseDossier").onclick = () => {
    dossierOpen = false;
    document.getElementById("dossierModal").classList.add("hidden");
  };
  document.getElementById("btnCloseWorkModal").onclick = () => window.closeWorkModal();
  document.getElementById("workModal").onclick = (e) => {
    if (e.target.id === "workModal") window.closeWorkModal();
  };

  // Prevent polling DOM wipes while hovering/clicking inside drawer, and delegate work/draft clicks cleanly!
  const toolDrawerEl = document.getElementById("toolDrawer");
  toolDrawerEl.addEventListener("mouseenter", () => { drawerHovered = true; });
  toolDrawerEl.addEventListener("mouseleave", () => { drawerHovered = false; });
  document.getElementById("drawerBody").addEventListener("click", (e) => {
    const playBtn = e.target.closest("[data-play-work]");
    if (playBtn) {
      e.stopPropagation();
      window.openWorkModal(playBtn.dataset.playWork, true);
      return;
    }
    const workEl = e.target.closest("[data-open-work]");
    if (workEl) {
      window.openWorkModal(workEl.dataset.openWork, false);
      return;
    }
    const draftEl = e.target.closest("[data-open-draft]");
    if (draftEl) {
      window.openCreatorDraftModal(draftEl.dataset.openDraft);
    }
  });
  document.getElementById("dossierAgentSelect").onchange = (e) => {
    dossierAgentId = e.target.value;
    loadAndRenderDossier();
  };
  document.getElementById("btnPoliceCheckId").onclick = async () => {
    const res = await api("/api/police/check-id", "POST", { agent_id: dossierAgentId });
    if (res.ok) {
      const el = document.getElementById("policeCheckResult");
      const h = res.public_hkid;
      if (el) {
        el.innerHTML = `✅ <b>警員查證完畢（僅讀取身份證公開欄位）</b><br/>姓名：${h.name} · 年齡：${h.age} · 證號：${h.hkid} · 職業：${h.occupation}<br/><span style="color:#94a3b8">（警務終端無法查閱右側天賦與私人關係圖）</span>`;
      }
      refreshState();
    }
  };
  document.getElementById("weatherSelect").onchange = async (e) => {
    await api("/api/weather/set", "POST", { code: e.target.value });
    refreshState();
  };
  document.getElementById("btnSyncHKO").onclick = async () => {
    const btn = document.getElementById("btnSyncHKO");
    btn.textContent = "⏳ 同步中…";
    const res = await api("/api/weather/sync-hko", "POST");
    btn.textContent = res.ok ? `✅ ${res.weather.temp_c}°C` : "⚠️ 離線模式";
    refreshState();
  };
  document.getElementById("btnCloseDrawer").onclick = closeDrawer;
  document.getElementById("btnCancelTool").onclick = cancelMapTool;

  document.querySelectorAll(".iv-btn[data-layer]").forEach((b) => {
    b.onclick = () => {
      const k = b.dataset.layer;
      visibleLayers[k] = !visibleLayers[k];
      b.classList.toggle("active", visibleLayers[k]);
      applyLayerVisibility();
    };
  });

  document.getElementById("btnModeHK").onclick = () => switchMapMode("hk");
  document.getElementById("btnModeHKImagery").onclick = () => switchMapMode("imagery");
  document.getElementById("btnModeOSM").onclick = () => switchMapMode("osm");
  document.getElementById("btnModeCustom").onclick = () => switchMapMode("custom");

  document.getElementById("btnPause").onclick = async () => { await api("/api/pause", "POST"); refreshState(); };
  document.getElementById("btnSpeed1").onclick = async () => { await api("/api/speed", "POST", { interval_sec: 1.0 }); await api("/api/play", "POST"); refreshState(); };
  document.getElementById("btnSpeed2").onclick = async () => { await api("/api/speed", "POST", { interval_sec: 0.35 }); await api("/api/play", "POST"); refreshState(); };
  document.getElementById("btnStep10").onclick = async () => { await api("/api/step", "POST", { ticks: 10 }); refreshState(); };
  document.getElementById("btnTimePolicy").onclick = async () => {
    const nextPolicy = lastState?.time_policy === "continue_offline" ? "pause_on_close" : "continue_offline";
    await api("/api/time-policy", "POST", { time_policy: nextPolicy });
    await refreshState();
  };
  document.getElementById("btnSaveWorld").onclick = async () => {
    const btn = document.getElementById("btnSaveWorld");
    await api("/api/save", "POST");
    btn.textContent = "✅";
    setTimeout(() => { btn.textContent = "💾"; }, 1200);
    refreshState();
  };
  document.getElementById("btnResetWorld").onclick = async () => {
    if (!confirm(tr("resetConfirm"))) return;
    await api("/api/reset", "POST");
    await refreshState();
    if (activeTab) renderDrawerContent();
  };
  window.addEventListener("pagehide", () => {
    if (lastState?.time_policy === "pause_on_close" && lastState?.running && navigator.sendBeacon) {
      navigator.sendBeacon("/api/pause");
    }
  });
  document.getElementById("btnExport").onclick = async () => {
    const r = await api("/api/export/snapshot", "POST");
    alert(`已匯出 Markdown 快照：\n${r.path}`);
  };

  const feedPanel = document.getElementById("feedPanel");
  const btnToggleFeed = document.getElementById("btnToggleFeed");
  const setFeedCollapsed = (collapsed) => {
    feedPanel.classList.toggle("collapsed", collapsed);
    btnToggleFeed.textContent = collapsed ? tr("feedExpand") : tr("feedCollapse");
    try { localStorage.setItem("aw_feed_collapsed", collapsed ? "1" : "0"); } catch {}
  };
  try {
    if (localStorage.getItem("aw_feed_collapsed") === "1") setFeedCollapsed(true);
    else btnToggleFeed.textContent = tr("feedCollapse");
  } catch {}
  btnToggleFeed.onclick = () => setFeedCollapsed(!feedPanel.classList.contains("collapsed"));
  document.getElementById("feedTitle").onclick = () => setFeedCollapsed(!feedPanel.classList.contains("collapsed"));

  const langBtn = document.getElementById("btnLangToggle");
  if (langBtn && window.AWI18n) {
    langBtn.onclick = () => window.AWI18n.toggleLang();
    window.AWI18n.onChange(() => {
      btnToggleFeed.textContent = feedPanel.classList.contains("collapsed") ? tr("feedExpand") : tr("feedCollapse");
      if (lastState) renderDockAndFeed(lastState);
      if (activeTab) renderDrawerContent();
      if (currentModalWork) window.openWorkModal(currentModalWork.id, false);
    });
    window.AWI18n.applyStaticDOM();
  }
}

// --- Public Drop-in DLC Frontend SDK (packs/<id>/web.js) ---
window.AgentWorldUI = {
  registerTab(cfg) {
    if (!cfg || !cfg.id || typeof cfg.render !== "function") return;
    customTabs[cfg.id] = cfg;
    const nav = document.querySelector(".tool-buttons");
    if (nav && !nav.querySelector(`.tool-tab[data-tab="${cfg.id}"]`)) {
      const btn = document.createElement("button");
      btn.className = "tool-tab";
      btn.dataset.tab = cfg.id;
      btn.innerHTML = `${cfg.icon || "🧩"}<span>${cfg.label || cfg.id}</span>`;
      btn.onclick = () => openDrawer(cfg.id);
      const packsBtn = nav.querySelector('.tool-tab[data-tab="packs"]');
      if (packsBtn) nav.insertBefore(btn, packsBtn);
      else nav.appendChild(btn);
    }
  },
  registerMapLayer(cfg) {
    if (!cfg || !cfg.id) return;
    const idx = customMapLayers.findIndex((x) => x.id === cfg.id);
    if (idx >= 0) customMapLayers[idx] = cfg;
    else customMapLayers.push(cfg);
    if (map && map.isStyleLoaded()) {
      ensureOverlaySources();
      if (lastState) renderCustomMapLayers(lastState);
    }
  },
  registerFeedProvider(fn) {
    if (typeof fn === "function") customFeedProviders.push(fn);
  },
  async callPackAction(packId, actionName, params = {}) {
    const res = await api(`/api/packs/${encodeURIComponent(packId)}/action/${encodeURIComponent(actionName)}`, "POST", { params });
    await refreshState();
    if (activeTab) renderDrawerContent();
    return res;
  },
  getState: () => lastState,
  refresh: () => refreshState(),
  openWorkModal: (id, autoPlay = false) => window.openWorkModal(id, autoPlay),
  openDossier: (agentId) => window.openDossierForAgent(agentId),
  flyTo: (lng, lat, zoom = 16) => map?.flyTo({ center: [lng, lat], zoom }),
};

async function loadPackWebPlugins() {
  try {
    const res = await api("/api/packs/web-plugins");
    if (!res.ok || !Array.isArray(res.plugins)) return;
    for (const p of res.plugins) {
      if (loadedPackScripts.has(p.id)) continue;
      loadedPackScripts.add(p.id);
      if (p.has_css) {
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = `${p.css_url}?v=${encodeURIComponent(p.version)}`;
        document.head.appendChild(link);
      }
      const script = document.createElement("script");
      script.src = `${p.script_url}?v=${encodeURIComponent(p.version)}`;
      script.defer = true;
      document.body.appendChild(script);
    }
  } catch (err) {
    console.warn("[AgentWorldUI] Failed to load pack web plugins:", err);
  }
}

initMap();
wireControls();
loadPackWebPlugins();
refreshState();
setInterval(() => {
  if (lastState?.running) refreshState();
}, 900);
