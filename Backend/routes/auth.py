import asyncio
import logging
import os
import secrets
from datetime import datetime, timedelta
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import AfterValidator, BaseModel, EmailStr

from core.guardrails import rate_limit
from core.inputs import Text
from core.site import load_site
from db.database import get_db, User, UserRole

logger = logging.getLogger(__name__)
router = APIRouter()

# ─── Config ───────────────────────────────────────────────
PUBLIC_SECRETS  = {"", "changeme", "your_super_secret_key_change_this"}   # defaults this project has published


def load_secret() -> str:
    """The JWT signing key. Outside development and test, a missing or published key stops the server."""
    secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if secret.lower() not in PUBLIC_SECRETS:
        if len(secret) < 32:
            logger.warning("JWT_SECRET_KEY is short. Use at least 32 random characters.")
        return secret
    if os.getenv("APP_ENV", "production").strip().lower() not in ("development", "test"):
        raise RuntimeError(
            "JWT_SECRET_KEY is missing or is a published example value. Set it in Backend/.env to the output of: "
            'python -c "import secrets; print(secrets.token_urlsafe(48))" '
            "(or set APP_ENV=development to use a temporary key)."
        )
    logger.warning(
        "JWT_SECRET_KEY is not set, so a temporary key is in use. Everyone is signed out whenever the server restarts."
    )
    return secrets.token_urlsafe(48)


SECRET_KEY      = load_secret()
ALGORITHM       = os.getenv("JWT_ALGORITHM") or "HS256"
if ALGORITHM not in ("HS256", "HS384", "HS512"):
    raise RuntimeError("JWT_ALGORITHM must be HS256, HS384 or HS512.")
EXPIRE_MINUTES  = int(os.getenv("JWT_EXPIRE_MINUTES") or 60)

pwd_context     = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme   = OAuth2PasswordBearer(tokenUrl="/auth/login")

# ─── Schemas ──────────────────────────────────────────────
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES  = 72    # bcrypt ignores everything after this
MAX_NAME_LENGTH     = 100


def _clean_name(name: str) -> str:
    name = " ".join("".join(c if c.isprintable() else " " for c in name).split())
    if not name:
        raise ValueError("Please enter your name.")
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f"Your name is too long. The limit is {MAX_NAME_LENGTH} characters.")
    return name


def _check_new_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Your password must have at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password.encode("utf-8", "surrogatepass")) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Your password is too long. The limit is {MAX_PASSWORD_BYTES} English characters.")
    if not password.isprintable():
        raise ValueError("Your password contains a character that cannot be used.")
    return password


class RegisterRequest(BaseModel):
    email:    EmailStr
    name:     Annotated[Text, AfterValidator(_clean_name)]
    password: Annotated[str, AfterValidator(_check_new_password)]
    role:     UserRole = UserRole.student

class TokenResponse(BaseModel):
    access_token: str
    token_type:   str = "bearer"
    user:         dict

class UserOut(BaseModel):
    id:    int
    email: str
    name:  str
    role:  str

# ─── Helpers ──────────────────────────────────────────────
def _bcrypt_input(password: str) -> bytes:
    """bcrypt reads 72 bytes, not characters. Accounts made before the limit was enforced still match."""
    return password.encode("utf-8", "surrogatepass")[:MAX_PASSWORD_BYTES]

def hash_password(password: str) -> str:
    return pwd_context.hash(_bcrypt_input(password))

def verify_password(plain: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(_bcrypt_input(plain), hashed)
    except (ValueError, TypeError):     # a NUL byte in the password, or a damaged hash
        return False

# Checked when there is no such account, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))

def create_token(data: dict) -> str:
    payload = data.copy()
    payload["exp"] = datetime.utcnow() + timedelta(minutes=EXPIRE_MINUTES)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def user_id_from_token(token: str) -> Optional[int]:
    """The user a valid token was issued to, else None."""
    try:
        return int(jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])["sub"])
    except (JWTError, KeyError, TypeError, ValueError):
        return None

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db)
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Your session has ended. Please sign in again.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    user_id = user_id_from_token(token)
    if user_id is None:
        raise credentials_error

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise credentials_error
    return user

def require_role(*roles: UserRole):
    """Dependency factory for role-based access control (RBAC)."""
    async def checker(current_user: User = Depends(get_current_user)):
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account does not have access to this."
            )
        return current_user
    return checker

async def find_accounts(db: AsyncSession, email: str) -> list[User]:
    """Accounts with this email in any letter case, an exact match first (older accounts kept their capitals)."""
    email = email.strip()
    result = await db.execute(
        select(User).where(func.lower(User.email) == func.lower(email)).order_by(User.email != email, User.id)
    )
    return list(result.scalars().all())

# ─── Routes ───────────────────────────────────────────────
@router.post("/register", response_model=TokenResponse, dependencies=[Depends(rate_limit("register"))])
async def register(data: RegisterRequest, db: AsyncSession = Depends(get_db)):
    if data.role not in (UserRole.student, UserRole.faculty):
        raise HTTPException(status_code=403, detail="You can only register as a student or faculty member.")
    if not (await load_site(db)).allow_registration:
        raise HTTPException(status_code=403, detail="New accounts are turned off at the moment.")

    already_registered = HTTPException(status_code=400, detail="This email is already registered. Please sign in instead.")
    if await find_accounts(db, data.email):
        raise already_registered

    user = User(
        email=data.email.lower(),
        name=data.name,
        hashed_password=await asyncio.to_thread(hash_password, data.password),
        role=data.role
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:      # registered twice at the same moment
        raise already_registered from None
    await db.refresh(user)

    token = create_token({"sub": str(user.id), "role": user.role.value})
    return TokenResponse(
        access_token=token,
        user={"id": user.id, "email": user.email, "name": user.name, "role": user.role.value}
    )


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit("login"))])
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db:   AsyncSession = Depends(get_db)
):
    accounts = await find_accounts(db, form.username)
    user = None
    for account in accounts or [None]:
        hashed = (account and account.hashed_password) or _DUMMY_HASH
        if await asyncio.to_thread(verify_password, form.password, hashed) and account and account.hashed_password:
            user = account
            break

    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_token({"sub": str(user.id), "role": user.role.value})
    return TokenResponse(
        access_token=token,
        user={"id": user.id, "email": user.email, "name": user.name, "role": user.role.value}
    )


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)):
    return UserOut(
        id=current_user.id,
        email=current_user.email,
        name=current_user.name,
        role=current_user.role.value
    )
