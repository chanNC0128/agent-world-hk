"""Automated tests verifying Core Kernel, all 6 DLC packs, JSON safety, and FastAPI handlers."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

import server.app as server_app
from kernel.world import World
from server.persistence import load_world_file, save_world_file
from server.app import (
    CustomMapPayload,
    EmergencyDispatchRequest,
    IncidentRequest,
    MiroFishRequest,
    ObserveWorkRequest,
    PackToggleRequest,
    PhoneMessageRequest,
    PoliceCheckIdRequest,
    PolicyToggleRequest,
    RoadRequest,
    StepRequest,
    TaxiHailRequest,
    WeatherSetRequest,
    WriteBookRequest,
    ZoneRequest,
    get_citizen_phone,
    get_identity_dossier,
    get_natural_work_detail,
    get_natural_works,
    health,
    load_custom_map,
    post_emergency_dispatch,
    post_export,
    post_gov_policy,
    post_incident,
    post_mirofish_predict,
    post_observe_natural_work,
    post_packs,
    post_phone_message,
    post_police_check_id,
    post_road,
    post_save,
    post_step,
    post_taxi_hail,
    post_time_policy,
    post_weather_set,
    post_write_book,
    post_zone,
    save_custom_map,
    TimePolicyRequest,
)


@pytest.fixture(autouse=True)
def isolate_runtime_save_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep pytest isolated from the user's live data/world_save.json."""
    monkeypatch.setattr(server_app.runtime, "save_path", tmp_path / "test_world_save.json")


def test_kernel_runs_with_zero_packs() -> None:
    world = World(seed=1, n_agents=5, enabled_packs=[])
    assert world.active_pack_ids == []
    assert world.agents == []
    world.run(10)
    assert world.clock.tick_count == 10


def test_core_life_without_economy_has_no_economy_ext() -> None:
    world = World(seed=7, n_agents=8, enabled_packs=["core_life"])
    assert world.active_pack_ids == ["core_life"]
    assert len(world.agents) == 8
    world.run(20)
    for agent in world.agents:
        assert "core_life" in agent.ext
        assert "economy_basic" not in agent.ext


def test_all_sixteen_dlcs_hk_island_and_kowloon() -> None:
    world = World(seed=42, n_agents=100)
    for expected in (
        "core_life",
        "economy_basic",
        "zoning_city",
        "transport_sim",
        "npc_gta_ai",
        "ai_department",
        "hk_law",
        "hk_police",
        "hk_taxi",
        "citizen_phone",
        "citizen_identity",
        "mirofish_oracle",
        "hk_weather",
        "hk_emergency",
        "hk_finance",
        "hk_media",
    ):
        assert expected in world.active_pack_ids

    # 28 real OSM road edges (HK Island + Red Tunnel + Western Tunnel + Kowloon)
    edges = world.world_ext["core_life"]["road_edges_geom"]
    assert len(edges) == 28
    assert max(len(e["points"]) for e in edges) > 100

    world.run(30)
    snap = world.snapshot()
    encoded = json.dumps(snap, ensure_ascii=False)
    assert len(encoded) > 2000
    assert len(snap["agents"]) == 100
    assert snap["world_ext"]["transport_sim"]["total_ridership"] > 0
    assert any(v["mode"] == "ferry" for v in snap["world_ext"]["transport_sim"]["vehicles"])
    assert any(v["mode"] == "minibus" for v in snap["world_ext"]["transport_sim"]["vehicles"])
    assert len(snap["world_ext"]["hk_taxi"]["taxis"]) == 13
    assert len(snap["world_ext"]["hk_police"]["units"]) == 7
    assert len(snap["world_ext"]["hk_emergency"]["units"]) == 5
    assert snap["world_ext"]["hk_finance"]["min_wage_hkd"] == 43.1
    assert len(snap["world_ext"]["hk_media"]["headlines"]) >= 1


def test_identity_hkid_police_check_mirofish_and_typhoon_t8() -> None:
    post_packs(
        PackToggleRequest(
            enabled_packs=[
                "core_life",
                "economy_basic",
                "transport_sim",
                "hk_law",
                "hk_police",
                "citizen_identity",
                "mirofish_oracle",
                "hk_weather",
            ],
            seed=42,
            n_agents=20,
        )
    )
    # 1. Full God-View dossier has public HKID + hidden talents & relationships
    dossier = get_identity_dossier("AG-001")
    assert dossier["ok"] is True
    assert "(" in dossier["public_hkid"]["hkid"]
    assert dossier["hidden_profile"]["agent_visible"] is False
    assert len(dossier["hidden_profile"]["talents"]) == 10
    assert len(dossier["hidden_profile"]["relationships"]) >= 1

    # 2. Police ID Check returns ONLY public_hkid (never hidden_profile)
    chk = post_police_check_id(PoliceCheckIdRequest(agent_id="AG-001"))
    assert chk["ok"] is True
    assert "public_hkid" in chk
    assert "hidden_profile" not in chk

    # 3. MiroFish prediction adds probability-weighted events to the live pool
    mf = post_mirofish_predict(MiroFishRequest(seed="維多利亞公園舉辦亞洲獨立電影與AI創作節", use_local_llm=False))
    assert mf["ok"] is True
    assert len(mf["run"]["predicted_events"]) >= 3

    # 4. Typhoon Signal No. 8 (T8) suspends buses/trams/minibuses/Star Ferry while MTR & HKEX keep running!
    post_weather_set(WeatherSetRequest(code="T8"))
    st = post_step(StepRequest(ticks=2))
    vehicles = st["world_ext"]["transport_sim"]["vehicles"]
    surface = [v for v in vehicles if v["mode"] in ("bus", "tram", "minibus", "ferry")]
    trains = [v for v in vehicles if v["mode"] == "train"]
    assert all(v["status"] == "suspended_t8" for v in surface)
    assert all(v["status"] != "suspended_t8" for v in trains)


def test_999_emergency_and_octopus_and_hkex_typhoon_trading() -> None:
    post_packs(
        PackToggleRequest(
            enabled_packs=["core_life", "economy_basic", "hk_weather", "hk_emergency", "hk_finance", "hk_media", "citizen_phone"],
            seed=42,
            n_agents=15,
        )
    )
    post_weather_set(WeatherSetRequest(code="T8"))
    st = post_step(StepRequest(ticks=3))
    assert "打風不停市" in st["world_ext"]["hk_finance"]["market_status"]

    em = post_emergency_dispatch(EmergencyDispatchRequest(call_id="fire_alarm"))
    assert em["ok"] is True
    assert em["call"]["kind"] == "fire_truck"

    ph = get_citizen_phone("AG-001")
    assert ph["ok"] is True
    assert "octopus_hkd" in ph["octopus"]


def test_citizen_phone_and_black_taxi_app_hail() -> None:
    post_packs(
        PackToggleRequest(
            enabled_packs=["core_life", "economy_basic", "hk_taxi", "citizen_phone"],
            seed=42,
            n_agents=10,
        )
    )
    phone = get_citizen_phone("AG-001")
    assert phone["ok"] is True
    assert len(phone["calendar"]) >= 1
    assert len(phone["black_taxis"]) == 5

    msg_res = post_phone_message(PhoneMessageRequest(sender_id="AG-001", receiver_id="AG-002", text="等下中環見！"))
    assert msg_res["ok"] is True
    assert len(msg_res["phone"]["messages"]) >= 2

    hail_res = post_taxi_hail(TaxiHailRequest(agent_id="AG-001", dest_node="cwb"))
    assert hail_res["ok"] is True
    assert hail_res["order"]["taxi_id"].startswith("BLK-")
    post_step(StepRequest(ticks=15))


def test_cities_skylines_roads_zones_gta_and_llm_book() -> None:
    assert health()["ok"] is True
    post_packs(
        PackToggleRequest(
            enabled_packs=["core_life", "economy_basic", "zoning_city", "transport_sim", "npc_gta_ai", "ai_department"],
            seed=42,
            n_agents=10,
        )
    )
    post_step(StepRequest(ticks=8))

    # Build a road & place a zone (Cities: Skylines)
    road_res = post_road(RoadRequest(name="測試海濱大道", road_type="arterial", points=[[114.15, 22.28], [114.18, 22.28]]))
    assert road_res["ok"] is True
    zone_res = post_zone(ZoneRequest(kind="entertainment", name="西九電影區", lng=114.16, lat=22.28))
    assert zone_res["ok"] is True

    # Trigger GTA street incident
    inc_res = post_incident(IncidentRequest(stimulus_id="film_crew"))
    assert inc_res["ok"] is True
    assert inc_res["incident"]["stimulus_id"] == "film_crew"

    # Have a citizen write a book via AI Department (gracefully falls back if Ollama isn't running)
    book_res = post_write_book(WriteBookRequest(provider="ollama", model="qwen2.5:7b"))
    assert book_res["ok"] is True
    book_path = Path(book_res["book"]["path"])
    assert book_path.is_file()
    assert "# " in book_res["book"]["full_text"]

    # Custom map & snapshot export
    assert save_custom_map(CustomMapPayload(geojson={"type": "FeatureCollection", "features": []}))["saved"] is True
    assert load_custom_map()["exists"] is True
    assert Path(post_export()["path"]).is_file()


def test_twenty_dlcs_hk_housing_culture_gov_and_first_natural_work() -> None:
    world = World(seed=42, n_agents=100)
    for new_pack in ("hk_housing", "hk_daily_culture", "hk_government", "natural_creation"):
        assert new_pack in world.active_pack_ids
    assert len(world.active_pack_ids) >= 20

    # Verify independent DLC isolation (natural_creation works with ONLY core_life)
    minimal = World(seed=9, n_agents=10, enabled_packs=["core_life", "natural_creation"])
    assert minimal.active_pack_ids == ["core_life", "natural_creation"]
    minimal.run(25)
    assert json.dumps(minimal.snapshot(), ensure_ascii=False)

    # Full 20-DLC live HK simulation via FastAPI runtime
    post_packs(PackToggleRequest(enabled_packs=world.active_pack_ids, seed=42, n_agents=100))

    # Toggle authentic HK policies: BHU subsidy & Consumption Voucher
    bhu_before = get_natural_works()
    assert bhu_before["ok"] is True
    p_res = post_gov_policy(PolicyToggleRequest(policy_id="consumption_voucher", enabled=True))
    assert p_res["ok"] is True
    assert p_res["state"]["world_ext"]["hk_government"]["subsidies_paid_hkd"] >= 50000.0
    p_bhu = post_gov_policy(PolicyToggleRequest(policy_id="bhu_subsidy", enabled=True))
    assert p_bhu["ok"] is True
    assert p_bhu["state"]["world_ext"]["hk_housing"]["bhu_subsidy_active"] is True

    # Observe real Hong Kong city naturally until the VERY FIRST natural creative work emerges!
    obs = post_observe_natural_work(ObserveWorkRequest(max_ticks=260, target_count=1))
    assert obs["ok"] is True
    assert obs["produced"] is True
    first = obs["first_natural_work"]
    assert first is not None
    assert first["is_first"] is True
    assert len(first["sparks"]) >= 3
    assert len(first["full_text"]) > 200
    assert Path(first["path"]).is_file()

    # Check detail endpoint and verify organic reader reviews emerge after a few more ticks
    detail = get_natural_work_detail(first["id"])
    assert detail["ok"] is True
    assert detail["work"]["title"] == first["title"]

    st_after = post_step(StepRequest(ticks=18))
    headlines = st_after["world_ext"]["hk_media"]["headlines"]
    assert any("全城首作" in h["title"] or first["title"] in h["title"] for h in headlines)
    assert st_after["world_ext"]["hk_daily_culture"]["total_visits"] > 0
    assert st_after["world_ext"]["hk_housing"]["ccl_index"] > 0
    assert len(st_after["world_ext"]["hk_government"]["ae_waits"]) == 3
    assert len(st_after["world_ext"]["natural_creation"]["recent_reviews"]) >= 1


def test_world_persistence_pause_resume_and_offline_continue(tmp_path: Path) -> None:
    save_file = tmp_path / "hk_save.json"

    # 1. Run 24 ticks of real 20-DLC Hong Kong and save in pause_on_close mode
    w1 = World(seed=42, n_agents=40)
    w1.run(24)
    a0_before = (w1.agents[0].location_id, w1.agents[0].lng, w1.agents[0].lat, w1.agents[0].action)
    hsi_before = w1.world_ext["hk_finance"]["hsi_index"]
    ccl_before = w1.world_ext["hk_housing"]["ccl_index"]
    save_world_file(save_file, w1, time_policy="pause_on_close", interval_sec=1.0, was_running=False)

    # Reload in pause_on_close: exact same tick, citizen position, activity, HSI & CCL!
    loaded_pause = load_world_file(save_file)
    assert loaded_pause is not None
    w2 = loaded_pause["world"]
    assert loaded_pause["running"] is False
    assert loaded_pause["offline_summary"] is None
    assert w2.clock.tick_count == 24
    assert (w2.agents[0].location_id, w2.agents[0].lng, w2.agents[0].lat, w2.agents[0].action) == a0_before
    assert w2.world_ext["hk_finance"]["hsi_index"] == hsi_before
    assert w2.world_ext["hk_housing"]["ccl_index"] == ccl_before

    # Verify continuing simulation works cleanly after in-place restore (all closures intact!)
    w2.run(10)
    assert w2.clock.tick_count == 34

    # 2. Simulate offline passage of 12 seconds in continue_offline mode
    save_world_file(save_file, w2, time_policy="continue_offline", interval_sec=1.0, was_running=True)
    raw = json.loads(save_file.read_text(encoding="utf-8"))
    raw["saved_at_epoch"] = time.time() - 12.5
    save_file.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    loaded_cont = load_world_file(save_file)
    assert loaded_cont is not None
    assert loaded_cont["running"] is True
    assert loaded_cont["offline_summary"] is not None
    assert loaded_cont["offline_summary"]["catchup_ticks"] >= 10
    assert loaded_cont["world"].clock.tick_count == 34 + loaded_cont["offline_summary"]["catchup_ticks"]

    # 3. Verify FastAPI endpoints for time policy & manual save
    res_pol = post_time_policy(TimePolicyRequest(time_policy="continue_offline"))
    assert res_pol["ok"] is True
    assert res_pol["time_policy"] == "continue_offline"
    assert res_pol["running"] is True
    res_save = post_save()
    assert res_save["ok"] is True
