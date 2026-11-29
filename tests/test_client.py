import pytest

from greenlight_mcp.client import GreenlightClient
from greenlight_mcp.models import ChoreFrequency, ChoreItem, ChoreType


@pytest.mark.asyncio
async def test_mock_family_members():
    client = GreenlightClient(dry_run=True)
    children = await client.get_family_members()
    assert len(children) == 3
    names = [c.first_name for c in children]
    assert "Zee" in names
    assert "Lex" in names
    assert "Vladito" in names


@pytest.mark.asyncio
async def test_resolve_child_id():
    client = GreenlightClient(dry_run=True)
    zee_id = await client.resolve_child_id("Zee")
    assert zee_id == "child_zee"

    lex_id = await client.resolve_child_id("Lex")
    assert lex_id == "child_lex"

    vladito_id = await client.resolve_child_id("Vladi")
    assert vladito_id == "child_vladito"

    all_id = await client.resolve_child_id("All")
    assert all_id == "all"

    with pytest.raises(ValueError) as exc:
        await client.resolve_child_id("NonExistentChild")
    assert "Could not find child" in str(exc.value)


@pytest.mark.asyncio
async def test_mock_create_and_list_chores():
    async with GreenlightClient(dry_run=True) as client:
        chore = ChoreItem(
            title="Walk Dog",
            description="Around the block",
            amount=2.00,
            frequency=ChoreFrequency.DAILY,
            chore_type=ChoreType.PAY_PER_CHORE,
            child_name="Lex",
        )

        res = await client.create_chore(chore)
        assert res["status"] == "created"
        assert "id" in res
        assert res["chore"]["chore_type"] == "pay_per_chore"

        chores = await client.get_chores()
        assert len(chores) == 1
        assert chores[0].title == "Walk Dog"
        assert chores[0].amount == 2.00
        assert chores[0].chore_type == "pay_per_chore"
        assert chores[0].child_id == "child_lex"


@pytest.mark.asyncio
async def test_batch_create_chores():
    client = GreenlightClient(dry_run=True)
    items = [
        ChoreItem(title="Chore 1", amount=1.0, child_name="Lex"),
        ChoreItem(title="Chore 2", amount=2.0, child_name="Zee"),
        ChoreItem(title="Chore 3", amount=3.0, child_name="Vladito"),
        ChoreItem(title="Chore 4", amount=0.0, child_name="All"),
    ]

    result = await client.batch_create_chores(items)
    assert result.total == 4
    assert result.succeeded == 4
    assert result.failed == 0
    assert len(result.created_chores) == 4


@pytest.mark.asyncio
async def test_complete_and_delete_chore():
    client = GreenlightClient(dry_run=True)
    chore = ChoreItem(title="Mow Lawn", amount=10.0, child_name="Lex")
    res = await client.create_chore(chore)
    chore_id = res["id"]

    comp_res = await client.complete_chore(chore_id)
    assert comp_res["status"] == "completed"

    del_res = await client.delete_chore(chore_id)
    assert del_res["status"] == "deleted"

    remaining = await client.get_chores()
    assert len(remaining) == 0


def test_client_repr_redacts_token():
    client = GreenlightClient(auth_token="secret_test_token_value", dry_run=True)
    rep = repr(client)
    assert "secret_test_token_value" not in rep
    assert "***REDACTED***" in rep
