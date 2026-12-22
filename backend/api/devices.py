# Devices router — register and list devices (user-scoped)
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from core.config import settings
from db import get_session
from db.models import User, Device
from api.schemas import DevicePublic
from api.deps import SessionDep, CurrentUserDep

router = APIRouter(prefix="/api/v1/devices", tags=["devices"])


@router.post("/register")
def register_device(
    device_name: str,
    session: SessionDep,
    current_user: CurrentUserDep,
    device_type: str,
    platform: str,
    platform_version: str = None,
) -> dict:
    """Register a new device for the authenticated user."""
    device = Device(
        user_id=current_user.id,
        device_name=device_name,
        device_type=device_type,
        platform=platform,
        platform_version=platform_version,
        device_status="online",
    )
    session.add(device)
    session.commit()
    session.refresh(device)

    return {
        "id": str(device.id),
        "device_name": device.device_name,
        "device_type": device.device_type,
        "platform": device.platform,
        "platform_version": device.platform_version,
        "device_status": device.device_status,
        "created_at": device.created_at,
    }


@router.get("")
def list_devices(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict:
    """List devices belonging to the authenticated user only."""
    from sqlalchemy import select
    stmt = select(Device).where(Device.user_id == current_user.id)
    devices = session.execute(stmt).scalars().all()
    return {
        "devices": [
            {
                "id": str(d.id),
                "device_name": d.device_name,
                "device_type": d.device_type,
                "platform": d.platform,
                "platform_version": d.platform_version,
                "device_status": d.device_status,
                "created_at": d.created_at,
            }
            for d in devices
        ]
    }