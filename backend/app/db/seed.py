import asyncio
import uuid

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal, engine
from app.models import Role, User, UserWorkspaceRole, Workspace
from app.models.enums import UserRole

DEMO_WORKSPACE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")

DEMO_USERS = [
    ("alygnrteam@example.com", "ALYGNR Team", UserRole.ALYGNR_TEAM, None),
    ("admin@example.com", "Demo Company Admin", UserRole.COMPANY_ADMIN, DEMO_WORKSPACE_ID),
    ("member@example.com", "Demo Member", UserRole.MEMBER, DEMO_WORKSPACE_ID),
]


async def seed(password: str) -> None:
    """Create the demo workspace and users. Existing rows are left unchanged."""
    async with SessionLocal.begin() as session:
        if await session.get(Workspace, DEMO_WORKSPACE_ID) is None:
            session.add(Workspace(id=DEMO_WORKSPACE_ID, name="Demo Company"))
            await session.flush()
            print("Created workspace: Demo Company")

        role_ids = {role.name: role.id for role in await session.scalars(select(Role))}

        for email, full_name, role, workspace_id in DEMO_USERS:
            if await session.scalar(select(User.id).where(User.email_id == email)):
                print(f"Already exists: {email}")
                continue
            user = User(
                email_id=email,
                full_name=full_name,
                password_hash=hash_password(password),
            )
            session.add(user)
            await session.flush()
            session.add(
                UserWorkspaceRole(
                    user_id=user.id, workspace_id=workspace_id, role_id=role_ids[role]
                )
            )
            print(f"Created user: {email} ({role})")


async def main() -> None:
    if not settings.SEED_PASSWORD:
        raise SystemExit("Set SEED_PASSWORD in .env before running the seed.")
    try:
        await seed(settings.SEED_PASSWORD)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
