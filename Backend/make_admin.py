"""Make an existing account an administrator: python make_admin.py you@example.com"""
import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env")     # before the database address is read

from db.database import AsyncSessionLocal, UserRole, init_db  # noqa: E402
from routes.auth import find_accounts  # noqa: E402


async def make_admin(email: str) -> str:
    await init_db()
    async with AsyncSessionLocal() as db:
        accounts = await find_accounts(db, email)
        if not accounts:
            raise LookupError("No account has this email. Create it on the website first, then run this again.")
        accounts[0].role = UserRole.admin
        await db.commit()
        return accounts[0].email


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    try:
        email = asyncio.run(make_admin(sys.argv[1]))
    except LookupError as exc:
        raise SystemExit(str(exc)) from None
    print(f"{email} is now an administrator. Sign out and in again to see the Admin page.")
