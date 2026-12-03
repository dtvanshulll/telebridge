"""Command-line interface for TeleBridge.

Provides ``telebridge login`` to generate a Telethon session string for the
userbot backend, and ``telebridge version`` to print the installed version.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from collections.abc import Sequence


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="telebridge",
        description="TeleBridge command line tools",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    login_parser = subparsers.add_parser(
        "login",
        help="Log in interactively and print a session string for the userbot backend",
    )
    login_parser.add_argument("--api-id", type=int, default=None, help="Telegram API ID")
    login_parser.add_argument("--api-hash", default=None, help="Telegram API hash")
    login_parser.add_argument("--phone", default=None, help="Phone number in international format")

    subparsers.add_parser("version", help="Print the TeleBridge version")
    return parser


async def _run_login(args: argparse.Namespace) -> int:
    try:
        from telethon import TelegramClient
        from telethon.errors import (
            ApiIdInvalidError,
            PasswordHashInvalidError,
            PhoneCodeExpiredError,
            PhoneCodeInvalidError,
            PhoneNumberInvalidError,
            SessionPasswordNeededError,
        )
        from telethon.sessions import StringSession
    except ImportError:
        print(
            "Telethon is required for 'telebridge login'.\n"
            "Install it with: pip install 'telebridge[userbot]'",
            file=sys.stderr,
        )
        return 1

    api_id = args.api_id
    if api_id is None:
        raw = await asyncio.to_thread(input, "API ID: ")
        try:
            api_id = int(raw.strip())
        except ValueError:
            print("API ID must be an integer.", file=sys.stderr)
            return 1

    api_hash = args.api_hash
    if api_hash is None:
        api_hash = (await asyncio.to_thread(input, "API hash: ")).strip()
    phone = args.phone
    if phone is None:
        phone = (await asyncio.to_thread(input, "Phone number (international format, e.g. +123456789): ")).strip()

    if not api_hash or not phone:
        print("API hash and phone number are required.", file=sys.stderr)
        return 1

    client = TelegramClient(StringSession(), api_id, api_hash)
    try:
        await client.connect()
        sent_code = await client.send_code_request(phone)
        code = (await asyncio.to_thread(input, "Login code you received: ")).replace(" ", "")
        try:
            await client.sign_in(phone=phone, code=code, phone_code_hash=sent_code.phone_code_hash)
        except SessionPasswordNeededError:
            password = await asyncio.to_thread(getpass.getpass, "Two-step verification password: ")
            try:
                await client.sign_in(password=password)
            except PasswordHashInvalidError:
                print("Incorrect Telegram password.", file=sys.stderr)
                return 1
        except PhoneCodeInvalidError:
            print("Incorrect login code.", file=sys.stderr)
            return 1
        except PhoneCodeExpiredError:
            print("Login code expired. Run 'telebridge login' again.", file=sys.stderr)
            return 1
        except PhoneNumberInvalidError:
            print("Invalid phone number. Use international format, e.g. +123456789.", file=sys.stderr)
            return 1

        if not await client.is_user_authorized():
            print("Authorization failed. Please try again.", file=sys.stderr)
            return 1
    except ApiIdInvalidError:
        print("Invalid API ID or API hash.", file=sys.stderr)
        return 1
    except (asyncio.TimeoutError, ConnectionError, OSError):
        print("Could not connect to Telegram servers. Check your network.", file=sys.stderr)
        return 1
    finally:
        await client.disconnect()

    session_string = client.session.save()  # type: ignore[union-attr]
    print("\nLogin successful! Add this to your .env file:\n")
    print(f"TELEBRIDGE_SESSION_STRING={session_string}")
    print(
        "\nOr pass it in code:\n\n"
        "    app.setup(session_string=\"...\")\n"
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "version":
        from .version import version

        print(f"TeleBridge {version}")
        return 0

    if args.command == "login":
        try:
            return asyncio.run(_run_login(args))
        except KeyboardInterrupt:
            print("\nLogin cancelled.")
            return 130

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
