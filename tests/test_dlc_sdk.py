"""Universal Drop-in DLC SDK, CLI Scaffolding, Generic Action API & Security Audit Tests."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi import HTTPException

import server.app as server_app
from kernel.pack_loader import discover_packs
from server.app import (
    PackActionRequest,
    PackToggleRequest,
    get_pack_web_asset,
    get_pack_web_plugins,
    post_pack_action,
    post_packs,
)
from tools.dlc_cli import PACKS_DIR, cmd_new, validate_single_pack


@pytest.fixture(autouse=True)
def isolate_runtime_save(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server_app.runtime, "save_path", tmp_path / "sdk_test_save.json")


def test_template_dlc_is_ignored_and_every_installed_dlc_passes_audit() -> None:
    packs = discover_packs(PACKS_DIR)
    assert "_template_dlc" not in packs
    assert "my_sample_dlc" not in packs
    assert len(packs) >= 20

    for pid in packs:
        errors = validate_single_pack(pid, packs_dir=PACKS_DIR)
        assert errors == [], f"DLC '{pid}' failed audit: {errors}"


def test_generic_pack_action_api_and_asset_security() -> None:
    post_packs(
        PackToggleRequest(
            enabled_packs=["core_life", "hk_weather", "hk_government"],
            seed=42,
            n_agents=12,
        )
    )
    # Generic action dispatcher works without custom FastAPI routes
    res = post_pack_action("hk_weather", "set_weather", PackActionRequest(params={"code": "T3"}))
    assert res["ok"] is True
    assert res["result"]["code"] == "T3"

    # Unknown action cleanly returns 404
    with pytest.raises(HTTPException) as exc_info:
        post_pack_action("hk_weather", "nonexistent_action", PackActionRequest())
    assert exc_info.value.status_code == 404

    # Web plugins listing returns clean payload
    web_res = get_pack_web_plugins()
    assert web_res["ok"] is True
    assert isinstance(web_res["plugins"], list)

    # Security: serving backend plugin.py or path traversal must be blocked with 403
    with pytest.raises(HTTPException) as sec_py:
        get_pack_web_asset("hk_weather", "plugin.py")
    assert sec_py.value.status_code == 403

    with pytest.raises(HTTPException) as sec_trav:
        get_pack_web_asset("hk_weather", "../core_life/plugin.py")
    assert sec_trav.value.status_code == 403


def test_dlc_cli_scaffold_and_validate_in_isolated_temp_dir(tmp_path: Path) -> None:
    # Copy core_life into temp packs dir so the scaffolded DLC can depend on it cleanly
    temp_packs = tmp_path / "packs"
    shutil.copytree(PACKS_DIR / "core_life", temp_packs / "core_life")

    rc = cmd_new(
        pack_id="hk_happy_valley",
        name="跑馬地夜馬文化",
        author="Test Contributor",
        description="星期三夜馬社交與馬會公益",
        with_web=True,
        packs_dir=temp_packs,
    )
    assert rc == 0
    assert (temp_packs / "hk_happy_valley" / "manifest.json").is_file()
    assert (temp_packs / "hk_happy_valley" / "plugin.py").is_file()
    assert (temp_packs / "hk_happy_valley" / "web.js").is_file()

    # Validate newly scaffolded Drop-in DLC end-to-end!
    errors = validate_single_pack("hk_happy_valley", packs_dir=temp_packs)
    assert errors == []

    # Verify manifest detects web.js automatically
    found = discover_packs(temp_packs)
    assert found["hk_happy_valley"].has_web_plugin is True
    assert found["hk_happy_valley"].author == "Test Contributor"
