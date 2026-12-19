from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.auth.models import APIKey, RefreshToken, User


def get_user_by_id(db: Session, user_id: UUID) -> User | None:
    return db.get(User, user_id)


def get_user_by_email(db: Session, email: str) -> User | None:
    stmt = select(User).where(User.email == email.lower())
    return db.scalar(stmt)


def create_user(db: Session, *, email: str, full_name: str, password_hash: str) -> User:
    user = User(email=email.lower(), full_name=full_name, password_hash=password_hash)
    db.add(user)
    db.flush()
    return user


def create_refresh_token_record(
    db: Session,
    *,
    user_id: UUID,
    jti: str,
    token_hash: str,
    expires_at: datetime,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> RefreshToken:
    record = RefreshToken(
        user_id=user_id,
        jti=jti,
        token_hash=token_hash,
        expires_at=expires_at,
        user_agent=user_agent[:255] if user_agent else None,
        ip_address=ip_address,
    )
    db.add(record)
    db.flush()
    return record


def get_refresh_token_by_jti(db: Session, jti: str) -> RefreshToken | None:
    stmt = select(RefreshToken).where(RefreshToken.jti == jti)
    return db.scalar(stmt)


def revoke_all_user_refresh_tokens(db: Session, user_id: UUID) -> None:
    stmt = (
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    db.execute(stmt)


def create_api_key_record(
    db: Session,
    *,
    user_id: UUID,
    organization_id: UUID,
    name: str,
    key_prefix: str,
    key_hash: str,
) -> APIKey:
    key = APIKey(
        user_id=user_id,
        organization_id=organization_id,
        name=name.strip(),
        key_prefix=key_prefix,
        key_hash=key_hash,
    )
    db.add(key)
    db.flush()
    return key


def list_user_api_keys(db: Session, user_id: UUID) -> list[APIKey]:
    stmt = (
        select(APIKey)
        .where(APIKey.user_id == user_id)
        .order_by(APIKey.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def get_api_key_by_id(db: Session, key_id: UUID) -> APIKey | None:
    return db.get(APIKey, key_id)
