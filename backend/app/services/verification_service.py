"""一卡通材料校验、加密存储、审核与留存清理。"""

import asyncio
import hashlib
import io
import os
import secrets
import tempfile
import warnings
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound, PermissionDenied
from app.models.auth_code import AuthCode
from app.models.enums import (
    USER_ACTIVE,
    USER_PENDING,
    VERIFICATION_APPROVED,
    VERIFICATION_EXPIRED,
    VERIFICATION_PENDING,
    VERIFICATION_REJECTED,
)
from app.models.user import User
from app.models.verification import VerificationMaterial, VerificationRequest
from app.schemas.common import Page, UserOut
from app.schemas.verification import (
    CleanupResultOut,
    VerificationMaterialAdminOut,
    VerificationRequestAdminOut,
    VerificationRequestOut,
)
from app.services import admin_audit_service
from app.services.auth_service import ensure_pending_account_current, is_pending_account_expired

_ENCRYPTION_HEADER = b"AXVR1"
_ALLOWED_FORMATS = {
    "JPEG": ("image/jpeg", "JPEG"),
    "PNG": ("image/png", "PNG"),
    "WEBP": ("image/webp", "WEBP"),
}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _upload_error(message: str) -> AppError:
    return AppError(message, code="invalid_verification_material", status_code=422)


def _encryption_key(settings: Settings) -> bytes:
    configured = settings.verification_encryption_key
    if not configured:
        raise AppError(
            "审核材料加密服务未配置",
            code="storage_unavailable",
            status_code=503,
        )
    return hashlib.sha256(configured.encode("utf-8")).digest()


def _storage_path(settings: Settings, storage_key: str) -> Path:
    if Path(storage_key).name != storage_key:
        raise AppError("审核材料存储标识无效", code="storage_error", status_code=500)
    try:
        root = Path(settings.private_upload_dir).resolve()
    except OSError as exc:
        raise AppError("审核材料存储不可用", code="storage_error", status_code=500) from exc
    return root / storage_key


def _canonicalize_image(raw: bytes, settings: Settings) -> tuple[bytes, str]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as probe:
                actual_format = (probe.format or "").upper()
                if actual_format not in _ALLOWED_FORMATS:
                    raise _upload_error("仅支持 JPEG、PNG 或 WebP 图片")
                width, height = probe.size
                if width <= 0 or height <= 0 or width * height > settings.image_max_pixels:
                    raise _upload_error("图片像素尺寸超出限制")
                probe.verify()

            with Image.open(io.BytesIO(raw)) as source:
                image = ImageOps.exif_transpose(source)
                image.load()
                media_type, output_format = _ALLOWED_FORMATS[actual_format]
                output = io.BytesIO()
                if output_format == "JPEG":
                    if image.mode != "RGB":
                        image = image.convert("RGB")
                elif output_format == "PNG":
                    if image.mode not in {"RGB", "RGBA"}:
                        image = image.convert("RGBA" if "transparency" in image.info else "RGB")
                else:
                    if image.mode not in {"RGB", "RGBA"}:
                        image = image.convert("RGB")
                # Pillow 会从 image.info 自动回写 ICC 等元数据；审核材料必须全部剥离。
                image.info.clear()
                if output_format == "JPEG":
                    image.save(output, format="JPEG", quality=85, optimize=True)
                elif output_format == "PNG":
                    image.save(output, format="PNG", optimize=True)
                else:
                    image.save(output, format="WEBP", quality=85, method=6)
                return output.getvalue(), media_type
    except AppError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise _upload_error("图片像素尺寸超出限制") from None
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise _upload_error("文件不是有效图片或图片已损坏") from None


def _encrypt(plain: bytes, settings: Settings) -> bytes:
    nonce = secrets.token_bytes(12)
    cipher = AESGCM(_encryption_key(settings)).encrypt(nonce, plain, _ENCRYPTION_HEADER)
    return _ENCRYPTION_HEADER + nonce + cipher


def _decrypt(ciphertext: bytes, settings: Settings) -> bytes:
    if not ciphertext.startswith(_ENCRYPTION_HEADER) or len(ciphertext) < 34:
        raise AppError("审核材料无法读取", code="storage_error", status_code=500)
    nonce_start = len(_ENCRYPTION_HEADER)
    nonce = ciphertext[nonce_start : nonce_start + 12]
    payload = ciphertext[nonce_start + 12 :]
    key = _encryption_key(settings)
    try:
        return AESGCM(key).decrypt(nonce, payload, _ENCRYPTION_HEADER)
    except Exception as exc:
        raise AppError("审核材料无法读取", code="storage_error", status_code=500) from exc


def _write_private(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(prefix=".verification-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(payload)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            Path(temp_name).unlink(missing_ok=True)
        except OSError:
            pass
        raise


async def _write_encrypted_file(path: Path, payload: bytes) -> None:
    try:
        await asyncio.to_thread(_write_private, path, payload)
    except OSError as exc:
        raise AppError("审核材料存储失败", code="storage_error", status_code=500) from exc


async def _read_encrypted_file(path: Path) -> bytes:
    try:
        return await asyncio.to_thread(path.read_bytes)
    except FileNotFoundError as exc:
        raise NotFound("审核材料不存在") from exc
    except OSError as exc:
        raise AppError("审核材料读取失败", code="storage_error", status_code=500) from exc


async def _delete_material_files(settings: Settings, materials: list[VerificationMaterial]) -> None:
    for material in materials:
        path = _storage_path(settings, material.storage_key)
        try:
            await asyncio.to_thread(path.unlink, missing_ok=True)
        except OSError as exc:
            raise AppError("审核材料清理失败", code="storage_error", status_code=500) from exc


async def _prepare_upload(upload: UploadFile, settings: Settings) -> tuple[bytes, str, int, str]:
    raw = await upload.read(settings.verification_max_file_bytes + 1)
    await upload.close()
    if not raw:
        raise _upload_error("审核图片不能为空")
    if len(raw) > settings.verification_max_file_bytes:
        raise _upload_error("审核图片大小超出限制")
    canonical, media_type = await asyncio.to_thread(_canonicalize_image, raw, settings)
    return canonical, media_type, len(canonical), hashlib.sha256(canonical).hexdigest()


def request_out(request: VerificationRequest) -> VerificationRequestOut:
    return VerificationRequestOut(
        id=request.id,
        method="campus_card",
        status=request.status,
        review_reason=request.review_reason,
        reviewed_at=_as_utc(request.reviewed_at) if request.reviewed_at else None,
        expires_at=_as_utc(request.expires_at),
        created_at=_as_utc(request.created_at),
        material_count=len(request.materials),
    )


def admin_request_out(request: VerificationRequest) -> VerificationRequestAdminOut:
    return VerificationRequestAdminOut(
        **request_out(request).model_dump(),
        user=UserOut.model_validate(request.user),
        reviewer_id=request.reviewer_id,
        materials=[
            VerificationMaterialAdminOut(
                id=material.id,
                media_type=material.media_type,
                size=material.size,
                sha256=material.sha256,
                created_at=_as_utc(material.created_at),
            )
            for material in request.materials
        ],
    )


async def create_request(
    db: AsyncSession,
    settings: Settings,
    user: User,
    uploads: list[UploadFile],
) -> VerificationRequestOut:
    if user.status != USER_PENDING or user.verification_method != "campus_card":
        raise PermissionDenied("当前账号不能提交一卡通审核")
    if not uploads or len(uploads) > settings.verification_max_files:
        raise _upload_error(f"请上传 1 至 {settings.verification_max_files} 张图片")
    _encryption_key(settings)
    locked_user = await db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        locked_user is None
        or locked_user.status != USER_PENDING
        or locked_user.verification_method != "campus_card"
    ):
        raise PermissionDenied("当前账号不能提交一卡通审核")
    ensure_pending_account_current(locked_user)
    user = locked_user
    existing = await db.scalar(
        select(VerificationRequest.id).where(
            VerificationRequest.user_id == user.id,
            VerificationRequest.status == VERIFICATION_PENDING,
        )
    )
    if existing is not None:
        raise Conflict("已有待审核申请，请勿重复提交")

    prepared = [await _prepare_upload(upload, settings) for upload in uploads]
    now = _utcnow()
    request = VerificationRequest(
        user_id=user.id,
        method="campus_card",
        status=VERIFICATION_PENDING,
        expires_at=min(
            now + timedelta(days=30),
            _as_utc(user.created_at) + timedelta(days=30),
        ),
        materials=[],
    )
    db.add(request)
    await db.flush()
    written_paths: list[Path] = []
    try:
        for canonical, media_type, size, digest in prepared:
            storage_key = f"{secrets.token_hex(24)}.bin"
            path = _storage_path(settings, storage_key)
            await _write_encrypted_file(path, _encrypt(canonical, settings))
            written_paths.append(path)
            request.materials.append(
                VerificationMaterial(
                    storage_key=storage_key,
                    media_type=media_type,
                    size=size,
                    sha256=digest,
                )
            )
        await db.commit()
    except Exception:
        await db.rollback()
        for path in written_paths:
            try:
                await asyncio.to_thread(path.unlink, missing_ok=True)
            except OSError:
                pass
        raise
    refreshed = await get_request(db, request.id)
    return request_out(refreshed)


async def get_latest_for_user(db: AsyncSession, user: User) -> VerificationRequestOut:
    result = await db.execute(
        select(VerificationRequest)
        .where(VerificationRequest.user_id == user.id)
        .order_by(VerificationRequest.created_at.desc(), VerificationRequest.id.desc())
        .limit(1)
    )
    request = result.scalar_one_or_none()
    if request is None:
        raise NotFound("尚未提交审核申请")
    return request_out(request)


async def get_request(
    db: AsyncSession, request_id: int, *, for_update: bool = False
) -> VerificationRequest:
    statement = select(VerificationRequest).where(VerificationRequest.id == request_id)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    result = await db.execute(statement)
    request = result.scalar_one_or_none()
    if request is None:
        raise NotFound("审核申请不存在")
    return request


async def list_requests(
    db: AsyncSession, *, status: str | None, limit: int, offset: int
) -> Page[VerificationRequestAdminOut]:
    where = []
    if status is not None:
        where.append(VerificationRequest.status == status)
    total = int(await db.scalar(select(func.count(VerificationRequest.id)).where(*where)) or 0)
    result = await db.execute(
        select(VerificationRequest)
        .where(*where)
        .order_by(VerificationRequest.created_at.asc(), VerificationRequest.id.asc())
        .limit(limit)
        .offset(offset)
    )
    items = [admin_request_out(item) for item in result.scalars().unique()]
    return Page(items=items, total=total, limit=limit, offset=offset)


async def read_material(
    db: AsyncSession,
    settings: Settings,
    *,
    request_id: int,
    material_id: int,
    actor_user_id: int,
) -> tuple[bytes, str]:
    request = await get_request(db, request_id, for_update=True)
    now = _utcnow()
    unavailable = False
    if request.status == VERIFICATION_PENDING and _as_utc(request.expires_at) <= now:
        request.status = VERIFICATION_EXPIRED
        unavailable = True
    elif request.status in {VERIFICATION_APPROVED, VERIFICATION_EXPIRED}:
        unavailable = True
    elif request.status == VERIFICATION_REJECTED:
        unavailable = (
            request.reviewed_at is None or _as_utc(request.reviewed_at) + timedelta(days=7) <= now
        )
    elif request.status != VERIFICATION_PENDING:
        unavailable = True
    if unavailable:
        await _purge_materials(db, settings, request)
        raise AppError(
            "审核材料已不可用",
            code="verification_material_unavailable",
            status_code=410,
        )

    material = next((item for item in request.materials if item.id == material_id), None)
    if material is None:
        raise NotFound("审核材料不存在")
    _encryption_key(settings)
    path = _storage_path(settings, material.storage_key)
    encrypted = await _read_encrypted_file(path)
    plain = await asyncio.to_thread(_decrypt, encrypted, settings)
    admin_audit_service.add_entry(
        db,
        actor_user_id=actor_user_id,
        action="verification.material_viewed",
        target_type="verification_material",
        target_id=material.id,
    )
    await db.commit()
    return plain, material.media_type


async def _purge_materials(
    db: AsyncSession,
    settings: Settings,
    request: VerificationRequest,
    *,
    commit: bool = True,
) -> int:
    materials = list(request.materials)
    try:
        await _delete_material_files(settings, materials)
    except AppError:
        await db.rollback()
        raise
    request.materials.clear()
    if commit:
        try:
            await db.commit()
        except Exception:
            await db.rollback()
            raise
    return len(materials)


async def release_expired_pending_identity(
    db: AsyncSession,
    settings: Settings,
    *,
    student_id: str,
    campus_email: str | None,
    now: datetime | None = None,
) -> int:
    """注册前惰性释放同学号或邮箱的过期待验证账号。"""
    current = _as_utc(now) if now is not None else _utcnow()
    identity_filters = [User.student_id == student_id]
    if campus_email is not None:
        identity_filters.append(User.campus_email == campus_email)
    result = await db.execute(
        select(User)
        .where(
            User.status == USER_PENDING,
            User.created_at <= current - timedelta(days=30),
            or_(*identity_filters),
        )
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    expired_users = list(result.scalars().unique())
    for user in expired_users:
        if not is_pending_account_expired(user, now=current):
            continue
        requests_result = await db.execute(
            select(VerificationRequest)
            .where(VerificationRequest.user_id == user.id)
            .order_by(VerificationRequest.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        for request in requests_result.scalars().unique():
            if request.materials:
                await _purge_materials(db, settings, request, commit=False)
            await db.delete(request)
        if user.campus_email:
            await db.execute(delete(AuthCode).where(AuthCode.campus_email == user.campus_email))
        await db.delete(user)
    if expired_users:
        # 先落 DELETE，确保随后同一事务内的 INSERT 不触发旧唯一键。
        await db.flush()
    return len(expired_users)


async def decide_request(
    db: AsyncSession,
    settings: Settings,
    *,
    request_id: int,
    admin: User,
    decision: str,
    reason: str | None,
) -> VerificationRequestAdminOut:
    user_id = await db.scalar(
        select(VerificationRequest.user_id).where(VerificationRequest.id == request_id)
    )
    if user_id is None:
        raise NotFound("审核申请不存在")
    target = await db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    related_result = await db.execute(
        select(VerificationRequest)
        .where(VerificationRequest.user_id == user_id)
        .order_by(VerificationRequest.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    related_requests = list(related_result.scalars().unique())
    request = next((item for item in related_requests if item.id == request_id), None)
    if request is None:
        raise NotFound("审核申请不存在")
    if request.status != VERIFICATION_PENDING:
        raise Conflict("该申请已完成审核")
    if (
        target is None
        or target.status != USER_PENDING
        or target.verification_method != "campus_card"
    ):
        await db.rollback()
        raise Conflict("申请人账号状态已变化，不能继续审核")
    if is_pending_account_expired(target):
        request.status = VERIFICATION_EXPIRED
        for related in related_requests:
            if related.materials:
                await _purge_materials(db, settings, related, commit=False)
        await db.commit()
        raise Conflict("申请人待验证账号已过期，不能继续审核")
    if _as_utc(request.expires_at) <= _utcnow():
        request.status = VERIFICATION_EXPIRED
        await _purge_materials(db, settings, request)
        raise Conflict("该申请已过期")
    normalized_reason = reason.strip() if reason else None
    if decision == VERIFICATION_REJECTED and not normalized_reason:
        raise AppError("拒绝申请时必须填写理由", code="review_reason_required", status_code=422)

    if decision == VERIFICATION_APPROVED:
        try:
            await _delete_material_files(
                settings,
                [material for related in related_requests for material in related.materials],
            )
        except AppError:
            await db.rollback()
            raise
        for related in related_requests:
            related.materials.clear()
            if related.id != request.id and related.status == VERIFICATION_PENDING:
                related.status = VERIFICATION_EXPIRED
        target.status = USER_ACTIVE
    request.status = decision
    request.reviewer_id = admin.id
    request.review_reason = normalized_reason
    request.reviewed_at = _utcnow()
    admin_audit_service.add_entry(
        db,
        actor_user_id=admin.id,
        action=(
            "verification.approved"
            if decision == VERIFICATION_APPROVED
            else "verification.rejected"
        ),
        target_type="verification_request",
        target_id=request.id,
        reason=normalized_reason,
    )
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    return admin_request_out(await get_request(db, request.id))


async def cleanup_retained_materials(
    db: AsyncSession, settings: Settings, *, now: datetime | None = None
) -> CleanupResultOut:
    now = _as_utc(now) if now is not None else _utcnow()
    expired_requests = 0
    deleted_materials = 0
    deleted_users = 0
    stale_cutoff = now - timedelta(days=30)
    stale_users_result = await db.execute(
        select(User)
        .where(
            User.status == USER_PENDING,
            User.created_at <= stale_cutoff,
        )
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    for user in stale_users_result.scalars().unique():
        if user.status != USER_PENDING or _as_utc(user.created_at) > stale_cutoff:
            continue
        user_requests_result = await db.execute(
            select(VerificationRequest)
            .where(VerificationRequest.user_id == user.id)
            .order_by(VerificationRequest.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        for request in user_requests_result.scalars().unique():
            if request.status == VERIFICATION_PENDING and _as_utc(request.expires_at) <= now:
                expired_requests += 1
            if request.materials:
                deleted_materials += await _purge_materials(db, settings, request, commit=False)
            await db.delete(request)
        if user.campus_email:
            await db.execute(delete(AuthCode).where(AuthCode.campus_email == user.campus_email))
        await db.delete(user)
        deleted_users += 1

    # 过期账号统一按“用户 -> 申请”加锁并清除后，剩余申请只涉及留存状态，
    # 不再反向等待用户锁，避免与提交或审核事务形成锁顺序环。
    await db.flush()
    result = await db.execute(
        select(VerificationRequest)
        .order_by(VerificationRequest.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    for request in result.scalars().unique():
        should_purge = request.status == VERIFICATION_APPROVED
        if request.status == VERIFICATION_PENDING and _as_utc(request.expires_at) <= now:
            request.status = VERIFICATION_EXPIRED
            expired_requests += 1
            should_purge = True
        elif (
            request.status == VERIFICATION_REJECTED
            and request.reviewed_at is not None
            and _as_utc(request.reviewed_at) + timedelta(days=7) <= now
        ):
            should_purge = True
        if should_purge and request.materials:
            deleted_materials += await _purge_materials(db, settings, request, commit=False)
    await db.commit()
    return CleanupResultOut(
        expired_requests=expired_requests,
        deleted_materials=deleted_materials,
        deleted_users=deleted_users,
    )
