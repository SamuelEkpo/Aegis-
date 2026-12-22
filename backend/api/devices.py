from fastapi import APIRouter
from sqlalchemy import select
from typing import List
from db.models import Device
from api.schemas import DeviceCreate, DevicePublic
from api.deps import SessionDep, CurrentUserDep
router=APIRouter(tags=["devices"])
def _pub(d): return {"id":str(d.id),"device_name":d.device_name,"device_type":d.device_type,"platform":d.platform,"platform_version":d.platform_version,"device_status":d.device_status,"created_at":d.created_at}
@router.post("/register", response_model=DevicePublic)
def register_device(body: DeviceCreate, session: SessionDep, current_user: CurrentUserDep):
    d=Device(user_id=current_user.id,device_name=body.device_name,device_type=body.device_type,platform=body.platform,platform_version=body.platform_version,device_status="online")
    session.add(d); session.commit(); session.refresh(d); return _pub(d)
@router.get("", response_model=List[DevicePublic])
@router.get("/", response_model=List[DevicePublic], include_in_schema=False)
def list_devices(session: SessionDep, current_user: CurrentUserDep):
    return [_pub(d) for d in session.execute(select(Device).where(Device.user_id==current_user.id)).scalars().all()]
