/**
 * Non-destructive PDF / Hand-Drawn Image -> Hong Kong Lands Dept 2D Vector Style Converter.
 *
 * 1. Classifies pixels into ocean (blue), mountain (green), buildable land (white/light), road/coast (dark).
 * 2. Generates clean GeoJSON layers anchored to Hong Kong Island's 17km bounding box.
 * 3. Optionally generates procedural Hong Kong-style arterial streets + building footprints
 *    inside buildable land so the custom island looks like an authentic Lands Dept 2D map!
 */

window.MapConverter = (() => {
  if (window.pdfjsLib) {
    window.pdfjsLib.GlobalWorkerOptions.workerSrc =
      "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
  }

  const HK_BOUNDS = {
    minLng: 114.115,
    maxLng: 114.255,
    minLat: 22.210,
    maxLat: 22.305,
  };

  function classifyPixel(r, g, b) {
    if (r < 70 && g < 70 && b < 70) return "road";
    if (b > r + 25 && b > g + 10) return "ocean";
    if (g > r + 18 && g > b + 12) return "mountain";
    if (r > 165 && g > 165 && b > 155) return "land";
    return "land";
  }

  async function fileToCanvas(file, maxDim = 900) {
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");

    if (file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")) {
      if (!window.pdfjsLib) {
        throw new Error("PDF.js 尚未載入，請確認網路連線或改上傳 PNG/JPEG。");
      }
      const arrayBuf = await file.arrayBuffer();
      const pdf = await window.pdfjsLib.getDocument({ data: arrayBuf }).promise;
      const page = await pdf.getPage(1);
      const vp0 = page.getViewport({ scale: 1 });
      const scale = Math.min(2.5, maxDim / Math.max(vp0.width, vp0.height));
      const viewport = page.getViewport({ scale });
      canvas.width = Math.round(viewport.width);
      canvas.height = Math.round(viewport.height);
      await page.render({ canvasContext: ctx, viewport }).promise;
      return canvas;
    }

    const url = URL.createObjectURL(file);
    try {
      const img = await new Promise((resolve, reject) => {
        const i = new Image();
        i.onload = () => resolve(i);
        i.onerror = reject;
        i.src = url;
      });
      const ratio = Math.min(1, maxDim / Math.max(img.width, img.height));
      canvas.width = Math.max(1, Math.round(img.width * ratio));
      canvas.height = Math.max(1, Math.round(img.height * ratio));
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      return canvas;
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  function canvasToGeoJSON(canvas, gridCols = 120, addUrbanBlocks = true) {
    const w = canvas.width;
    const h = canvas.height;
    const gridRows = Math.max(20, Math.round((h / w) * gridCols));

    const small = document.createElement("canvas");
    small.width = gridCols;
    small.height = gridRows;
    const sctx = small.getContext("2d");
    sctx.drawImage(canvas, 0, 0, gridCols, gridRows);
    const data = sctx.getImageData(0, 0, gridCols, gridRows).data;

    const grid = [];
    const counts = { ocean: 0, land: 0, mountain: 0, road: 0, buildings: 0 };
    for (let y = 0; y < gridRows; y++) {
      const row = [];
      for (let x = 0; x < gridCols; x++) {
        const idx = (y * gridCols + x) * 4;
        const cls = classifyPixel(data[idx], data[idx + 1], data[idx + 2]);
        counts[cls]++;
        row.push(cls);
      }
      grid.push(row);
    }

    const dLng = (HK_BOUNDS.maxLng - HK_BOUNDS.minLng) / gridCols;
    const dLat = (HK_BOUNDS.maxLat - HK_BOUNDS.minLat) / gridRows;
    const features = [];

    // 1. Land, mountain, drawn roads (run-length merged)
    for (let y = 0; y < gridRows; y++) {
      let x = 0;
      while (x < gridCols) {
        const cls = grid[y][x];
        let xEnd = x + 1;
        while (xEnd < gridCols && grid[y][xEnd] === cls) xEnd++;

        if (cls !== "ocean") {
          const lng0 = HK_BOUNDS.minLng + x * dLng;
          const lng1 = HK_BOUNDS.minLng + xEnd * dLng;
          const latTop = HK_BOUNDS.maxLat - y * dLat;
          const latBot = HK_BOUNDS.maxLat - (y + 1) * dLat;
          features.push({
            type: "Feature",
            properties: { kind: cls },
            geometry: {
              type: "Polygon",
              coordinates: [[[lng0, latTop], [lng1, latTop], [lng1, latBot], [lng0, latBot], [lng0, latTop]]],
            },
          });
        }
        x = xEnd;
      }
    }

    // 2. Procedural HK-style street grid + building footprints inside buildable land
    if (addUrbanBlocks) {
      for (let y = 1; y < gridRows - 1; y++) {
        for (let x = 1; x < gridCols - 1; x++) {
          if (grid[y][x] !== "land") continue;
          // Ensure cell is surrounded by land (interior urban lot)
          if (grid[y - 1][x] !== "land" || grid[y + 1][x] !== "land" || grid[y][x - 1] !== "land" || grid[y][x + 1] !== "land") {
            continue;
          }
          const isMajorStreet = (x % 6 === 0) || (y % 6 === 0);
          const lng0 = HK_BOUNDS.minLng + x * dLng;
          const lng1 = HK_BOUNDS.minLng + (x + 1) * dLng;
          const latTop = HK_BOUNDS.maxLat - y * dLat;
          const latBot = HK_BOUNDS.maxLat - (y + 1) * dLat;

          if (isMajorStreet) {
            features.push({
              type: "Feature",
              properties: { kind: "gen_road" },
              geometry: {
                type: "LineString",
                coordinates: (x % 6 === 0)
                  ? [[(lng0 + lng1) / 2, latTop], [(lng0 + lng1) / 2, latBot]]
                  : [[lng0, (latTop + latBot) / 2], [lng1, (latTop + latBot) / 2]],
              },
            });
          } else if (((x * 31 + y * 17) % 5) !== 0) {
            // Building footprint inset inside the lot
            const padX = dLng * 0.16;
            const padY = dLat * 0.16;
            counts.buildings++;
            features.push({
              type: "Feature",
              properties: { kind: "building" },
              geometry: {
                type: "Polygon",
                coordinates: [[
                  [lng0 + padX, latTop - padY],
                  [lng1 - padX, latTop - padY],
                  [lng1 - padX, latBot + padY],
                  [lng0 + padX, latBot + padY],
                  [lng0 + padX, latTop - padY],
                ]],
              },
            });
          }
        }
      }
    }

    return {
      geojson: { type: "FeatureCollection", features },
      stats: { gridCols, gridRows, featureCount: features.length, counts },
    };
  }

  /**
   * Hong Kong Lands Department 2D Cartographic Style JSON for custom GeoJSON.
   */
  function buildHKStyleForCustomGeoJSON(geojson) {
    return {
      version: 8,
      name: "Agent World HK Lands Dept 2D Style",
      sources: {
        "custom-island": { type: "geojson", data: geojson },
      },
      layers: [
        {
          id: "hk-ocean-bg",
          type: "background",
          paint: { "background-color": "#aad3df" }, // HK Harbour blue
        },
        {
          id: "hk-buildable-land",
          type: "fill",
          source: "custom-island",
          filter: ["==", ["get", "kind"], "land"],
          paint: { "fill-color": "#f4f2ea", "fill-outline-color": "#dcd6c4" },
        },
        {
          id: "hk-country-park",
          type: "fill",
          source: "custom-island",
          filter: ["==", ["get", "kind"], "mountain"],
          paint: { "fill-color": "#cde3b4", "fill-outline-color": "#b4cf97" },
        },
        {
          id: "hk-buildings",
          type: "fill",
          source: "custom-island",
          filter: ["==", ["get", "kind"], "building"],
          paint: { "fill-color": "#e2dcd0", "fill-outline-color": "#bfb7a6" },
        },
        {
          id: "hk-gen-roads-casing",
          type: "line",
          source: "custom-island",
          filter: ["==", ["get", "kind"], "gen_road"],
          paint: { "line-color": "#c8a96e", "line-width": 4 },
        },
        {
          id: "hk-gen-roads-inner",
          type: "line",
          source: "custom-island",
          filter: ["==", ["get", "kind"], "gen_road"],
          paint: { "line-color": "#fff4cc", "line-width": 2.4 },
        },
        {
          id: "hk-roads-and-coast",
          type: "fill",
          source: "custom-island",
          filter: ["==", ["get", "kind"], "road"],
          paint: { "fill-color": "#f6c96b", "fill-outline-color": "#b8872c" },
        },
      ],
    };
  }

  async function convertFile(file, gridCols = 120, addUrbanBlocks = true) {
    const canvas = await fileToCanvas(file);
    return canvasToGeoJSON(canvas, gridCols, addUrbanBlocks);
  }

  return { convertFile, buildHKStyleForCustomGeoJSON, HK_BOUNDS };
})();
