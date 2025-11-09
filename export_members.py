import argparse
import asyncio
import csv
import getpass
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import (
    AuthRestartError,
    PhoneCodeInvalidError,
    SessionPasswordNeededError,
)
from telethon.tl.types import Channel, Chat, User
from telethon.utils import get_peer_id

ROW_FIELDNAMES = [
    "channel_title",
    "channel_username",
    "channel_id",
    "channel_chat_id",
    "channel_access_hash",
    "channel_original_input",
    "user_id",
    "user_access_hash",
    "username",
    "first_name",
    "last_name",
    "phone",
    "bot",
    "verified",
    "restricted",
    "scam",
    "fake",
    "support",
    "premium",
    "deleted",
    "lang_code",
    "status",
]

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export Telegram chat participants to a CSV file using a user account (no bot tokens)."
    )
    parser.add_argument(
        "--api-id",
        type=int,
        help="Telegram API ID (if omitted, you will be prompted)",
    )
    parser.add_argument(
        "--api-hash",
        help="Telegram API hash (if omitted, you will be prompted)",
    )
    parser.add_argument(
        "--phone",
        help="Phone number for the Telegram account (if omitted, you will be prompted)",
    )
    parser.add_argument(
        "--channel",
        dest="channels",
        action="append",
        help="Username, invite link, or ID of a target channel/group. Use multiple times for multiple chats.",
    )
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Path to .env file containing TELEGRAM_API_ID, TELEGRAM_API_HASH, TELEGRAM_PHONE, TELEGRAM_CHANNELS",
    )
    parser.add_argument(
        "--session",
        default="export_members_session",
        help="Session file name to reuse authorization (default: export_members_session)",
    )
    parser.add_argument(
        "--output",
        default="members1.csv",
        help="Output CSV file path (default: members1.csv)",
    )
    parser.add_argument(
        "--excel-output",
        default="members1.xlsx",
        help="Output Excel file path (default: members1.xlsx)",
    )
    return parser.parse_args()


def load_env(args: argparse.Namespace) -> None:
    env_path = Path(args.env_file)
    if env_path.exists():
        load_dotenv(env_path)

    if args.api_id is None:
        api_id_env = os.getenv("TELEGRAM_API_ID")
        if api_id_env:
            args.api_id = int(api_id_env)

    if args.api_hash is None:
        args.api_hash = os.getenv("TELEGRAM_API_HASH")

    if args.phone is None:
        args.phone = os.getenv("TELEGRAM_PHONE")

    if not args.channels:
        channels_env = os.getenv("TELEGRAM_CHANNELS")
        if channels_env:
            args.channels = [
                channel.strip()
                for channel in channels_env.replace(";", ",").split(",")
                if channel.strip()
            ]


def prompt_missing_args(args: argparse.Namespace) -> argparse.Namespace:
    if args.api_id is None:
        args.api_id = int(input("Telegram API ID: ").strip())
    if args.api_hash is None:
        args.api_hash = input("Telegram API Hash: ").strip()
    if args.phone is None:
        args.phone = input("Phone number (include country code): ").strip()

    if not args.channels:
        channels_raw = input(
            "Target channels or groups (comma separated usernames/links/IDs): "
        ).strip()
        args.channels = [
            channel.strip()
            for channel in channels_raw.split(",")
            if channel.strip()
        ]

    return args


async def ensure_authorized(client: TelegramClient, phone: str) -> None:
    await client.connect()
    if await client.is_user_authorized():
        return

    max_attempts = 5
    delay_between_attempts = 5

    for attempt in range(1, max_attempts + 1):
        try:
            print(f"Sending login code (attempt {attempt}/{max_attempts})...")
            await client.send_code_request(phone)
        except AuthRestartError:
            print("Telegram asked to restart authorization. Retrying...")
            await asyncio.sleep(delay_between_attempts)
            continue

        while True:
            code = input("Enter the login code you received: ").strip()
            if not code:
                print("Code cannot be empty. Please try again.")
                continue

            try:
                await client.sign_in(phone=phone, code=code)
                break
            except PhoneCodeInvalidError:
                print("Invalid code. Please re-enter the code you received.")
                continue
            except SessionPasswordNeededError:
                password = getpass.getpass("Two-step verification password: ")
                await client.sign_in(password=password)
                break
            except AuthRestartError:
                print("Telegram requested to restart authorization. Trying again...")
                break

        if await client.is_user_authorized():
            return

        print("Authorization not completed yet. Retrying...")
        await asyncio.sleep(delay_between_attempts)

    raise RuntimeError(
        "Failed to authorize after multiple attempts. Please try again later."
    )


def write_csv_from_rows(rows: Sequence[Dict[str, object]], output_path: Path) -> None:
    if not rows:
        print("No data to write to CSV.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=ROW_FIELDNAMES)
        writer.writeheader()
        if rows:
            writer.writerows(rows)


def sanitize_sheet_name(name: str) -> str:
    if not name:
        return "Sheet"
    sanitized = re.sub(r"[\\/?*\[\]:]", "_", name)
    sanitized = sanitized.strip()
    if not sanitized:
        sanitized = "Sheet"
    return sanitized[:31]


def make_unique_sheet_name(
    base_name: str, used_counts: Dict[str, int], taken: set[str]
) -> str:
    base = sanitize_sheet_name(base_name)
    if base not in taken:
        taken.add(base)
        used_counts[base] = 1
        return base

    count = used_counts.get(base, 1)
    while True:
        suffix = f"_{count}"
        max_base_len = max(31 - len(suffix), 1)
        trimmed_base = base[:max_base_len]
        candidate = f"{trimmed_base}{suffix}"
        if candidate not in taken:
            taken.add(candidate)
            used_counts[base] = count + 1
            return candidate
        count += 1


def write_excel(
    channel_rows: Sequence[Tuple[str, List[Dict[str, object]]]],
    output_path: Path,
    fieldnames: Sequence[str],
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        used_counts: Dict[str, int] = {}
        taken_names: set[str] = set()
        for channel_name, rows in channel_rows:
            if rows:
                df = pd.DataFrame(rows, columns=fieldnames)
            else:
                df = pd.DataFrame(columns=fieldnames)
            sheet_name = make_unique_sheet_name(channel_name, used_counts, taken_names)
            df.to_excel(writer, sheet_name=sheet_name, index=False)


@dataclass
class ChannelInfo:
    original: str
    id: int
    chat_id: int
    title: str
    username: str
    access_hash: Optional[int]


async def fetch_channel_and_participants(
    client: TelegramClient, target: str
) -> Tuple[ChannelInfo, List[User]]:
    entity = await client.get_entity(target)
    if not isinstance(entity, (Channel, Chat)):
        raise ValueError(f"{target!r} is not a channel or chat.")

    info = ChannelInfo(
        original=target,
        id=entity.id,
        chat_id=get_peer_id(entity),
        title=getattr(entity, "title", "") or "",
        username=getattr(entity, "username", "") or "",
        access_hash=getattr(entity, "access_hash", None),
    )

    participants: List[User] = []
    async for user in client.iter_participants(entity, aggressive=True):
        participants.append(user)

    return info, participants


def user_to_row(channel: ChannelInfo, user: User) -> Dict[str, object]:
    status = ""
    if user.status is not None:
        status = type(user.status).__name__

    row: Dict[str, object] = {
        "channel_title": channel.title or channel.username or channel.original,
        "channel_username": channel.username,
        "channel_id": channel.id,
        "channel_chat_id": channel.chat_id,
        "channel_access_hash": channel.access_hash or "",
        "channel_original_input": channel.original,
        "user_id": user.id,
        "user_access_hash": getattr(user, "access_hash", ""),
        "username": (user.username or "").strip(),
        "first_name": (user.first_name or "").strip(),
        "last_name": (user.last_name or "").strip(),
        "phone": (user.phone or "").strip(),
        "bot": user.bot,
        "verified": user.verified,
        "restricted": user.restricted,
        "scam": user.scam,
        "fake": user.fake,
        "support": user.support,
        "premium": getattr(user, "premium", False),
        "deleted": user.deleted,
        "lang_code": getattr(user, "lang_code", ""),
        "status": status,
    }
    return row


async def export_members(args: argparse.Namespace) -> Path:
    session_name = args.session
    client = TelegramClient(session_name, args.api_id, args.api_hash)

    try:
        await ensure_authorized(client, args.phone)
        aggregated_flat: List[Dict[str, object]] = []
        per_channel_rows: List[Tuple[str, List[Dict[str, object]]]] = []

        for channel in args.channels:
            print(f"Fetching participants from {channel!r}...")
            try:
                channel_info, users = await fetch_channel_and_participants(
                    client, channel
                )
            except Exception as exc:
                print(f"  ! Skipping {channel!r}: {exc}")
                continue
            rows = [user_to_row(channel_info, user) for user in users]
            aggregated_flat.extend(rows)

            if channel_info.title:
                sheet_name = channel_info.title
            elif channel_info.username:
                sheet_name = channel_info.username
            else:
                sheet_name = str(channel_info.chat_id)

            per_channel_rows.append((sheet_name, rows))
            print(f"  -> Found {len(users)} members.")

        csv_path = Path(args.output)
        write_csv_from_rows(aggregated_flat, csv_path)

        excel_path = Path(args.excel_output)
        write_excel(per_channel_rows, excel_path, ROW_FIELDNAMES)

        print(
            f"Exported {len(aggregated_flat)} users to {csv_path.resolve()} "
            f"and {excel_path.resolve()}"
        )
        return excel_path
    finally:
        await client.disconnect()


def main() -> Optional[Path]:
    args = parse_args()
    load_env(args)
    args = prompt_missing_args(args)
    return asyncio.run(export_members(args))


if __name__ == "__main__":
    main()

