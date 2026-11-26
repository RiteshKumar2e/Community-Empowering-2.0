import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from app.core.config import settings

# Cost 10 (OWASP's minimum for bcrypt) instead of passlib's default 12: about
# 4x faster signups on a small server. Existing cost-12 hashes still verify
# because the cost is stored inside each hash.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=10)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against a hash. Returns False (never raises) for
    accounts without a real hash, e.g. Google-only accounts whose
    password_hash is a placeholder."""
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except (ValueError, TypeError):
        return False

def get_password_hash(password: str) -> str:
    """Hash a password"""
    return pwd_context.hash(password)

# One-time codes (email verification, password reset) are short-lived and
# attempt-limited, so they don't need bcrypt's deliberate slowness: an HMAC
# keyed with SECRET_KEY is just as unreadable from a leaked database and takes
# microseconds instead of ~0.5-2 s per hash on a small server.
_CODE_PREFIX = "hmac$"

def hash_code(code: str) -> str:
    digest = hmac.new(settings.SECRET_KEY.encode(), code.encode(), hashlib.sha256).hexdigest()
    return _CODE_PREFIX + digest

def verify_code(code: str, stored: Optional[str]) -> bool:
    if not stored:
        return False
    if stored.startswith(_CODE_PREFIX):
        return hmac.compare_digest(hash_code(code), stored)
    return verify_password(code, stored)  # codes issued before this change (bcrypt)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token"""
    to_encode = data.copy()
    
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    
    return encoded_jwt

def decode_access_token(token: str) -> Optional[dict]:
    """Decode and verify a JWT token"""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError:
        return None


# --- Login tokens tied to the account --------------------------------------
# Tokens carry the user id ("uid") plus "fp", a keyed fingerprint of the
# password hash and email. Resetting the password or changing the email
# changes the fingerprint, which signs out every older token (a stolen token
# stops working). Older tokens held only "sub" = email; they are accepted
# while ACCEPT_LEGACY_TOKENS is on, which can be switched off once they have
# all expired (ACCESS_TOKEN_EXPIRE_MINUTES after this change was deployed).

def _token_fingerprint(user) -> str:
    material = f"{user.id}:{user.password_hash or ''}:{(user.email or '').lower()}"
    return hmac.new(settings.SECRET_KEY.encode(), material.encode(), hashlib.sha256).hexdigest()[:32]


def issue_user_token(user) -> str:
    """Login token for `user`. The user must already have an id (flush first)."""
    return create_access_token(data={"sub": user.email, "uid": user.id, "fp": _token_fingerprint(user)})


def user_from_token(token: Optional[str], db):
    """The active-or-inactive User a token belongs to, or None if the token is
    missing, invalid, expired or revoked."""
    from app.models.models import User  # local import: models imports core modules

    payload = decode_access_token(token) if token else None
    if not payload:
        return None
    uid, fp = payload.get("uid"), payload.get("fp")
    if uid is not None:
        if not isinstance(uid, int) or not isinstance(fp, str):
            return None
        user = db.query(User).filter(User.id == uid).first()
        if user and user.is_active is not False and hmac.compare_digest(fp, _token_fingerprint(user)):
            return user
        return None
    if not settings.ACCEPT_LEGACY_TOKENS:
        return None
    email = payload.get("sub")
    user = db.query(User).filter(User.email == email).first() if isinstance(email, str) else None
    return user if user and user.is_active is not False else None
