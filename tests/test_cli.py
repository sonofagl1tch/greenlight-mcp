from pathlib import Path

import pytest

from greenlight_mcp.cli import main

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_cli_list_children_and_validate(capsys: pytest.CaptureFixture[str]):
    main(["--dry-run", "list-children"])
    out = capsys.readouterr().out
    assert "Zee" in out
    assert "Lex" in out
    assert "Vladito" in out

    main(["--dry-run", "validate", str(REPO_ROOT / "data" / "greenlight_v1.json")])
    val_out = capsys.readouterr().out
    assert "Validation complete!" in val_out


def test_cli_dry_run_import_and_ui_populate(capsys: pytest.CaptureFixture[str]):
    main(["--dry-run", "import", str(REPO_ROOT / "examples" / "chores_sample.csv")])
    imp_out = capsys.readouterr().out
    assert "Succeeded: 7" in imp_out

    main(["--dry-run", "ui-populate", str(REPO_ROOT / "examples" / "chores_sample.json")])
    pop_out = capsys.readouterr().out
    assert "[DRY RUN] Processed 5 chores" in pop_out


def test_cli_ui_wipe_requires_confirmation_flag(capsys: pytest.CaptureFixture[str]):
    with pytest.raises(SystemExit) as exc:
        main(["ui-wipe", "--max-chores", "5"])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "Pass --yes to confirm" in err

    main(["--dry-run", "ui-wipe", "--max-chores", "5"])
    out = capsys.readouterr().out
    assert "[DRY RUN] Deleted 0 chores" in out
