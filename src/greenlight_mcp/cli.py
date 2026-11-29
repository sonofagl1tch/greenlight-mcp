from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from .client import GreenlightClient
from .parser import parse_chore_file


def get_client(dry_run: bool = False) -> GreenlightClient:
    return GreenlightClient(dry_run=dry_run)


async def cmd_list_children(args: argparse.Namespace) -> int:
    async with get_client(dry_run=args.dry_run) as client:
        try:
            children = await client.get_family_members()
            mode_str = " (DRY RUN / MOCK MODE)" if not client.is_live else ""
            print(f"\n--- Greenlight Family Children{mode_str} ---")
            for c in children:
                bal = f"${c.balance:.2f}" if c.balance is not None else "N/A"
                print(f" * {c.full_name} | ID: {c.id} | Balance: {bal}")
            print()
            return 0
        except Exception as e:
            print(f"Error listing children: {e}", file=sys.stderr)
            return 1


async def cmd_list_chores(args: argparse.Namespace) -> int:
    async with get_client(dry_run=args.dry_run) as client:
        try:
            child_id = None
            if args.child:
                child_id = await client.resolve_child_id(args.child)
            chores = await client.get_chores(child_id=child_id)
            mode_str = " (DRY RUN / MOCK MODE)" if not client.is_live else ""
            print(f"\n--- Greenlight Chores{mode_str} ({len(chores)} found) ---")
            for c in chores:
                freq_info = f"[{c.frequency.upper()} / {c.chore_type}]"
                if c.days:
                    freq_info += f" ({', '.join(c.days)})"
                if c.due_date:
                    freq_info += f" (Due: {c.due_date})"
                print(
                    f" * [{c.id}] {c.title} - ${c.amount:.2f} {freq_info} "
                    f"(Child ID: {c.child_id}, Status: {c.status})"
                )
            print()
            return 0
        except Exception as e:
            print(f"Error listing chores: {e}", file=sys.stderr)
            return 1


async def cmd_validate(args: argparse.Namespace) -> int:
    file_path = Path(args.file)
    print(f"\nValidating chore file: {file_path}")
    try:
        chores, parse_errors = parse_chore_file(file_path)
        async with get_client(dry_run=args.dry_run) as client:
            await client.get_family_members()

            print(f"Parsed {len(chores)} chores with {len(parse_errors)} syntax errors.")
            if parse_errors:
                print("\n[!] Parser Errors:")
                for err in parse_errors:
                    print(f"  - Row {err.get('row', err.get('item', '?'))}: {err.get('error')}")

            print("\n--- Chore Summary ---")
            resolution_errors = 0
            for idx, chore in enumerate(chores, start=1):
                target = chore.child_id or chore.child_name or args.default_child
                try:
                    resolved_id = await client.resolve_child_id(target)
                    target_str = f"-> Assign to Child ID {resolved_id} ({target or 'Default'})"
                except Exception as e:
                    resolution_errors += 1
                    target_str = f"-> [ERROR] {e}"

                days_str = f" on {', '.join(chore.days)}" if chore.days else ""
                due_str = f" due {chore.due_date}" if chore.due_date else ""
                print(
                    f" {idx}. {chore.title} (${chore.amount:.2f}, {chore.frequency.value}, "
                    f"{chore.chore_type.value}{days_str}{due_str}) {target_str}"
                )

            print("\nValidation complete!\n")
            return 1 if (parse_errors or resolution_errors) else 0
    except Exception as e:
        print(f"Validation failed: {e}", file=sys.stderr)
        return 1


async def cmd_import(args: argparse.Namespace) -> int:
    file_path = Path(args.file)
    print(f"\nImporting chores from: {file_path}")
    try:
        chores, parse_errors = parse_chore_file(file_path)
        if parse_errors and not chores:
            for err in parse_errors:
                print(f" * Row {err.get('row', err.get('item', '?'))}: {err.get('error')}", file=sys.stderr)
            return 1

        async with get_client(dry_run=args.dry_run) as client:
            default_child_id = None
            if args.default_child:
                default_child_id = await client.resolve_child_id(args.default_child)

            mode_str = " (DRY RUN / MOCK)" if not client.is_live else " (LIVE API)"
            print(f"Running mode:{mode_str}")
            print(f"Found {len(chores)} valid chore records. Submitting...")

            result = await client.batch_create_chores(chores, default_child_id=default_child_id)

            print("\n--- Import Results ---")
            print(f" Total:     {result.total}")
            print(f" Succeeded: {result.succeeded}")
            print(f" Failed:    {result.failed}")

            if result.errors:
                print("\nErrors:")
                for err in result.errors:
                    print(f" * {err.get('title')}: {err.get('error')}")

            print("\nDone!\n")
            return 1 if result.failed > 0 else 0
    except Exception as e:
        print(f"Import failed: {e}", file=sys.stderr)
        return 1


async def cmd_backup(args: argparse.Namespace) -> int:
    from .backup import GreenlightBackupRunner

    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    try:
        runner = GreenlightBackupRunner(
            output_base_dir=args.output_dir,
            device_serial=args.serial,
        )
        snapshot_dir = runner.perform_full_backup()
        print(f"\nSnapshot saved to: {snapshot_dir}\n")
        return 0
    except Exception as e:
        print(f"Backup failed: {e}", file=sys.stderr)
        return 1


async def cmd_ui_populate(args: argparse.Namespace) -> int:
    from .ui_automator import AdbSession, GreenlightUIAutomator

    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    try:
        chores, parse_errors = parse_chore_file(args.file)
        if parse_errors:
            print("Aborting UI populate due to validation errors:", file=sys.stderr)
            for err in parse_errors:
                print(
                    f"  - Row {err.get('row', err.get('item', '?'))}: {err.get('error')}", file=sys.stderr
                )
            return 1

        session = None if args.dry_run else AdbSession(device_serial=args.serial)
        automator = GreenlightUIAutomator(session=session, dry_run=args.dry_run)
        results = automator.populate_batch(chores)
        mode_label = "DRY RUN" if args.dry_run else "ADB LIVE"
        print(f"\n[{mode_label}] Processed {len(results)} chores via UI automator.\n")
        return 0
    except Exception as e:
        print(f"UI populate failed: {e}", file=sys.stderr)
        return 1


async def cmd_ui_wipe(args: argparse.Namespace) -> int:
    from .ui_automator import AdbSession, GreenlightUIAutomator

    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    if not args.dry_run and not args.yes:
        print(
            "Refusing destructive UI wipe without explicit confirmation. "
            "Pass --yes to confirm or --dry-run to preview.",
            file=sys.stderr,
        )
        return 2

    try:
        session = None if args.dry_run else AdbSession(device_serial=args.serial)
        automator = GreenlightUIAutomator(session=session, dry_run=args.dry_run)
        deleted = automator.wipe_chores(max_iterations=args.max_chores)
        mode_label = "DRY RUN" if args.dry_run else "ADB LIVE"
        print(f"\n[{mode_label}] Deleted {deleted} chores.\n")
        return 0
    except Exception as e:
        print(f"UI wipe failed: {e}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Greenlight Chore CLI - Manage chores and backups from CSV and JSON files"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Force dry-run/mock mode without sending live API or ADB actions",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # backup
    sub_backup = subparsers.add_parser("backup", help="Perform live emulator state snapshot & backup")
    sub_backup.add_argument(
        "--output-dir",
        default="backups",
        help="Directory to save backup snapshot (default: ./backups)",
    )
    sub_backup.add_argument("--serial", help="Optional ADB device serial (e.g. emulator-5554)")
    sub_backup.set_defaults(func=cmd_backup)

    # list-children
    sub_children = subparsers.add_parser("list-children", help="List children in Greenlight family")
    sub_children.set_defaults(func=cmd_list_children)

    # list-chores
    sub_chores = subparsers.add_parser("list-chores", help="List current chores")
    sub_chores.add_argument("--child", help="Filter by child name or ID")
    sub_chores.set_defaults(func=cmd_list_chores)

    # validate
    sub_val = subparsers.add_parser("validate", help="Validate a CSV/JSON chore file")
    sub_val.add_argument("file", help="Path to CSV or JSON file")
    sub_val.add_argument("--default-child", help="Default child name or ID if omitted in file")
    sub_val.set_defaults(func=cmd_validate)

    # import
    sub_imp = subparsers.add_parser("import", help="Import chores from CSV/JSON file via API/Mock client")
    sub_imp.add_argument("file", help="Path to CSV or JSON file")
    sub_imp.add_argument("--default-child", help="Default child name or ID if omitted in file")
    sub_imp.set_defaults(func=cmd_import)

    # ui-populate
    sub_uipop = subparsers.add_parser(
        "ui-populate",
        help="Populate chores from CSV/JSON file on an Android emulator via ADB UI automation",
    )
    sub_uipop.add_argument("file", help="Path to CSV or JSON file")
    sub_uipop.add_argument("--serial", help="Optional ADB device serial (e.g. emulator-5554)")
    sub_uipop.set_defaults(func=cmd_ui_populate)

    # ui-wipe
    sub_uiwipe = subparsers.add_parser(
        "ui-wipe",
        help="Delete active chores on an Android emulator via ADB UI automation",
    )
    sub_uiwipe.add_argument(
        "--max-chores",
        type=int,
        default=20,
        help="Maximum number of chores to delete in one run (default: 20)",
    )
    sub_uiwipe.add_argument("--serial", help="Optional ADB device serial (e.g. emulator-5554)")
    sub_uiwipe.add_argument("--yes", action="store_true", help="Confirm destructive deletion")
    sub_uiwipe.set_defaults(func=cmd_ui_wipe)

    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    exit_code = asyncio.run(args.func(args))
    if exit_code != 0:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
