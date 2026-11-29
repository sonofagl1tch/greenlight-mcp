import json
from pathlib import Path

import pytest

from greenlight_mcp import server


@pytest.fixture(autouse=True)
def reset_server_singleton(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("GREENLIGHT_DRY_RUN", "true")
    monkeypatch.setenv("GREENLIGHT_ALLOWED_DIRS", str(tmp_path))
    server._client = None
    yield
    server._client = None


@pytest.mark.asyncio
async def test_mcp_list_children_and_create_complete_delete():
    children_resp = json.loads(await server.list_children())
    assert children_resp["mode"] == "mock/dry_run"
    assert len(children_resp["children"]) == 3

    create_resp = json.loads(
        await server.create_chore(
            title="Practice Music",
            description="20 minutes",
            amount=1.50,
            frequency="daily",
            chore_type="pay_per_chore",
            child_name_or_id="Vladito",
        )
    )
    assert create_resp["status"] == "success"
    chore_id = create_resp["result"]["id"]

    list_resp = json.loads(await server.list_chores(child_name_or_id="Vladito"))
    assert list_resp["count"] == 1
    assert list_resp["chores"][0]["chore_type"] == "pay_per_chore"

    comp_resp = json.loads(await server.complete_chore(chore_id))
    assert comp_resp["status"] == "success"

    del_resp = json.loads(await server.delete_chore(chore_id))
    assert del_resp["status"] == "success"


@pytest.mark.asyncio
async def test_mcp_validate_and_import_chores_file(tmp_path: Path):
    csv_file = tmp_path / "batch.csv"
    csv_file.write_text(
        "title,amount,frequency,type,child_name\nTidy Desk,0.00,daily,allowance,Zee\nWash Bike,2.00,weekly,pay_per_chore,Lex\n",
        encoding="utf-8",
    )

    val_resp = json.loads(await server.validate_chores_file(str(csv_file)))
    assert val_resp["status"] == "valid"
    assert val_resp["valid_chores_count"] == 2

    imp_resp = json.loads(await server.import_chores_from_file(str(csv_file)))
    assert imp_resp["status"] == "completed"
    assert imp_resp["succeeded"] == 2


@pytest.mark.asyncio
async def test_mcp_import_from_text_and_invalid_format():
    bad_fmt = json.loads(await server.import_chores_from_text("{}", format="xml"))
    assert bad_fmt["status"] == "error"

    good_json = json.dumps(
        [
            {
                "title": "Sweep Porch",
                "amount": 1.0,
                "frequency": "weekly",
                "days": ["saturday"],
                "child_name": "Zee",
            }
        ]
    )
    imp = json.loads(await server.import_chores_from_text(good_json, format="json"))
    assert imp["status"] == "completed"
    assert imp["succeeded"] == 1


@pytest.mark.asyncio
async def test_mcp_backup_rejects_outside_sandbox(tmp_path: Path):
    outside = tmp_path.parent / "unauthorized_backups"
    resp = json.loads(await server.backup_greenlight_account(output_dir=str(outside)))
    assert resp["status"] == "error"
    assert "allowed workspace directory" in resp["message"]
