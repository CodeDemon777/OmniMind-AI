from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, Request, Response, status
import jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_api_key,
    generate_csrf_token,
    hash_password,
    hash_token,
    needs_rehash,
    verify_password,
)
from app.modules.audit.service import extract_request_meta, record_event
from app.modules.auth.dependencies import require_org_access
from app.modules.auth.models import APIKey, User
from app.modules.auth.repository import (
    create_api_key_record,
    create_refresh_token_record,
    create_user,
    get_api_key_by_id,
    get_refresh_token_by_jti,
    get_user_by_email,
    list_user_api_keys,
    revoke_all_user_refresh_tokens,
)
from app.modules.auth.schemas import (
    APIKeyCreateRequest,
    APIKeyCreatedResponse,
    AuthResponse,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UserResponse,
)
from app.modules.organizations.models import MemberRole

settings = get_settings()


def _set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
) -> None:
    domain = settings.auth_cookie_domain or None
    response.set_cookie(
        key=settings.access_cookie_name,
        value=access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
        domain=domain,
    )
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_expire_days * 86400,
        path="/",
        domain=domain,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_expire_days * 86400,
        path="/",
        domain=domain,
    )


def clear_auth_cookies(response: Response) -> None:
    domain = settings.auth_cookie_domain or None
    for name in (
        settings.access_cookie_name,
        settings.refresh_cookie_name,
        settings.csrf_cookie_name,
    ):
        response.delete_cookie(key=name, path="/", domain=domain)


def _issue_session(
    db: Session,
    user: User,
    request: Request,
    response: Response,
) -> AuthResponse:
    access_token, access_expires_at = create_access_token(
        user_id=str(user.id),
        email=user.email,
        is_super_admin=user.is_super_admin,
    )
    refresh_token, jti, refresh_expires_at = create_refresh_token(user_id=str(user.id))
    csrf_token = generate_csrf_token()
    ip, ua = extract_request_meta(request)

    create_refresh_token_record(
        db,
        user_id=user.id,
        jti=jti,
        token_hash=hash_token(refresh_token),
        expires_at=refresh_expires_at,
        user_agent=ua,
        ip_address=ip,
    )

    _set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
    )

    return AuthResponse(
        user=UserResponse.model_validate(user),
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=access_expires_at,
        csrf_token=csrf_token,
    )


def register_user(
    db: Session,
    payload: RegisterRequest,
    request: Request,
    response: Response,
) -> AuthResponse:
    existing = get_user_by_email(db, payload.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = create_user(
        db,
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    user.last_login_at = datetime.now(timezone.utc)
    auth_response = _issue_session(db, user, request, response)
    record_event(
        db,
        action="auth.register",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        details={"email": user.email},
        request=request,
    )
    db.commit()
    return auth_response


def login_user(
    db: Session,
    payload: LoginRequest,
    request: Request,
    response: Response,
) -> AuthResponse:
    user = get_user_by_email(db, payload.email)
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled.",
        )

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    user.last_login_at = datetime.now(timezone.utc)
    auth_response = _issue_session(db, user, request, response)
    record_event(
        db,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        request=request,
    )
    db.commit()
    return auth_response


def refresh_session(
    db: Session,
    raw_refresh_token: str,
    request: Request,
    response: Response,
) -> AuthResponse:
    try:
        payload = decode_token(raw_refresh_token, expected_type="refresh")
        jti = str(payload.get("jti"))
        user_id = UUID(str(payload.get("sub")))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        )

    record = get_refresh_token_by_jti(db, jti)
    now = datetime.now(timezone.utc)
    if not record or record.token_hash != hash_token(raw_refresh_token):
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not recognized.",
        )
    if record.revoked_at is not None:
        # Possible token reuse attack — revoke all active refresh tokens for this user
        revoke_all_user_refresh_tokens(db, user_id)
        db.commit()
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has already been revoked. Please sign in again.",
        )
    if record.expires_at < now:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired.",
        )

    user = db.get(User, user_id)
    if not user or not user.is_active:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or disabled.",
        )

    # Rotate refresh token
    access_token, access_expires_at = create_access_token(
        user_id=str(user.id),
        email=user.email,
        is_super_admin=user.is_super_admin,
    )
    new_refresh_token, new_jti, new_expires_at = create_refresh_token(user_id=str(user.id))
    csrf_token = generate_csrf_token()
    ip, ua = extract_request_meta(request)

    record.revoked_at = now
    record.replaced_by_jti = new_jti

    create_refresh_token_record(
        db,
        user_id=user.id,
        jti=new_jti,
        token_hash=hash_token(new_refresh_token),
        expires_at=new_expires_at,
        user_agent=ua,
        ip_address=ip,
    )
    db.commit()

    _set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=new_refresh_token,
        csrf_token=csrf_token,
    )

    return AuthResponse(
        user=UserResponse.model_validate(user),
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_at=access_expires_at,
        csrf_token=csrf_token,
    )


def logout_user(
    db: Session,
    raw_refresh_token: str | None,
    user: User | None,
    request: Request,
    response: Response,
) -> None:
    if raw_refresh_token:
        try:
            payload = decode_token(raw_refresh_token, expected_type="refresh")
            jti = str(payload.get("jti"))
            record = get_refresh_token_by_jti(db, jti)
            if record and record.revoked_at is None:
                record.revoked_at = datetime.now(timezone.utc)
        except jwt.InvalidTokenError:
            pass

    if user is not None:
        record_event(
            db,
            action="auth.logout",
            resource_type="user",
            resource_id=str(user.id),
            actor_user_id=user.id,
            request=request,
        )
    db.commit()
    clear_auth_cookies(response)


def update_profile(
    db: Session,
    user: User,
    payload: UpdateProfileRequest,
    request: Request,
) -> User:
    user.full_name = payload.full_name
    record_event(
        db,
        action="user.profile_updated",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        details={"full_name": payload.full_name},
        request=request,
    )
    db.commit()
    db.refresh(user)
    return user


def change_password(
    db: Session,
    user: User,
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
) -> None:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    user.password_hash = hash_password(payload.new_password)
    revoke_all_user_refresh_tokens(db, user.id)
    record_event(
        db,
        action="user.password_changed",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        request=request,
    )
    db.commit()
    clear_auth_cookies(response)


def create_api_key(
    db: Session,
    user: User,
    payload: APIKeyCreateRequest,
    request: Request,
) -> APIKeyCreatedResponse:
    require_org_access(db, payload.organization_id, user, min_role=MemberRole.ANALYST)
    raw_key, key_prefix, key_hash = generate_api_key()
    key = create_api_key_record(
        db,
        user_id=user.id,
        organization_id=payload.organization_id,
        name=payload.name,
        key_prefix=key_prefix,
        key_hash=key_hash,
    )
    record_event(
        db,
        action="api_key.created",
        resource_type="api_key",
        resource_id=str(key.id),
        actor_user_id=user.id,
        organization_id=payload.organization_id,
        details={"name": key.name, "prefix": key.key_prefix},
        request=request,
    )
    db.commit()
    db.refresh(key)
    return APIKeyCreatedResponse(
        id=key.id,
        organization_id=key.organization_id,
        name=key.name,
        key_prefix=key.key_prefix,
        is_active=key.is_active,
        expires_at=key.expires_at,
        last_used_at=key.last_used_at,
        created_at=key.created_at,
        raw_key=raw_key,
    )


def get_api_keys(db: Session, user: User) -> list[APIKey]:
    return list_user_api_keys(db, user.id)


def revoke_api_key(
    db: Session,
    user: User,
    key_id: UUID,
    request: Request,
) -> None:
    key = get_api_key_by_id(db, key_id)
    if not key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found.")
    if key.user_id != user.id and not user.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only revoke your own API keys.",
        )
    key.is_active = False
    record_event(
        db,
        action="api_key.revoked",
        resource_type="api_key",
        resource_id=str(key.id),
        actor_user_id=user.id,
        organization_id=key.organization_id,
        request=request,
    )
    db.commit()
