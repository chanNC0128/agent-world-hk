"""FastAPI application for Agent World (Cities: Skylines HUD + Transport + GTA NPC + Local LLM)."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from kernel.world import World
from server.persistence import VALID_POLICIES, load_world_file, save_world_file
from server.vault_export import export_daily_snapshot

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
DATA_DIR = ROOT / "data"
CUSTOM_MAP_PATH = DATA_DIR / "custom_map.geojson"
EXPORT_DIR = DATA_DIR / "exports"
WORLD_SAVE_PATH = DATA_DIR / "world_save.json"


class SimRuntime:
    def __init__(self, save_path: Path | None = None) -> None:
        self.save_path = save_path or WORLD_SAVE_PATH
        self.time_policy: str = "pause_on_close"  # pause_on_close | continue_offline
        self.running = False
        self.interval_sec = 1.0
        self.last_saved_at: str = ""
        self.offline_summary: dict[str, Any] | None = None
        self._ticks_since_save = 0

        loaded = load_world_file(self.save_path)
        if loaded is not None:
            self.world: World = loaded["world"]
            self.time_policy = loaded["time_policy"]
            self.interval_sec = loaded["interval_sec"]
            self.running = loaded["running"]
            self.last_saved_at = loaded["saved_at_iso"]
            self.offline_summary = loaded["offline_summary"]
            if self.offline_summary:
                self.save()
        else:
            self.world = World(seed=42, n_agents=100)

    def save(self) -> dict[str, Any]:
        info = save_world_file(
            self.save_path,
            self.world,
            time_policy=self.time_policy,
            interval_sec=self.interval_sec,
            was_running=self.running,
        )
        self.last_saved_at = info["saved_at_iso"]
        self._ticks_since_save = 0
        return info

    def reload(self, seed: int | None = None, n_agents: int | None = None, enabled_packs: list[str] | None = None) -> None:
        self.world = World(
            seed=self.world.seed if seed is None else seed,
            n_agents=self.world.n_agents if n_agents is None else n_agents,
            enabled_packs=self.world.active_pack_ids if enabled_packs is None else enabled_packs,
        )
        self.offline_summary = None

    def reset_fresh(self) -> None:
        self.running = False
        self.offline_summary = None
        self.world = World(seed=42, n_agents=100)
        if self.save_path.is_file():
            self.save_path.unlink()
        self.last_saved_at = ""


runtime = SimRuntime()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async def loop() -> None:
        while True:
            await asyncio.sleep(runtime.interval_sec)
            if runtime.running:
                runtime.world.step()
                runtime._ticks_since_save += 1
                if runtime._ticks_since_save >= 4:
                    runtime.save()

    task = asyncio.create_task(loop())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    try:
        runtime.save()
    except Exception:
        pass


app = FastAPI(title="Agent World", version="0.3.0", lifespan=lifespan)


@app.middleware("http")
async def no_cache_web_assets(request: Request, call_next):
    response = await call_next(request)
    p = request.url.path
    if p == "/" or p.endswith((".html", ".js", ".css")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


class StepRequest(BaseModel):
    ticks: int = 1


class PackToggleRequest(BaseModel):
    enabled_packs: list[str]
    seed: int | None = None
    n_agents: int | None = None


class SpeedRequest(BaseModel):
    interval_sec: float = 1.0


class CustomMapPayload(BaseModel):
    geojson: dict[str, Any]
    meta: dict[str, Any] = {}


class RoadRequest(BaseModel):
    name: str = ""
    road_type: str = "avenue"
    points: list[list[float]]


class ZoneRequest(BaseModel):
    kind: str = "residential"
    name: str = ""
    lng: float
    lat: float
    radius_m: int = 260


class IncidentRequest(BaseModel):
    stimulus_id: str | None = None
    location_id: str | None = None


class WriteBookRequest(BaseModel):
    agent_id: str | None = None
    provider: str = "ollama"
    model: str = "qwen2.5:7b"
    genre: str = "香港都市微小說"


class LawToggleRequest(BaseModel):
    law_id: str
    enabled: bool


class TaxiHailRequest(BaseModel):
    agent_id: str
    dest_node: str


class PhoneMessageRequest(BaseModel):
    sender_id: str
    receiver_id: str
    text: str


class PoliceCheckIdRequest(BaseModel):
    agent_id: str


class MiroFishRequest(BaseModel):
    seed: str
    use_local_llm: bool = False
    model: str = "qwen2.5:7b"


class WeatherSetRequest(BaseModel):
    code: str


class EmergencyDispatchRequest(BaseModel):
    call_id: str | None = None
    node_id: str | None = None


class PolicyToggleRequest(BaseModel):
    policy_id: str
    enabled: bool


class ObserveWorkRequest(BaseModel):
    max_ticks: int = 240
    target_count: int | None = None


class TimePolicyRequest(BaseModel):
    time_policy: str


class PackActionRequest(BaseModel):
    params: dict[str, Any] = {}


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "active_packs": runtime.world.active_pack_ids, "time_policy": runtime.time_policy}


@app.get("/api/state")
def get_state() -> dict[str, Any]:
    snap = runtime.world.snapshot()
    snap["running"] = runtime.running
    snap["interval_sec"] = runtime.interval_sec
    snap["has_custom_map"] = CUSTOM_MAP_PATH.is_file()
    snap["time_policy"] = runtime.time_policy
    snap["last_saved_at"] = runtime.last_saved_at
    snap["has_save"] = runtime.save_path.is_file()
    snap["offline_summary"] = runtime.offline_summary
    return snap


@app.post("/api/step")
def post_step(req: StepRequest) -> dict[str, Any]:
    ticks = max(1, min(200, req.ticks))
    runtime.world.run(ticks)
    runtime.save()
    return get_state()


@app.post("/api/play")
def post_play() -> dict[str, Any]:
    runtime.running = True
    runtime.save()
    return {"running": True, "time_policy": runtime.time_policy}


@app.post("/api/pause")
def post_pause() -> dict[str, Any]:
    runtime.running = False
    runtime.save()
    return {"running": False, "last_saved_at": runtime.last_saved_at}


@app.post("/api/speed")
def post_speed(req: SpeedRequest) -> dict[str, Any]:
    runtime.interval_sec = max(0.15, min(5.0, req.interval_sec))
    runtime.save()
    return {"interval_sec": runtime.interval_sec}


@app.post("/api/time-policy")
def post_time_policy(req: TimePolicyRequest) -> dict[str, Any]:
    if req.time_policy not in VALID_POLICIES:
        raise HTTPException(status_code=400, detail=f"不支援的時間模式：{req.time_policy}")
    runtime.time_policy = req.time_policy
    if req.time_policy == "continue_offline":
        runtime.running = True
    info = runtime.save()
    return {"ok": True, "time_policy": runtime.time_policy, "running": runtime.running, "save": info, "state": get_state()}


@app.post("/api/save")
def post_save() -> dict[str, Any]:
    info = runtime.save()
    return {"ok": True, "save": info}


@app.post("/api/reset")
def post_reset() -> dict[str, Any]:
    runtime.reset_fresh()
    return {"ok": True, "state": get_state()}


@app.post("/api/packs")
def post_packs(req: PackToggleRequest) -> dict[str, Any]:
    runtime.running = False
    runtime.reload(seed=req.seed, n_agents=req.n_agents, enabled_packs=req.enabled_packs)
    return get_state()


@app.post("/api/packs/{pack_id}/action/{action_name}")
def post_pack_action(pack_id: str, action_name: str, req: PackActionRequest) -> dict[str, Any]:
    """Generic Drop-in DLC action dispatcher: new DLCs never need to edit server/app.py!"""
    ext = runtime.world.world_ext.get(pack_id)
    if not isinstance(ext, dict) or "_actions" not in ext:
        raise HTTPException(status_code=404, detail=f"DLC '{pack_id}' 未啟用或未提供 _actions")
    fn = ext["_actions"].get(action_name)
    if not callable(fn):
        raise HTTPException(status_code=404, detail=f"DLC '{pack_id}' 找不到動作 '{action_name}'")
    try:
        result = fn(**req.params)
    except TypeError as exc:
        raise HTTPException(status_code=400, detail=f"參數格式錯誤：{exc}") from exc
    runtime.save()
    return {"ok": True, "pack_id": pack_id, "action": action_name, "result": result, "state": get_state()}


@app.get("/api/packs/web-plugins")
def get_pack_web_plugins() -> dict[str, Any]:
    """List active DLCs that ship a drop-in frontend `web.js` plugin."""
    plugins = []
    for pid in runtime.world.active_pack_ids:
        manifest = runtime.world.available_packs.get(pid)
        if manifest and manifest.has_web_plugin:
            plugins.append(
                {
                    "id": pid,
                    "name": manifest.name,
                    "version": manifest.version,
                    "script_url": f"/pack-assets/{pid}/web.js",
                    "has_css": (manifest.path / "web.css").is_file(),
                    "css_url": f"/pack-assets/{pid}/web.css",
                }
            )
    return {"ok": True, "plugins": plugins}


@app.get("/pack-assets/{pack_id}/{asset_path:path}")
def get_pack_web_asset(pack_id: str, asset_path: str):
    """Safely serve ONLY frontend assets (web.js, web.css, or web/*) for a registered DLC."""
    manifest = runtime.world.available_packs.get(pack_id)
    if not manifest:
        raise HTTPException(status_code=404, detail="找不到該 DLC")
    clean = asset_path.lstrip("/").replace("\\", "/")
    allowed = clean in ("web.js", "web.css") or clean.startswith("web/")
    if not allowed or ".." in clean.split("/"):
        raise HTTPException(status_code=403, detail="僅允許存取 DLC 前端資源（web.js / web.css / web/*）")
    target = (manifest.path / clean).resolve()
    pack_root = manifest.path.resolve()
    if pack_root not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="找不到前端資源檔")
    return FileResponse(target, headers={"Cache-Control": "no-store"})


@app.post("/api/city/road")
def post_road(req: RoadRequest) -> dict[str, Any]:
    zoning = runtime.world.world_ext.get("zoning_city")
    if not zoning or "_actions" not in zoning:
        raise HTTPException(status_code=400, detail="zoning_city DLC 未啟用")
    road = zoning["_actions"]["add_road"](req.name, req.road_type, req.points)
    return {"ok": True, "road": road, "state": get_state()}


@app.post("/api/city/zone")
def post_zone(req: ZoneRequest) -> dict[str, Any]:
    zoning = runtime.world.world_ext.get("zoning_city")
    if not zoning or "_actions" not in zoning:
        raise HTTPException(status_code=400, detail="zoning_city DLC 未啟用")
    zone = zoning["_actions"]["add_zone"](req.kind, req.name, req.lng, req.lat, req.radius_m)
    return {"ok": True, "zone": zone, "state": get_state()}


@app.post("/api/gta/incident")
def post_incident(req: IncidentRequest) -> dict[str, Any]:
    gta = runtime.world.world_ext.get("npc_gta_ai")
    if not gta or "_actions" not in gta:
        raise HTTPException(status_code=400, detail="npc_gta_ai DLC 未啟用")
    incident = gta["_actions"]["trigger_incident"](req.stimulus_id, req.location_id)
    return {"ok": True, "incident": incident, "state": get_state()}


@app.get("/api/ai/models")
def get_ai_models() -> dict[str, Any]:
    ai = runtime.world.world_ext.get("ai_department")
    if not ai or "_actions" not in ai:
        return {"ok": False, "error": "ai_department DLC 未啟用"}
    return {"ok": True, "providers": ai["_actions"]["detect_models"]()}


@app.post("/api/ai/write-book")
def post_write_book(req: WriteBookRequest) -> dict[str, Any]:
    ai = runtime.world.world_ext.get("ai_department")
    if not ai or "_actions" not in ai:
        raise HTTPException(status_code=400, detail="ai_department DLC 未啟用")
    result = ai["_actions"]["write_book"](
        agent_id=req.agent_id,
        provider=req.provider,
        model=req.model,
        genre=req.genre,
    )
    return {**result, "state": get_state()}


@app.post("/api/law/toggle")
def post_law_toggle(req: LawToggleRequest) -> dict[str, Any]:
    law_ext = runtime.world.world_ext.get("hk_law")
    if not law_ext or "_actions" not in law_ext:
        raise HTTPException(status_code=400, detail="hk_law DLC 未啟用")
    updated = law_ext["_actions"]["toggle_law"](req.law_id, req.enabled)
    if not updated:
        raise HTTPException(status_code=404, detail="找不到該法例")
    return {"ok": True, "law": updated, "state": get_state()}


@app.post("/api/taxi/hail")
def post_taxi_hail(req: TaxiHailRequest) -> dict[str, Any]:
    taxi_ext = runtime.world.world_ext.get("hk_taxi")
    if not taxi_ext or "_actions" not in taxi_ext:
        raise HTTPException(status_code=400, detail="hk_taxi DLC 未啟用")
    res = taxi_ext["_actions"]["hail_black_taxi"](req.agent_id, req.dest_node)
    return {**res, "state": get_state()}


@app.get("/api/phone/{agent_id}")
def get_citizen_phone(agent_id: str) -> dict[str, Any]:
    phone_ext = runtime.world.world_ext.get("citizen_phone")
    if not phone_ext or "_actions" not in phone_ext:
        raise HTTPException(status_code=400, detail="citizen_phone DLC 未啟用")
    return phone_ext["_actions"]["get_phone_view"](agent_id)


@app.post("/api/phone/message")
def post_phone_message(req: PhoneMessageRequest) -> dict[str, Any]:
    phone_ext = runtime.world.world_ext.get("citizen_phone")
    if not phone_ext or "_actions" not in phone_ext:
        raise HTTPException(status_code=400, detail="citizen_phone DLC 未啟用")
    res = phone_ext["_actions"]["send_message"](req.sender_id, req.receiver_id, req.text)
    return {**res, "phone": phone_ext["_actions"]["get_phone_view"](req.sender_id)}


@app.get("/api/identity/{agent_id}")
def get_identity_dossier(agent_id: str) -> dict[str, Any]:
    id_ext = runtime.world.world_ext.get("citizen_identity")
    if not id_ext or "_actions" not in id_ext:
        raise HTTPException(status_code=400, detail="citizen_identity DLC 未啟用")
    return id_ext["_actions"]["get_full_dossier"](agent_id)


@app.post("/api/police/check-id")
def post_police_check_id(req: PoliceCheckIdRequest) -> dict[str, Any]:
    pol_ext = runtime.world.world_ext.get("hk_police")
    if not pol_ext or "_actions" not in pol_ext:
        raise HTTPException(status_code=400, detail="hk_police DLC 未啟用")
    res = pol_ext["_actions"]["check_citizen_id"](req.agent_id, "中區巡邏警員")
    return {**res, "state": get_state()}


@app.post("/api/mirofish/predict")
def post_mirofish_predict(req: MiroFishRequest) -> dict[str, Any]:
    mf_ext = runtime.world.world_ext.get("mirofish_oracle")
    if not mf_ext or "_actions" not in mf_ext:
        raise HTTPException(status_code=400, detail="mirofish_oracle DLC 未啟用")
    res = mf_ext["_actions"]["run_prediction"](req.seed, req.use_local_llm, req.model)
    return {**res, "state": get_state()}


@app.post("/api/weather/set")
def post_weather_set(req: WeatherSetRequest) -> dict[str, Any]:
    w_ext = runtime.world.world_ext.get("hk_weather")
    if not w_ext or "_actions" not in w_ext:
        raise HTTPException(status_code=400, detail="hk_weather DLC 未啟用")
    updated = w_ext["_actions"]["set_weather"](req.code)
    return {"ok": True, "weather": updated, "state": get_state()}


@app.post("/api/weather/sync-hko")
def post_weather_sync_hko() -> dict[str, Any]:
    w_ext = runtime.world.world_ext.get("hk_weather")
    if not w_ext or "_actions" not in w_ext:
        raise HTTPException(status_code=400, detail="hk_weather DLC 未啟用")
    res = w_ext["_actions"]["sync_live_hko"]()
    return {**res, "state": get_state()}


@app.post("/api/emergency/dispatch")
def post_emergency_dispatch(req: EmergencyDispatchRequest) -> dict[str, Any]:
    em_ext = runtime.world.world_ext.get("hk_emergency")
    if not em_ext or "_actions" not in em_ext:
        raise HTTPException(status_code=400, detail="hk_emergency DLC 未啟用")
    res = em_ext["_actions"]["dispatch_emergency"](req.call_id, req.node_id)
    return {**res, "state": get_state()}


@app.post("/api/gov/policy")
def post_gov_policy(req: PolicyToggleRequest) -> dict[str, Any]:
    gov_ext = runtime.world.world_ext.get("hk_government")
    if not gov_ext or "_actions" not in gov_ext:
        raise HTTPException(status_code=400, detail="hk_government DLC 未啟用")
    updated = gov_ext["_actions"]["toggle_policy"](req.policy_id, req.enabled)
    if not updated:
        raise HTTPException(status_code=404, detail="找不到該政策")
    return {"ok": True, "policy": updated, "state": get_state()}


@app.get("/api/works")
def get_natural_works() -> dict[str, Any]:
    nc = runtime.world.world_ext.get("natural_creation")
    if not nc:
        return {"ok": False, "error": "natural_creation DLC 未啟用"}
    return {
        "ok": True,
        "clock": runtime.world.clock.to_dict(),
        "first_natural_work": nc.get("first_natural_work"),
        "total_works": nc.get("total_works", 0),
        "stage_counts": nc.get("stage_counts", {}),
        "active_creators": nc.get("active_creators", []),
        "works": nc.get("works", []),
        "recent_reviews": nc.get("recent_reviews", []),
    }


@app.get("/api/works/{work_id}")
def get_natural_work_detail(work_id: str) -> dict[str, Any]:
    nc = runtime.world.world_ext.get("natural_creation")
    if not nc or "_actions" not in nc:
        raise HTTPException(status_code=400, detail="natural_creation DLC 未啟用")
    work = nc["_actions"]["get_work"](work_id)
    if not work and nc.get("first_natural_work") and nc["first_natural_work"].get("id") == work_id:
        work = nc["first_natural_work"]
    if not work:
        raise HTTPException(status_code=404, detail="找不到該自然作品")
    return {"ok": True, "work": work}


@app.post("/api/works/observe")
def post_observe_natural_work(req: ObserveWorkRequest) -> dict[str, Any]:
    nc = runtime.world.world_ext.get("natural_creation")
    if not nc or "_actions" not in nc:
        raise HTTPException(status_code=400, detail="natural_creation DLC 未啟用")
    res = nc["_actions"]["observe_until_natural_work"](req.max_ticks, req.target_count)
    runtime.save()
    return {**res, "state": get_state()}


@app.post("/api/map/custom")
def save_custom_map(payload: CustomMapPayload) -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CUSTOM_MAP_PATH.write_text(json.dumps(payload.geojson, ensure_ascii=False), encoding="utf-8")
    return {"saved": True, "path": str(CUSTOM_MAP_PATH), "meta": payload.meta}


@app.get("/api/map/custom")
def load_custom_map() -> dict[str, Any]:
    if not CUSTOM_MAP_PATH.is_file():
        return {"exists": False, "geojson": None}
    return {"exists": True, "geojson": json.loads(CUSTOM_MAP_PATH.read_text(encoding="utf-8"))}


@app.post("/api/export/snapshot")
def post_export() -> dict[str, Any]:
    path = export_daily_snapshot(runtime.world.snapshot(), EXPORT_DIR)
    return {"exported": True, "path": str(path)}


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
