import argparse
import asyncio
import csv
import getpass
import json
import os
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import (
    AuthRestartError,
    ChatAdminRequiredError,
    FloodWaitError,
    PeerFloodError,
    PhoneCodeInvalidError,
    RPCError,
    SessionPasswordNeededError,
    UserAlreadyParticipantError,
    UserIdInvalidError,
    UserPrivacyRestrictedError,
)
from telethon.tl.functions.channels import InviteToChannelRequest
from telethon.tl.functions.messages import AddChatUserRequest
from telethon.tl.types import Channel, Chat, InputUser


@dataclass
class MemberRecord:
    user_id: int
    access_hash: Optional[int]
    username: str
    first_name: str
    last_name: str
    phone: str
    bot: bool = False
    deleted: bool = False
    support: bool = False
    fake: bool = False
    scam: bool = False
    is_channel: bool = False
    raw: Dict[str, str] = field(default_factory=dict)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Invite users from a CSV file to specified Telegram groups/channels."
    )
    parser.add_argument(
        "--api-id",
        type=int,
        help="Telegram API ID (if omitted, you will be prompted or loaded from env)",
    )
    parser.add_argument(
        "--api-hash",
        help="Telegram API hash (if omitted, you will be prompted or loaded from env)",
    )
    parser.add_argument(
        "--phone",
        help="Phone number for the Telegram account (if omitted, you will be prompted or loaded from env)",
    )
    parser.add_argument(
        "--session",
        default="export_members_session",
        help="Session file name to reuse authorization (default: export_members_session)",
    )
    parser.add_argument(
        "--source",
        default="members.csv",
        help="CSV file with exported members (default: members.csv)",
    )
    parser.add_argument(
        "--targets",
        dest="targets",
        action="append",
        help="Target group/channel username/link/ID. Use multiple times for more than one.",
    )
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Path to .env file containing TELEGRAM_API_ID, TELEGRAM_API_HASH, TELEGRAM_PHONE, TELEGRAM_TARGET_GROUPS, TELEGRAM_SOURCE_FILE",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Limit number of users to invite (0 = no limit).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=10,
        help="How many invite results to group together for logging (default: 10).",
    )
    parser.add_argument(
        "--cooldown-every",
        type=int,
        default=50,
        help="Pause after this many successful invitations (default: 50).",
    )
    parser.add_argument(
        "--cooldown-seconds",
        type=float,
        default=600.0,
        help="Seconds to pause during cooldown (default: 600s / 10 minutes).",
    )
    parser.add_argument(
        "--auto-wait",
        action="store_true",
        help="Automatically wait the required time when Telegram returns FloodWaitError.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=12.0,
        help="Base delay in seconds between invite requests (default: 12.0).",
    )
    parser.add_argument(
        "--random-jitter",
        type=float,
        default=8.0,
        help="Random jitter added to the delay (default: 8.0).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List actions without actually inviting users.",
    )
    parser.add_argument(
        "--resume-file",
        default="invite_progress.json",
        help="Path to a JSON file used for resume tracking (default: invite_progress.json).",
    )
    parser.add_argument(
        "--include-bots",
        action="store_true",
        help="Include bot accounts when inviting (default: False).",
    )
    parser.add_argument(
        "--include-channels",
        action="store_true",
        help="Include channels/supergroups when inviting (default: False).",
    )
    parser.add_argument(
        "--include-deleted",
        action="store_true",
        help="Include accounts marked as deleted (default: False).",
    )
    parser.add_argument(
        "--max-per-target",
        type=int,
        default=0,
        help="Maximum number of successful invites per target during this run (0 = no limit).",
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

    if args.targets is None:
        targets_env = os.getenv("TELEGRAM_TARGET_GROUPS")
        if targets_env:
            args.targets = [
                target.strip()
                for target in targets_env.replace(";", ",").split(",")
                if target.strip()
            ]

    source_env = os.getenv("TELEGRAM_SOURCE_FILE")
    if source_env and args.source == "members.csv":
        args.source = source_env.strip()


def prompt_missing_args(args: argparse.Namespace) -> argparse.Namespace:
    if args.api_id is None:
        args.api_id = int(input("Telegram API ID: ").strip())
    if args.api_hash is None:
        args.api_hash = input("Telegram API Hash: ").strip()
    if args.phone is None:
        args.phone = input("Phone number (include country code): ").strip()

    if not args.targets:
        targets_raw = input(
            "Target groups/channels (comma separated usernames/links/IDs): "
        ).strip()
        args.targets = [
            target.strip() for target in targets_raw.split(",") if target.strip()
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


def load_members(source: Path, limit: int) -> List[MemberRecord]:
    if not source.exists():
        raise FileNotFoundError(f"Source file not found: {source}")

    members: List[MemberRecord] = []
    with source.open("r", encoding="utf-8", newline="") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            user_id_raw = row.get("user_id") or row.get("id")
            if not user_id_raw:
                continue
            try:
                user_id = int(user_id_raw)
            except ValueError:
                continue

            access_hash_raw = row.get("user_access_hash") or row.get("access_hash") or ""
            access_hash = None
            if access_hash_raw:
                try:
                    access_hash = int(access_hash_raw)
                except ValueError:
                    access_hash = None

            bot_flag = (row.get("bot") or "").strip().lower() in {"true", "1"}
            deleted_flag = (row.get("deleted") or "").strip().lower() in {"true", "1"}
            support_flag = (row.get("support") or "").strip().lower() in {"true", "1"}
            fake_flag = (row.get("fake") or "").strip().lower() in {"true", "1"}
            scam_flag = (row.get("scam") or "").strip().lower() in {"true", "1"}
            channel_flag = False

            members.append(
                MemberRecord(
                    user_id=user_id,
                    access_hash=access_hash,
                    username=(row.get("username") or "").strip(),
                    first_name=(row.get("first_name") or "").strip(),
                    last_name=(row.get("last_name") or "").strip(),
                    phone=(row.get("phone") or "").strip(),
                    bot=bot_flag,
                    deleted=deleted_flag,
                    support=support_flag,
                    fake=fake_flag,
                    scam=scam_flag,
                    is_channel=channel_flag,
                    raw=row,
                )
            )

            if limit and len(members) >= limit:
                break

    return members


def deduplicate_members(members: Sequence[MemberRecord]) -> List[MemberRecord]:
    unique: Dict[int, MemberRecord] = {}
    for member in members:
        unique.setdefault(member.user_id, member)
    return list(unique.values())


def filter_members(
    members: Sequence[MemberRecord],
    include_bots: bool,
    include_deleted: bool,
    include_channels: bool,
) -> List[MemberRecord]:
    filtered: List[MemberRecord] = []
    for member in members:
        if not include_bots and member.bot:
            continue
        if not include_deleted and (
            member.deleted or member.fake or member.scam or member.support
        ):
            continue
        if not include_channels and member.is_channel:
            continue
        filtered.append(member)
    return filtered


def display_member_name(member: MemberRecord) -> str:
    if member.username:
        return f"@{member.username}"
    full_name = " ".join(filter(None, [member.first_name, member.last_name])).strip()
    if full_name:
        return full_name
    if member.phone:
        return member.phone
    return str(member.user_id)


def load_progress(path: Path) -> Dict[str, Dict[str, object]]:
    if not path.exists():
        return {"meta": {"created_at": time.time()}, "targets": {}}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if "targets" not in data:
            data["targets"] = {}
        return data
    except json.JSONDecodeError:
        backup = path.with_suffix(".bak")
        path.replace(backup)
        print(f"Progress file was corrupted. Backed up to {backup}. Starting fresh.")
        return {"meta": {"created_at": time.time()}, "targets": {}}


def save_progress(data: Dict[str, Dict[str, object]], path: Path) -> None:
    data.setdefault("meta", {})["updated_at"] = time.time()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
async def resolve_member_input_user(
    client: TelegramClient,
    member: MemberRecord,
    cache: Dict[int, Optional[InputUser]],
) -> Optional[InputUser]:
    if member.user_id in cache:
        return cache[member.user_id]

    if member.access_hash is not None and member.access_hash > 0:
        try:
            peer = InputUser(member.user_id, member.access_hash)
            cache[member.user_id] = peer
            return peer
        except ValueError:
            pass

    lookup_keys: List[object] = []
    if member.username:
        lookup_keys.append(member.username)
    if member.phone:
        lookup_keys.append(member.phone)
    lookup_keys.append(member.user_id)

    for key in lookup_keys:
        try:
            entity = await client.get_input_entity(key)
        except (RPCError, ValueError):
            continue

        if isinstance(entity, InputUser):
            cache[member.user_id] = entity
            return entity

        if hasattr(entity, "user_id") and hasattr(entity, "access_hash"):
            resolved = InputUser(entity.user_id, entity.access_hash)
            cache[member.user_id] = resolved
            return resolved

    cache[member.user_id] = None
    return None


async def invite_member_to_channel(
    client: TelegramClient,
    channel: Channel,
    member: MemberRecord,
    input_user: InputUser,
    dry_run: bool,
) -> Tuple[bool, str]:
    if dry_run:
        return True, "dry-run"

    try:
        await client(
            InviteToChannelRequest(
                channel=channel,
                users=[input_user],
            )
        )
        return True, "invited"
    except UserAlreadyParticipantError:
        return True, "already_member"
    except UserPrivacyRestrictedError:
        return False, "privacy_restricted"
    except PeerFloodError:
        raise
    except FloodWaitError as err:
        raise err
    except ChatAdminRequiredError:
        return False, "admin_required"
    except RPCError as err:
        return False, f"rpc_error:{err.__class__.__name__}"


async def add_member_to_basic_chat(
    client: TelegramClient,
    chat: Chat,
    member: MemberRecord,
    input_user: InputUser,
    dry_run: bool,
) -> Tuple[bool, str]:
    if dry_run:
        return True, "dry-run"

    try:
        await client(
            AddChatUserRequest(
                chat_id=chat.id,
                user_id=input_user,
                fwd_limit=0,
            )
        )
        return True, "added"
    except UserAlreadyParticipantError:
        return True, "already_member"
    except UserPrivacyRestrictedError:
        return False, "privacy_restricted"
    except PeerFloodError:
        raise
    except FloodWaitError as err:
        raise err
    except ChatAdminRequiredError:
        return False, "admin_required"
    except UserIdInvalidError:
        return False, "invalid_user"
    except RPCError as err:
        return False, f"rpc_error:{err.__class__.__name__}"


async def invite_members_to_targets(
    client: TelegramClient,
    members: Sequence[MemberRecord],
    targets: Sequence[str],
    *,
    delay: float,
    jitter: float,
    dry_run: bool,
    batch_size: int,
    cooldown_every: int,
    cooldown_seconds: float,
    auto_wait: bool,
    resume_path: Path,
    progress: Dict[str, Dict[str, object]],
    max_per_target: int,
) -> None:
    input_cache: Dict[int, Optional[InputUser]] = {}
    progress_targets = progress.setdefault("targets", {})

    for target in targets:
        target_key = str(target)
        state = progress_targets.setdefault(
            target_key,
            {
                "index": 0,
                "success": 0,
                "failure": 0,
                "completed": False,
                "recent_usernames": [],
                "last_started": time.time(),
            },
        )

        if state.get("completed"):
            print(f"Skipping {target!r}: already marked as completed.")
            continue

        start_index = int(state.get("index", 0))
        successes = int(state.get("success", 0))
        failures = int(state.get("failure", 0))
        recent_usernames: List[str] = list(state.get("recent_usernames", []))

        if max_per_target and successes >= max_per_target:
            print(
                f"Skipping {target!r}: reached max_per_target limit ({max_per_target})."
            )
            state["completed"] = True
            save_progress(progress, resume_path)
            continue

        print(f"Processing target {target!r} (starting from index {start_index})...")

        try:
            entity = await client.get_entity(target)
        except RPCError as err:
            print(f"  ! Unable to resolve target {target!r}: {err}")
            continue

        index = start_index
        batch_log: List[str] = []

        while index < len(members):
            if max_per_target and successes >= max_per_target:
                print(
                    f"  Reached max_per_target limit ({max_per_target}) for {target!r}."
                )
                break

            member = members[index]
            index += 1

            input_user = await resolve_member_input_user(client, member, input_cache)
            ok = False
            reason = "unresolved_user"

            if input_user is None:
                failures += 1
                batch_log.append(f"{display_member_name(member)} [{reason}]")
            else:
                try:
                    if isinstance(entity, Channel):
                        ok, reason = await invite_member_to_channel(
                            client, entity, member, input_user, dry_run
                        )
                    elif isinstance(entity, Chat):
                        ok, reason = await add_member_to_basic_chat(
                            client, entity, member, input_user, dry_run
                        )
                    else:
                        print(
                            f"    ! Unsupported target type for {target!r}, skipping."
                        )
                        break
                except PeerFloodError:
                    print(
                        "    ! PeerFloodError: Telegram flagged the account. "
                        "Progress saved; please wait several hours/days before retrying."
                    )
                    state.update(
                        {
                            "index": index,
                            "success": successes,
                            "failure": failures,
                            "recent_usernames": recent_usernames[-batch_size:],
                        }
                    )
                    save_progress(progress, resume_path)
                    return
                except FloodWaitError as err:
                    wait_seconds = err.seconds + random.uniform(5, 20)
                    print(
                        f"    ! FloodWaitError: Telegram asked to wait {err.seconds} seconds."
                    )
                    state.update(
                        {
                            "index": index - 1,
                            "success": successes,
                            "failure": failures,
                            "recent_usernames": recent_usernames[-batch_size:],
                            "wait_until": time.time() + err.seconds,
                        }
                    )
                    save_progress(progress, resume_path)
                    if auto_wait and not dry_run:
                        print(f"      Waiting {wait_seconds:.0f} seconds before retrying...")
                        await asyncio.sleep(wait_seconds)
                        index -= 1
                        continue
                    else:
                        print("      Stop now and resume after the wait time.")
                        return
                if ok:
                    successes += 1
                    display_name = display_member_name(member)
                    recent_usernames.append(display_name)
                    batch_log.append(
                        f"{display_name} ({reason})" if dry_run else display_name
                    )
                else:
                    failures += 1
                    batch_log.append(f"{display_member_name(member)} [{reason}]")

                if not dry_run:
                    sleep_time = max(0.0, delay + random.uniform(0, jitter))
                    await asyncio.sleep(sleep_time)

                if (
                    cooldown_every > 0
                    and not dry_run
                    and successes > 0
                    and successes % cooldown_every == 0
                ):
                    cooldown = cooldown_seconds + random.uniform(0, jitter)
                    print(
                        f"    Cooldown: sleeping {cooldown:.0f} seconds after {successes} invites."
                    )
                    await asyncio.sleep(cooldown)

            state.update(
                {
                    "index": index,
                    "success": successes,
                    "failure": failures,
                    "recent_usernames": recent_usernames[-batch_size:],
                }
            )
            save_progress(progress, resume_path)

            if batch_log and len(batch_log) >= batch_size:
                print(
                    f"    Last {len(batch_log)} processed: "
                    + ", ".join(batch_log[:10])
                )
                batch_log.clear()

        if batch_log:
            print(f"    Last processed: " + ", ".join(batch_log))

        if index >= len(members) or (max_per_target and successes >= max_per_target):
            state["completed"] = True

        save_progress(progress, resume_path)

        print(
            f"  Completed {target!r}: {successes} successes, {failures} failures."
        )


async def run_inviter(args: argparse.Namespace) -> None:
    client = TelegramClient(args.session, args.api_id, args.api_hash)

    try:
        await ensure_authorized(client, args.phone)

        source_path = Path(args.source)
        members_raw = load_members(source_path, args.limit)
        if not members_raw:
            print("No members loaded from source file. Nothing to do.")
            return

        members_dedup = deduplicate_members(members_raw)
        members_filtered = filter_members(
            members_dedup,
            include_bots=args.include_bots,
            include_deleted=args.include_deleted,
            include_channels=args.include_channels,
        )

        me = await client.get_me()
        if me is not None:
            members_filtered = [m for m in members_filtered if m.user_id != me.id]

        if not members_filtered:
            print(
                "All members were filtered out (bots/deleted/channels). "
                "Adjust filters if needed."
            )
            return

        print(
            f"Loaded {len(members_raw)} rows -> {len(members_dedup)} unique -> "
            f"{len(members_filtered)} eligible members from {source_path}"
        )

        progress_path = Path(args.resume_file)
        progress = load_progress(progress_path)
        progress.setdefault("meta", {})["last_run"] = time.time()
        save_progress(progress, progress_path)

        await invite_members_to_targets(
            client=client,
            members=members_filtered,
            targets=args.targets,
            delay=args.delay,
            jitter=args.random_jitter,
            dry_run=args.dry_run,
            batch_size=max(1, args.batch_size),
            cooldown_every=max(0, args.cooldown_every),
            cooldown_seconds=max(0.0, args.cooldown_seconds),
            auto_wait=args.auto_wait,
            resume_path=progress_path,
            progress=progress,
            max_per_target=max(0, args.max_per_target),
        )
    finally:
        await client.disconnect()


def main() -> None:
    args = parse_args()
    load_env(args)
    args = prompt_missing_args(args)
    asyncio.run(run_inviter(args))


if __name__ == "__main__":
    main()

