"""
Device Management API
Handles ESP32 watch registration, assignment, and status

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import hmac
import logging
import os
from datetime import UTC, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config.database import get_async_db
from models.domain.auth import User
from models.domain.device import Device
from routers.auth.dependencies import require_settings_smart_response
from utils.auth.admin_scope import AdminScope
from utils.auth import get_current_user
from utils.db.rls_request import bind_system_bootstrap_rls_dependency

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/devices", tags=["devices"])


class DeviceRegisterRequest(BaseModel):
    """DeviceRegisterRequest helper."""

    watch_id: str
    mac_address: Optional[str] = None


class DeviceAssignRequest(BaseModel):
    """DeviceAssignRequest helper."""

    student_id: int
    class_id: Optional[int] = None


class DeviceResponse(BaseModel):
    """DeviceResponse helper."""

    id: int
    watch_id: str
    student_id: Optional[int] = None
    student_name: Optional[str] = None
    status: str
    last_seen: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


def _require_device_registration_secret(
    x_device_registration_secret: Optional[str] = Header(None, alias="X-Device-Registration-Secret"),
) -> None:
    """Reject device registration when provisioning secret is missing or wrong."""
    expected = os.getenv("DEVICE_REGISTRATION_SECRET", "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Device registration is not configured (set DEVICE_REGISTRATION_SECRET)",
        )
    if not x_device_registration_secret or not hmac.compare_digest(
        x_device_registration_secret.strip(),
        expected,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid device registration secret",
        )


@router.post("/register", response_model=DeviceResponse)
async def register_device(
    body: DeviceRegisterRequest,
    _secret: None = Depends(_require_device_registration_secret),
    _system_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Register a new ESP32 watch device (requires ``X-Device-Registration-Secret``)."""
    result = await db.execute(select(Device).where(Device.watch_id == body.watch_id))
    existing = result.scalar_one_or_none()
    if existing:
        return existing

    device = Device(
        watch_id=body.watch_id,
        mac_address=body.mac_address,
        status="unassigned",
    )
    db.add(device)
    await db.commit()
    await db.refresh(device)

    logger.info("Registered device: %s", body.watch_id)
    return device


@router.get("", response_model=List[DeviceResponse])
async def list_devices(
    status_filter: Optional[str] = None,
    _scope: AdminScope = Depends(require_settings_smart_response),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """List all devices (superadmin only — Smart Response admin panel)."""
    stmt = select(Device).options(selectinload(Device.student))
    if status_filter:
        stmt = stmt.where(Device.status == status_filter)

    result = await db.execute(stmt)
    devices = result.scalars().all()

    response = []
    for device in devices:
        data = DeviceResponse.model_validate(device).model_dump()
        if device.student:
            data["student_name"] = device.student.name
        response.append(data)

    return response


@router.get("/unassigned", response_model=List[DeviceResponse])
async def list_unassigned_devices(
    _scope: AdminScope = Depends(require_settings_smart_response),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """List unassigned devices (superadmin only)."""
    result = await db.execute(select(Device).where(Device.status == "unassigned"))
    return result.scalars().all()


@router.get("/{watch_id}", response_model=DeviceResponse)
async def get_device(
    watch_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Get device details (authenticated; visible per org/student RLS)."""
    result = await db.execute(select(Device).options(selectinload(Device.student)).where(Device.watch_id == watch_id))
    device = result.scalar_one_or_none()
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )

    data = DeviceResponse.model_validate(device).model_dump()
    if device.student:
        data["student_name"] = device.student.name
    return data


@router.post("/{watch_id}/assign", response_model=DeviceResponse)
async def assign_device(
    watch_id: str,
    body: DeviceAssignRequest,
    _scope: AdminScope = Depends(require_settings_smart_response),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Assign device to student (superadmin only)."""
    result = await db.execute(select(Device).where(Device.watch_id == watch_id))
    device = result.scalar_one_or_none()
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )

    student_result = await db.execute(select(User).where(User.id == body.student_id))
    student = student_result.scalar_one_or_none()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found",
        )

    device.student_id = body.student_id
    device.status = "assigned"
    device.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(device)

    logger.info("Assigned device %s to student %d", watch_id, body.student_id)

    data = DeviceResponse.model_validate(device).model_dump()
    data["student_name"] = student.name
    return data


@router.delete("/{watch_id}/assign")
async def unassign_device(
    watch_id: str,
    _scope: AdminScope = Depends(require_settings_smart_response),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Unassign device from student (superadmin only)."""
    result = await db.execute(select(Device).where(Device.watch_id == watch_id))
    device = result.scalar_one_or_none()
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )

    device.student_id = None
    device.status = "unassigned"
    device.updated_at = datetime.now(UTC)
    await db.commit()

    logger.info("Unassigned device %s", watch_id)
    return {"success": True}


class DeviceStatusResponse(BaseModel):
    """Device status for ESP32 polling (no student PII)."""

    id: int
    watch_id: str
    student_id: Optional[int] = None
    status: str
    last_seen: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


@router.get("/{watch_id}/status", response_model=DeviceStatusResponse)
async def get_device_status(
    watch_id: str,
    _secret: None = Depends(_require_device_registration_secret),
    _system_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Get device status for watch polling (requires ``X-Device-Registration-Secret``)."""
    result = await db.execute(select(Device).where(Device.watch_id == watch_id))
    device = result.scalar_one_or_none()
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        )
    return DeviceStatusResponse.model_validate(device)
