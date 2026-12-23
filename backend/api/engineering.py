"""Engineering workspace API (Phase 4): projects, X-Ray scan, Project DNA
notes, Digital Twin v1, impact/regression, Sentinel findings.

Owner-scoped throughout (cross-user access is 404, never 403-with-detail).
Project files live only under <authorized_root>/<user_id>/projects/<id>;
clients never supply filesystem paths for the project root, and uploaded
relative paths are confined to that directory. repo_url is metadata only:
the server does not clone or fetch it in Phase 4.
"""
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from api.deps import CurrentUserDep, SessionDep
from api.schemas import (FindingUpdate, ImpactRequest, ProjectCreate,
                         ProjectFilesUpload, ProjectNoteCreate,
                         ProjectNoteUpdate)
from api.tools import _root
from core.audit import record_audit
from core.engineering import digital_twin, impact_analysis, scan_project
from db.models import Project, ProjectNote, SentinelFinding

router = APIRouter(tags=["engineering"])
MAX_UPLOAD_TOTAL = 4 * 1024 * 1024


def _project_dir(user, project_id) -> Path:
    d = (_root(user) / "projects" / str(project_id)).resolve()
    root = _root(user)
    if root not in d.parents:
        raise HTTPException(403, "Path outside authorized root")
    return d


def _get(session, user, project_id) -> Project:
    p = session.execute(select(Project).where(
        Project.id == project_id, Project.user_id == user.id)).scalar_one_or_none()
    if p is None:
        raise HTTPException(404, "Project not found")
    return p


def _pub(p: Project) -> dict:
    prof = p.profile or {}
    return {"id": str(p.id), "name": p.name, "description": p.description,
            "repo_url": p.repo_url, "created_at": p.created_at,
            "last_scanned_at": p.last_scanned_at,
            "scanned": p.profile is not None,
            "summary": ({"file_count": prof.get("file_count"),
                         "total_lines": prof.get("total_lines"),
                         "languages": prof.get("languages"),
                         "endpoint_count": prof.get("api_intelligence", {}).get("endpoint_count"),
                         "finding_count": prof.get("sentinel_summary", {}).get("finding_count")}
                        if p.profile else None)}


def _check_halted(user):
    if getattr(user, "execution_halted", False):
        raise HTTPException(423, "Emergency stop is active for this account")


@router.post("/projects", status_code=201)
def create_project(body: ProjectCreate, session: SessionDep,
                   current_user: CurrentUserDep):
    p = Project(user_id=current_user.id, name=body.name.strip(),
                description=body.description, repo_url=body.repo_url)
    session.add(p); session.commit(); session.refresh(p)
    _project_dir(current_user, p.id).mkdir(parents=True, exist_ok=True)
    record_audit(session, current_user.id, "engineering", "project_created",
                 "success", {"project_id": str(p.id)})
    return _pub(p)


@router.get("/projects")
def list_projects(session: SessionDep, current_user: CurrentUserDep):
    rows = session.execute(select(Project).where(
        Project.user_id == current_user.id)
        .order_by(Project.created_at.desc())).scalars().all()
    return [_pub(p) for p in rows]


@router.get("/projects/{project_id}")
def get_project(project_id: uuid.UUID, session: SessionDep,
                current_user: CurrentUserDep):
    return _pub(_get(session, current_user, project_id))


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: uuid.UUID, session: SessionDep,
                   current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    d = _project_dir(current_user, p.id)
    session.delete(p); session.commit()  # notes/findings cascade
    if d.exists():
        shutil.rmtree(d)
    record_audit(session, current_user.id, "engineering", "project_deleted",
                 "success", {"project_id": str(project_id)})


@router.post("/projects/{project_id}/files")
def upload_files(project_id: uuid.UUID, body: ProjectFilesUpload,
                 session: SessionDep, current_user: CurrentUserDep):
    """Upload a text snapshot into the confined project sandbox."""
    _check_halted(current_user)
    p = _get(session, current_user, project_id)
    base = _project_dir(current_user, p.id)
    total = sum(len(f.content.encode()) for f in body.files)
    if total > MAX_UPLOAD_TOTAL:
        raise HTTPException(422, "Upload too large (4 MiB per request)")
    # Validate every path before writing any file: a rejected upload must
    # leave the sandbox untouched, not partially written (Phase 5 audit).
    planned = []
    for f in body.files:
        rel = PurePosixPath(f.path.replace("\\", "/"))
        if rel.is_absolute() or ".." in rel.parts or not rel.parts \
                or "." in rel.parts:
            raise HTTPException(422, f"Invalid file path: {f.path}")
        dest = (base / Path(*rel.parts)).resolve()
        if base == dest or base not in dest.parents:
            raise HTTPException(403, "Path outside project sandbox")
        planned.append((rel, dest, f.content))
    written = []
    for rel, dest, content in planned:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        written.append(rel.as_posix())
    record_audit(session, current_user.id, "engineering", "project_files_uploaded",
                 "success", {"project_id": str(p.id), "file_count": len(written)})
    return {"written": written, "file_count": len(written)}


@router.post("/projects/{project_id}/scan")
def scan(project_id: uuid.UUID, session: SessionDep,
         current_user: CurrentUserDep):
    _check_halted(current_user)
    p = _get(session, current_user, project_id)
    base = _project_dir(current_user, p.id)
    base.mkdir(parents=True, exist_ok=True)
    prev_hashes = (p.profile or {}).get("file_hashes")
    result = scan_project(base, prev_hashes)
    p.profile = result["profile"]
    p.last_scanned_at = datetime.now(timezone.utc)
    session.add(p)
    # Replace findings, preserving triage status by fingerprint.
    old = session.execute(select(SentinelFinding).where(
        SentinelFinding.project_id == p.id)).scalars().all()
    old_status = {f.fingerprint: f.status for f in old}
    for f in old:
        session.delete(f)
    session.flush()
    for f in result["findings"]:
        session.add(SentinelFinding(
            project_id=p.id, user_id=current_user.id, rule=f["rule"],
            kind=f["kind"], severity=f["severity"], file=f["file"],
            line=f["line"], message=f["message"],
            confidence=f["confidence"],
            status=old_status.get(f["fingerprint"], "open"),
            fingerprint=f["fingerprint"]))
    session.commit()
    record_audit(session, current_user.id, "engineering", "project_scanned",
                 "success", {"project_id": str(p.id),
                             "file_count": result["profile"]["file_count"],
                             "finding_count": len(result["findings"])})
    return {"project": _pub(p), "profile": result["profile"],
            "finding_count": len(result["findings"])}


@router.get("/projects/{project_id}/profile")
def profile(project_id: uuid.UUID, session: SessionDep,
            current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    return {"scanned": p.profile is not None, "profile": p.profile,
            "last_scanned_at": p.last_scanned_at}


@router.get("/projects/{project_id}/twin")
def twin(project_id: uuid.UUID, session: SessionDep,
         current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    if not p.profile:
        raise HTTPException(409, "Project has not been scanned yet")
    return digital_twin(p.profile)


@router.post("/projects/{project_id}/impact")
def impact(project_id: uuid.UUID, body: ImpactRequest, session: SessionDep,
           current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    if not p.profile:
        raise HTTPException(409, "Project has not been scanned yet")
    return impact_analysis(p.profile, body.changed_files)


# --- Project DNA notes ---
def _note_pub(n: ProjectNote) -> dict:
    return {"id": str(n.id), "project_id": str(n.project_id), "kind": n.kind,
            "title": n.title, "body": n.body, "created_at": n.created_at,
            "updated_at": n.updated_at}


@router.post("/projects/{project_id}/notes", status_code=201)
def create_note(project_id: uuid.UUID, body: ProjectNoteCreate,
                session: SessionDep, current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    n = ProjectNote(project_id=p.id, user_id=current_user.id, kind=body.kind,
                    title=body.title, body=body.body)
    session.add(n); session.commit(); session.refresh(n)
    return _note_pub(n)


@router.get("/projects/{project_id}/notes")
def list_notes(project_id: uuid.UUID, session: SessionDep,
               current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    rows = session.execute(select(ProjectNote).where(
        ProjectNote.project_id == p.id)
        .order_by(ProjectNote.created_at.desc())).scalars().all()
    return [_note_pub(n) for n in rows]


def _get_note(session, user, project, note_id) -> ProjectNote:
    n = session.execute(select(ProjectNote).where(
        ProjectNote.id == note_id, ProjectNote.project_id == project.id,
        ProjectNote.user_id == user.id)).scalar_one_or_none()
    if n is None:
        raise HTTPException(404, "Note not found")
    return n


@router.patch("/projects/{project_id}/notes/{note_id}")
def update_note(project_id: uuid.UUID, note_id: uuid.UUID,
                body: ProjectNoteUpdate, session: SessionDep,
                current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    n = _get_note(session, current_user, p, note_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(n, field, value)
    session.add(n); session.commit(); session.refresh(n)
    return _note_pub(n)


@router.delete("/projects/{project_id}/notes/{note_id}", status_code=204)
def delete_note(project_id: uuid.UUID, note_id: uuid.UUID,
                session: SessionDep, current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    session.delete(_get_note(session, current_user, p, note_id))
    session.commit()


# --- Sentinel findings ---
def _finding_pub(f: SentinelFinding) -> dict:
    return {"id": str(f.id), "rule": f.rule, "kind": f.kind,
            "severity": f.severity, "file": f.file, "line": f.line,
            "message": f.message, "confidence": f.confidence,
            "status": f.status, "created_at": f.created_at}


@router.get("/projects/{project_id}/findings")
def list_findings(project_id: uuid.UUID, session: SessionDep,
                  current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    rows = session.execute(select(SentinelFinding).where(
        SentinelFinding.project_id == p.id)).scalars().all()
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    rows.sort(key=lambda f: (order.get(f.severity, 4), f.file, f.line))
    return [_finding_pub(f) for f in rows]


@router.patch("/projects/{project_id}/findings/{finding_id}")
def update_finding(project_id: uuid.UUID, finding_id: uuid.UUID,
                   body: FindingUpdate, session: SessionDep,
                   current_user: CurrentUserDep):
    p = _get(session, current_user, project_id)
    f = session.execute(select(SentinelFinding).where(
        SentinelFinding.id == finding_id,
        SentinelFinding.project_id == p.id,
        SentinelFinding.user_id == current_user.id)).scalar_one_or_none()
    if f is None:
        raise HTTPException(404, "Finding not found")
    f.status = body.status
    session.add(f); session.commit(); session.refresh(f)
    return _finding_pub(f)
