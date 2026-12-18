"""Authentication, registration, user profile, and admin RBAC routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.logging import record_audit_log
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.db.models import AuditLog, Role, User
from app.db.session import get_db
from app.schemas import TokenResponse, UserLogin, UserOut, UserRegister, UserRoleUpdate

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        role_id=user.role_id,
        role_name=user.role.name if user.role else "",
        created_at=user.created_at,
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegister, request: Request, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=409, detail="Email is already registered.")
    role = db.query(Role).filter(Role.name == "qa_engineer").first()
    if not role:
        raise HTTPException(status_code=500, detail="Default role not initialized.")
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    record_audit_log(
        db,
        action="user_register",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    return _to_user_out(user)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    settings = get_settings()
    role_name = user.role.name if user.role else "qa_engineer"
    access = create_token(user.id, "access", {"role": role_name, "email": user.email})
    refresh = create_token(user.id, "refresh", {"role": role_name})
    record_audit_log(
        db,
        action="user_login",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(refresh_token: str, db: Session = Depends(get_db)):
    try:
        payload = decode_token(refresh_token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid refresh token.") from exc
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Expected refresh token.")
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User unavailable.")
    settings = get_settings()
    role_name = user.role.name if user.role else "qa_engineer"
    return TokenResponse(
        access_token=create_token(user.id, "access", {"role": role_name, "email": user.email}),
        refresh_token=create_token(user.id, "refresh", {"role": role_name}),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return _to_user_out(current_user)


@router.get("/users", response_model=list[UserOut])
def list_users(
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id.asc()).all()
    return [_to_user_out(u) for u in users]


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found.")
    user.role_id = role.id
    if payload.is_active is not None:
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    record_audit_log(
        db,
        action="admin_update_user_role",
        resource_type="user",
        resource_id=str(user.id),
        user_id=admin.id,
        details={"new_role": payload.role_name},
    )
    return _to_user_out(user)


@router.get("/audit-logs")
def list_audit_logs(
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(100).all()
    return [
        {
            "id": l.id,
            "user_id": l.user_id,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "ip_address": l.ip_address,
            "details": l.details,
            "created_at": l.created_at,
        }
        for l in logs
    ]
