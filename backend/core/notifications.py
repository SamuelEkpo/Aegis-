"""Phase 6 in-app notification inbox helper.

Hooks (task completion/failure, approval needed, device paired) call
create_notification with a dedupe_key so re-runs/resumes never spam
duplicates. Content is bounded and secret-checked by callers' inputs
being ids/titles only -- never tool arguments or credentials.
"""
from sqlalchemy import select

from db.models import Notification


def create_notification(session, user_id, kind, title, body=None,
                        device_id=None, ref_type=None, ref_id=None,
                        dedupe_key=None, commit=True):
    if dedupe_key:
        existing = session.execute(select(Notification).where(
            Notification.user_id == user_id,
            Notification.dedupe_key == dedupe_key)).scalar_one_or_none()
        if existing is not None:
            return existing
    n = Notification(user_id=user_id, device_id=device_id, kind=kind,
                     title=str(title)[:255],
                     body=(str(body)[:1000] if body else None),
                     ref_type=ref_type, ref_id=ref_id,
                     dedupe_key=dedupe_key)
    session.add(n)
    if commit:
        session.commit()
        session.refresh(n)
    else:
        session.flush()
    return n
