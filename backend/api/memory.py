"""Phase 5 API: memory, knowledge graph, outcome ledger, context, sync.

Owner-scoped throughout (cross-user access is 404, never 403-with-detail).
Retrieval is lexical BM25 + graph (core/memory.py) — no embeddings are
claimed. Secret-looking content is rejected on write. Memories live
server-side, so per-device sessions (Phase 1) already sync across the
web PWA and phone; /sync adds a delta cursor with tombstones, and
writes use optimistic concurrency (stale version = 409).
"""
import base64
import hashlib
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from api.deps import CurrentUserDep, SessionDep
from api.schemas import (ContextRequest, GraphEntityCreate,
                         GraphRelationCreate, MemoryCorrect, MemoryCreate,
                         MemoryLinkCreate, MemoryUpdate, OutcomeCreate)
from core.audit import record_audit
from core.memory import (bfs_neighbors, bfs_path, bm25_rank, contains_secret,
                         is_expired, normalize_tags, tokenize)
from core.redact import redact_text
from db.models import (AgentTask, GraphEntity, GraphRelation, Memory,
                       MemoryTombstone, OutcomeRecord, Project)

router = APIRouter(tags=["memory"])
MAX_MEMORIES_SCAN = 5000


def _now():
    return datetime.now(timezone.utc)


def _aware(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _uuid(value, what="id"):
    try:
        return uuid.UUID(str(value))
    except Exception:
        raise HTTPException(422, f"Invalid {what}")


def _check_secret(*texts):
    for t in texts:
        if t and contains_secret(t):
            raise HTTPException(
                422, "Content looks like it contains a secret/credential; "
                     "memories never store secrets. Remove it and retry.")


def _project(session, user, project_id):
    if project_id is None:
        return None
    pid = _uuid(project_id, "project_id") if isinstance(project_id, str) \
        else project_id
    p = session.execute(select(Project).where(
        Project.id == pid, Project.user_id == user.id)).scalar_one_or_none()
    if p is None:
        raise HTTPException(404, "Project not found")
    return p


def _get_memory(session, user, memory_id) -> Memory:
    m = session.execute(select(Memory).where(
        Memory.id == memory_id, Memory.user_id == user.id)).scalar_one_or_none()
    if m is None:
        raise HTTPException(404, "Memory not found")
    return m


def _pub(m: Memory) -> dict:
    return {
        "id": str(m.id), "kind": m.kind, "title": m.title,
        "content": m.content, "tags": m.tags or [],
        "project_id": str(m.project_id) if m.project_id else None,
        "provenance": {"source": m.source, "created_by": m.created_by},
        "confidence": m.confidence, "importance": m.importance,
        "status": m.status, "version": m.version,
        "supersedes_id": str(m.supersedes_id) if m.supersedes_id else None,
        "superseded_by_id": (str(m.superseded_by_id)
                             if m.superseded_by_id else None),
        "invalidated_at": _aware(m.invalidated_at),
        "expires_at": _aware(m.expires_at),
        "expired": is_expired(m),
        "created_at": _aware(m.created_at), "updated_at": _aware(m.updated_at),
    }


def _owner_memories(session, user, *, include_superseded=False,
                    include_expired=False):
    q = select(Memory).where(Memory.user_id == user.id)
    if not include_superseded:
        q = q.where(Memory.status == "active")
    rows = session.execute(
        q.order_by(Memory.updated_at.desc()).limit(MAX_MEMORIES_SCAN)
    ).scalars().all()
    if not include_expired:
        rows = [m for m in rows if not is_expired(m)]
    return rows


# --- Memory CRUD -----------------------------------------------------------

@router.post("/memories", status_code=201)
def create_memory(body: MemoryCreate, session: SessionDep,
                  current_user: CurrentUserDep):
    # Phase 6 audit fix: tags/source are stored and exported too, so a
    # secret smuggled in a tag must be rejected like one in content.
    _check_secret(body.content, body.title, body.source,
                  " ".join(body.tags or []))
    project = _project(session, current_user, body.project_id)
    now = _now()
    m = Memory(user_id=current_user.id, kind=body.kind,
               memory_type=body.kind,
               project_id=project.id if project else None,
               title=body.title, content=body.content.strip(),
               tags=normalize_tags(body.tags), source=body.source,
               created_by=body.created_by, confidence=body.confidence,
               importance=body.importance, status="active", version=1,
               expires_at=body.expires_at, created_at=now, updated_at=now)
    session.add(m); session.commit(); session.refresh(m)
    record_audit(session, current_user.id, "memory", "memory_created",
                 "success", {"memory_id": str(m.id), "kind": m.kind,
                             "created_by": m.created_by})
    return _pub(m)


@router.get("/memories")
def list_memories(session: SessionDep, current_user: CurrentUserDep,
                  kind: str | None = None, tag: str | None = None,
                  project_id: str | None = None,
                  include_superseded: bool = False,
                  include_expired: bool = False,
                  limit: int = Query(100, ge=1, le=500)):
    rows = _owner_memories(session, current_user,
                           include_superseded=include_superseded,
                           include_expired=include_expired)
    if kind:
        rows = [m for m in rows if m.kind == kind]
    if tag:
        rows = [m for m in rows if tag.lower() in (m.tags or [])]
    if project_id:
        pid = str(_project(session, current_user, project_id).id)
        rows = [m for m in rows if str(m.project_id) == pid]
    return [_pub(m) for m in rows[:limit]]


@router.get("/memories/search")
def search_memories(session: SessionDep, current_user: CurrentUserDep,
                    q: str = "", kind: str | None = None,
                    tag: str | None = None, project_id: str | None = None,
                    limit: int = Query(20, ge=1, le=100)):
    rows = _owner_memories(session, current_user)
    if kind:
        rows = [m for m in rows if m.kind == kind]
    if tag:
        rows = [m for m in rows if tag.lower() in (m.tags or [])]
    if project_id:
        pid = str(_project(session, current_user, project_id).id)
        rows = [m for m in rows if str(m.project_id) == pid]
    ranked = bm25_rank(rows, q, limit=limit)
    return {"query": q,
            "method": "lexical BM25 + tag/title boost + graph links; "
                      "no embeddings (pgvector Planned)",
            "results": [{**_pub(m), "score": score,
                         "score_components": comp}
                        for m, score, comp in ranked]}


@router.get("/memories/export")
def export_memories(session: SessionDep, current_user: CurrentUserDep):
    rows = _owner_memories(session, current_user, include_superseded=True,
                           include_expired=True)
    record_audit(session, current_user.id, "memory", "memory_exported",
                 "success", {"count": len(rows)})
    return {"exported_at": _now(), "count": len(rows),
            "memories": [_pub(m) for m in rows]}


def _encode_cursor(ts, row_id):
    raw = json.dumps([_aware(ts).isoformat(), str(row_id)])
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor):
    try:
        ts_raw, row_id = json.loads(
            base64.urlsafe_b64decode(cursor.encode()).decode())
        return datetime.fromisoformat(ts_raw), str(row_id)
    except Exception:
        raise HTTPException(422, "Invalid sync cursor")


@router.get("/memories/sync")
def sync_memories(session: SessionDep, current_user: CurrentUserDep,
                  cursor: str | None = None,
                  updated_since: datetime | None = None,
                  limit: int = Query(200, ge=1, le=500)):
    """Delta sync for cross-device clients: changed memories (including
    superseded invalidations) + deletion tombstones after the cursor."""
    if cursor:
        since_ts, since_id = _decode_cursor(cursor)
    elif updated_since:
        since_ts, since_id = _aware(updated_since), ""
    else:
        since_ts, since_id = datetime.min.replace(tzinfo=timezone.utc), ""
    events = []
    for m in _owner_memories(session, current_user, include_superseded=True,
                             include_expired=True):
        ts = _aware(m.updated_at) or _aware(m.created_at)
        if (ts, str(m.id)) > (since_ts, since_id):
            events.append((ts, str(m.id), {"type": "memory",
                                           "memory": _pub(m)}))
    tombs = session.execute(select(MemoryTombstone).where(
        MemoryTombstone.user_id == current_user.id)).scalars().all()
    for t in tombs:
        ts = _aware(t.deleted_at)
        if (ts, str(t.id)) > (since_ts, since_id):
            events.append((ts, str(t.id), {
                "type": "tombstone", "memory_id": str(t.memory_id),
                "kind": t.kind, "deleted_at": ts}))
    events.sort(key=lambda e: (e[0], e[1]))
    page = events[:limit]
    next_cursor = (_encode_cursor(page[-1][0], page[-1][1])
                   if page else cursor)
    return {"events": [e[2] for e in page], "next_cursor": next_cursor,
            "has_more": len(events) > limit,
            "note": "Server-side memories are the sync source of truth; "
                    "conflicts resolve by version check (409), last "
                    "successful write wins."}


@router.delete("/memories")
def delete_all_memories(session: SessionDep, current_user: CurrentUserDep,
                        confirm: bool = False):
    if not confirm:
        raise HTTPException(422, "Pass ?confirm=true to delete all memories")
    rows = _owner_memories(session, current_user, include_superseded=True,
                           include_expired=True)
    now = _now()
    for m in rows:
        _delete_memory_row(session, current_user, m, now)
    session.commit()
    record_audit(session, current_user.id, "memory", "memory_delete_all",
                 "success", {"count": len(rows)})
    return {"deleted": len(rows)}


@router.get("/memories/{memory_id}")
def get_memory(memory_id: uuid.UUID, session: SessionDep,
               current_user: CurrentUserDep):
    return _pub(_get_memory(session, current_user, memory_id))


@router.patch("/memories/{memory_id}")
def update_memory(memory_id: uuid.UUID, body: MemoryUpdate,
                  session: SessionDep, current_user: CurrentUserDep):
    m = _get_memory(session, current_user, memory_id)
    if m.status != "active":
        raise HTTPException(409, "Memory is superseded; correct the "
                                 "current version instead")
    if body.expected_version != m.version:
        raise HTTPException(409, f"Version conflict: memory is at version "
                                 f"{m.version}, client expected "
                                 f"{body.expected_version}. Re-sync and retry.")
    _check_secret(body.content, body.title, " ".join(body.tags or []))
    data = body.model_dump(exclude_unset=True, exclude={"expected_version"})
    for field, value in data.items():
        if field == "tags" and value is not None:
            value = normalize_tags(value)
        setattr(m, field, value)
    if body.kind:
        m.memory_type = body.kind
    m.version += 1
    m.updated_at = _now()
    session.add(m); session.commit(); session.refresh(m)
    record_audit(session, current_user.id, "memory", "memory_updated",
                 "success", {"memory_id": str(m.id), "version": m.version})
    return _pub(m)


@router.post("/memories/{memory_id}/correct", status_code=201)
def correct_memory(memory_id: uuid.UUID, body: MemoryCorrect,
                   session: SessionDep, current_user: CurrentUserDep):
    """Correction = supersede: new row, old invalidated, history retained."""
    old = _get_memory(session, current_user, memory_id)
    if old.status != "active":
        raise HTTPException(409, "Memory already superseded; correct the "
                                 "current version")
    if body.expected_version is not None \
            and body.expected_version != old.version:
        raise HTTPException(409, f"Version conflict: memory is at version "
                                 f"{old.version}")
    _check_secret(body.content, body.title, body.source,
                  " ".join(body.tags or []))
    now = _now()
    new = Memory(user_id=current_user.id, kind=old.kind,
                 memory_type=old.kind, project_id=old.project_id,
                 title=body.title if body.title is not None else old.title,
                 content=body.content.strip(),
                 tags=(normalize_tags(body.tags) if body.tags is not None
                       else list(old.tags or [])),
                 source=body.source, created_by=old.created_by,
                 confidence=(body.confidence if body.confidence is not None
                             else old.confidence),
                 importance=old.importance, status="active",
                 version=old.version + 1, supersedes_id=old.id,
                 expires_at=old.expires_at, created_at=now, updated_at=now)
    session.add(new); session.flush()
    old.status = "superseded"
    old.superseded_by_id = new.id
    old.invalidated_at = now
    old.updated_at = now
    session.add(old); session.commit(); session.refresh(new)
    record_audit(session, current_user.id, "memory", "memory_corrected",
                 "success", {"memory_id": str(new.id),
                             "supersedes_id": str(old.id),
                             "version": new.version})
    return _pub(new)


@router.get("/memories/{memory_id}/history")
def memory_history(memory_id: uuid.UUID, session: SessionDep,
                   current_user: CurrentUserDep):
    m = _get_memory(session, current_user, memory_id)
    chain = [m]
    seen = {m.id}
    cur = m
    while cur.supersedes_id and cur.supersedes_id not in seen:
        cur = session.execute(select(Memory).where(
            Memory.id == cur.supersedes_id,
            Memory.user_id == current_user.id)).scalar_one_or_none()
        if cur is None:
            break
        chain.append(cur); seen.add(cur.id)
    cur = m
    while cur.superseded_by_id and cur.superseded_by_id not in seen:
        cur = session.execute(select(Memory).where(
            Memory.id == cur.superseded_by_id,
            Memory.user_id == current_user.id)).scalar_one_or_none()
        if cur is None:
            break
        chain.append(cur); seen.add(cur.id)
    chain.sort(key=lambda x: x.version)
    return {"memory_id": str(memory_id),
            "history": [_pub(x) for x in chain]}


def _delete_memory_row(session, user, m: Memory, now):
    # Remove its graph node (relations cascade), hard-delete the row, and
    # leave a content-free tombstone for delta sync + audit.
    ent = session.execute(select(GraphEntity).where(
        GraphEntity.user_id == user.id,
        GraphEntity.entity_type == "memory",
        GraphEntity.name == str(m.id))).scalar_one_or_none()
    if ent is not None:
        session.delete(ent)
    session.add(MemoryTombstone(user_id=user.id, memory_id=m.id,
                                kind=m.kind, deleted_at=now))
    session.delete(m)


@router.delete("/memories/{memory_id}", status_code=204)
def delete_memory(memory_id: uuid.UUID, session: SessionDep,
                  current_user: CurrentUserDep):
    m = _get_memory(session, current_user, memory_id)
    kind = m.kind
    _delete_memory_row(session, current_user, m, _now())
    session.commit()
    record_audit(session, current_user.id, "memory", "memory_deleted",
                 "success", {"memory_id": str(memory_id), "kind": kind})


# --- Knowledge graph --------------------------------------------------------

def _entity_pub(e: GraphEntity) -> dict:
    return {"id": str(e.id), "entity_type": e.entity_type, "name": e.name,
            "project_id": str(e.project_id) if e.project_id else None,
            "attributes": e.attributes or {},
            "provenance": {"source": e.source, "confidence": e.confidence},
            "created_at": _aware(e.created_at),
            "updated_at": _aware(e.updated_at)}


def _relation_pub(r: GraphRelation, entities=None) -> dict:
    out = {"id": str(r.id), "source_entity_id": str(r.source_entity_id),
           "target_entity_id": str(r.target_entity_id),
           "relation_type": r.relation_type,
           "project_id": str(r.project_id) if r.project_id else None,
           "provenance": {"source": r.source, "confidence": r.confidence}}
    if entities:
        s, t = entities.get(r.source_entity_id), entities.get(r.target_entity_id)
        if s:
            out["source_name"] = f"{s.entity_type}:{s.name}"
        if t:
            out["target_name"] = f"{t.entity_type}:{t.name}"
    return out


def _get_entity(session, user, entity_id) -> GraphEntity:
    e = session.execute(select(GraphEntity).where(
        GraphEntity.id == entity_id,
        GraphEntity.user_id == user.id)).scalar_one_or_none()
    if e is None:
        raise HTTPException(404, "Graph entity not found")
    return e


def _upsert_entity(session, user, entity_type, name, project_id=None,
                   attributes=None, source="user", confidence=1.0):
    e = session.execute(select(GraphEntity).where(
        GraphEntity.user_id == user.id,
        GraphEntity.project_id == project_id,
        GraphEntity.entity_type == entity_type,
        GraphEntity.name == name)).scalar_one_or_none()
    if e is None:
        e = GraphEntity(user_id=user.id, project_id=project_id,
                        entity_type=entity_type, name=name,
                        attributes=attributes or {}, source=source,
                        confidence=confidence)
        session.add(e); session.flush()
    else:
        if attributes:
            e.attributes = {**(e.attributes or {}), **attributes}
        e.updated_at = _now()
        session.add(e)
    return e


def _upsert_relation(session, user, src, tgt, relation_type, project_id=None,
                     source="user", confidence=1.0):
    r = session.execute(select(GraphRelation).where(
        GraphRelation.user_id == user.id,
        GraphRelation.source_entity_id == src.id,
        GraphRelation.target_entity_id == tgt.id,
        GraphRelation.relation_type == relation_type)).scalar_one_or_none()
    if r is None:
        r = GraphRelation(user_id=user.id, project_id=project_id,
                          source_entity_id=src.id, target_entity_id=tgt.id,
                          relation_type=relation_type, source=source,
                          confidence=confidence)
        session.add(r); session.flush()
    return r


@router.post("/graph/entities", status_code=201)
def create_entity(body: GraphEntityCreate, session: SessionDep,
                  current_user: CurrentUserDep):
    _check_secret(body.name, body.source,
                  json.dumps(body.attributes or {}, default=str))
    project = _project(session, current_user, body.project_id)
    e = _upsert_entity(session, current_user, body.entity_type,
                       body.name.strip(),
                       project.id if project else None, body.attributes,
                       body.source, body.confidence)
    session.commit(); session.refresh(e)
    return _entity_pub(e)


@router.get("/graph/entities")
def list_entities(session: SessionDep, current_user: CurrentUserDep,
                  project_id: str | None = None,
                  entity_type: str | None = None, q: str | None = None,
                  limit: int = Query(200, ge=1, le=1000)):
    query = select(GraphEntity).where(GraphEntity.user_id == current_user.id)
    if project_id:
        query = query.where(
            GraphEntity.project_id
            == _project(session, current_user, project_id).id)
    if entity_type:
        query = query.where(GraphEntity.entity_type == entity_type)
    rows = session.execute(query.order_by(
        GraphEntity.entity_type, GraphEntity.name).limit(limit)
    ).scalars().all()
    if q:
        terms = set(tokenize(q))
        rows = [e for e in rows
                if terms & set(tokenize(f"{e.entity_type} {e.name}"))]
    return [_entity_pub(e) for e in rows]


@router.delete("/graph/entities/{entity_id}", status_code=204)
def delete_entity(entity_id: uuid.UUID, session: SessionDep,
                  current_user: CurrentUserDep):
    session.delete(_get_entity(session, current_user, entity_id))
    session.commit()


@router.post("/graph/relations", status_code=201)
def create_relation(body: GraphRelationCreate, session: SessionDep,
                    current_user: CurrentUserDep):
    src = _get_entity(session, current_user,
                      _uuid(body.source_entity_id, "source_entity_id"))
    tgt = _get_entity(session, current_user,
                      _uuid(body.target_entity_id, "target_entity_id"))
    r = _upsert_relation(session, current_user, src, tgt, body.relation_type,
                         src.project_id or tgt.project_id, body.source,
                         body.confidence)
    session.commit(); session.refresh(r)
    return _relation_pub(r, {src.id: src, tgt.id: tgt})


@router.delete("/graph/relations/{relation_id}", status_code=204)
def delete_relation(relation_id: uuid.UUID, session: SessionDep,
                    current_user: CurrentUserDep):
    r = session.execute(select(GraphRelation).where(
        GraphRelation.id == relation_id,
        GraphRelation.user_id == current_user.id)).scalar_one_or_none()
    if r is None:
        raise HTTPException(404, "Graph relation not found")
    session.delete(r); session.commit()


def _adjacency(session, user):
    rels = session.execute(select(GraphRelation).where(
        GraphRelation.user_id == user.id)).scalars().all()
    adj: dict = {}
    for r in rels:  # undirected for neighbor/path queries; direction kept
        adj.setdefault(r.source_entity_id, []).append(
            (r.target_entity_id, r.relation_type))
        adj.setdefault(r.target_entity_id, []).append(
            (r.source_entity_id, r.relation_type))
    return adj, rels


@router.get("/graph/entities/{entity_id}/neighbors")
def neighbors(entity_id: uuid.UUID, session: SessionDep,
              current_user: CurrentUserDep,
              depth: int = Query(1, ge=1, le=3)):
    start = _get_entity(session, current_user, entity_id)
    adj, rels = _adjacency(session, current_user)
    found = bfs_neighbors(adj, start.id, depth)
    ids = list(found)
    entities = {e.id: e for e in session.execute(select(GraphEntity).where(
        GraphEntity.id.in_(ids),
        GraphEntity.user_id == current_user.id)).scalars().all()}
    edges = [r for r in rels if r.source_entity_id in found
             and r.target_entity_id in found]
    return {"entity": _entity_pub(start), "depth": depth,
            "nodes": [{**_entity_pub(entities[i]), "distance": found[i]}
                      for i in ids if i in entities],
            "edges": [_relation_pub(r, entities) for r in edges]}


@router.get("/graph/path")
def graph_path(session: SessionDep, current_user: CurrentUserDep,
               from_id: str, to_id: str,
               max_depth: int = Query(4, ge=1, le=6)):
    src = _get_entity(session, current_user, _uuid(from_id, "from_id"))
    tgt = _get_entity(session, current_user, _uuid(to_id, "to_id"))
    adj, _rels = _adjacency(session, current_user)
    path = bfs_path(adj, src.id, tgt.id, max_depth)
    if path is None:
        return {"found": False, "path": [], "max_depth": max_depth}
    entities = {e.id: e for e in session.execute(select(GraphEntity).where(
        GraphEntity.id.in_(path),
        GraphEntity.user_id == current_user.id)).scalars().all()}
    return {"found": True, "hops": len(path) - 1,
            "path": [_entity_pub(entities[i]) for i in path if i in entities]}


@router.post("/graph/projects/{project_id}/ingest")
def ingest_project_graph(project_id: uuid.UUID, session: SessionDep,
                         current_user: CurrentUserDep):
    """Extract graph entities/relations from the Phase 4 scan profile:
    project/components/files/dependencies/endpoints + contains/imports/
    depends_on/exposes edges. Idempotent; stale scan-derived rows pruned
    (memory links to pruned entities cascade away with them)."""
    project = _project(session, current_user, project_id)
    if not project.profile:
        raise HTTPException(409, "Project has not been scanned yet; "
                                 "run the Phase 4 scan first")
    prof = project.profile
    src_label = f"project_scan:{project.id}"
    desired_entities: dict[tuple, GraphEntity] = {}
    desired_edges = set()

    def ent(etype, name, attrs=None):
        key = (etype, name)
        if key not in desired_entities:
            desired_entities[key] = _upsert_entity(
                session, current_user, etype, name, project.id, attrs,
                src_label, 1.0)
        return desired_entities[key]

    def edge(a, b, rel):
        desired_edges.add((a.id, b.id, rel))
        _upsert_relation(session, current_user, a, b, rel, project.id,
                         src_label, 1.0)

    proj = ent("project", project.name)
    components = {}
    for c in prof.get("components", [])[:200]:
        components[c["name"]] = ent("component", c["name"],
                                    {"files": c.get("files"),
                                     "lines": c.get("lines")})
        edge(proj, components[c["name"]], "contains")
    files = {}
    for item in prof.get("inventory", [])[:500]:
        files[item["path"]] = ent("file", item["path"],
                                  {"language": item.get("language"),
                                   "lines": item.get("lines")})
        top = item["path"].split("/")[0] if "/" in item["path"] else "(root)"
        if top in components:
            edge(components[top], files[item["path"]], "contains")
    for src_file, targets in (prof.get("import_graph") or {}).items():
        for tgt in targets:
            if src_file in files and tgt in files:
                edge(files[src_file], files[tgt], "imports")
    for dep in prof.get("dependencies", [])[:500]:
        d = ent("dependency", f"{dep.get('ecosystem')}:{dep.get('name')}",
                {"spec": dep.get("spec"), "pinned": dep.get("pinned")})
        edge(proj, d, "depends_on")
        if dep.get("source") in files:
            edge(files[dep["source"]], d, "declares_dependency")
    endpoints = (prof.get("api_intelligence") or {}).get("endpoints", [])
    for ep in endpoints[:500]:
        e = ent("endpoint", f"{ep.get('method')} {ep.get('path')}",
                {"framework": ep.get("framework")})
        if ep.get("file") in files:
            edge(files[ep["file"]], e, "exposes")
        else:
            edge(proj, e, "exposes")

    # Prune stale scan-derived relations/entities for this project.
    keep_ids = {e.id for e in desired_entities.values()}
    stale_rels = session.execute(select(GraphRelation).where(
        GraphRelation.user_id == current_user.id,
        GraphRelation.project_id == project.id,
        GraphRelation.source == src_label)).scalars().all()
    for r in stale_rels:
        if (r.source_entity_id, r.target_entity_id,
                r.relation_type) not in desired_edges:
            session.delete(r)
    session.flush()
    stale_ents = session.execute(select(GraphEntity).where(
        GraphEntity.user_id == current_user.id,
        GraphEntity.project_id == project.id,
        GraphEntity.source == src_label)).scalars().all()
    pruned = 0
    for e in stale_ents:
        if e.id not in keep_ids:
            session.delete(e); pruned += 1
    session.commit()
    record_audit(session, current_user.id, "memory", "graph_ingested",
                 "success", {"project_id": str(project.id),
                             "entities": len(desired_entities),
                             "relations": len(desired_edges)})
    return {"project_id": str(project.id),
            "entities": len(desired_entities),
            "relations": len(desired_edges), "pruned_entities": pruned,
            "provenance": src_label,
            "note": "Derived from the stored Phase 4 scan profile; "
                    "re-scan then re-ingest to refresh."}


@router.post("/memories/{memory_id}/links", status_code=201)
def link_memory(memory_id: uuid.UUID, body: MemoryLinkCreate,
                session: SessionDep, current_user: CurrentUserDep):
    m = _get_memory(session, current_user, memory_id)
    if bool(body.target_entity_id) == bool(body.target_memory_id):
        raise HTTPException(422, "Provide exactly one of target_entity_id "
                                 "or target_memory_id")
    src = _upsert_entity(session, current_user, "memory", str(m.id),
                         m.project_id, {"kind": m.kind, "title": m.title},
                         "memory_link", m.confidence)
    if body.target_memory_id:
        target = _get_memory(session, current_user,
                             _uuid(body.target_memory_id, "target_memory_id"))
        tgt = _upsert_entity(session, current_user, "memory", str(target.id),
                             target.project_id,
                             {"kind": target.kind, "title": target.title},
                             "memory_link", target.confidence)
    else:
        tgt = _get_entity(session, current_user,
                          _uuid(body.target_entity_id, "target_entity_id"))
    r = _upsert_relation(session, current_user, src, tgt, body.relation_type,
                         m.project_id, "memory_link", m.confidence)
    session.commit(); session.refresh(r)
    return _relation_pub(r, {src.id: src, tgt.id: tgt})


# --- Outcome ledger ----------------------------------------------------------

def _outcome_pub(o: OutcomeRecord) -> dict:
    return {"id": str(o.id),
            "task_id": str(o.task_id) if o.task_id else None,
            "project_id": str(o.project_id) if o.project_id else None,
            "tool": o.tool, "approach": o.approach, "verdict": o.verdict,
            "evidence_hash": o.evidence_hash, "notes": o.notes,
            "created_at": _aware(o.created_at)}


@router.post("/outcomes", status_code=201)
def create_outcome(body: OutcomeCreate, session: SessionDep,
                   current_user: CurrentUserDep):
    if not body.evidence and not body.evidence_hash:
        raise HTTPException(422, "Verified outcomes require evidence or "
                                 "evidence_hash (sha256); unverified "
                                 "claims are not recorded")
    task = None
    if body.task_id:
        task = session.execute(select(AgentTask).where(
            AgentTask.id == _uuid(body.task_id, "task_id"),
            AgentTask.user_id == current_user.id)).scalar_one_or_none()
        if task is None:
            raise HTTPException(404, "Task not found")
        if task.status not in ("completed", "failed"):
            raise HTTPException(409, f"Task is {task.status}; only "
                                     "completed/failed tasks have a "
                                     "verified outcome")
        expected = "success" if task.status == "completed" else "failure"
        if body.verdict != expected and body.verdict != "partial":
            raise HTTPException(409, f"Verdict {body.verdict} contradicts "
                                     f"task status {task.status}")
    project = _project(session, current_user, body.project_id)
    evidence_hash = (body.evidence_hash.lower() if body.evidence_hash
                     else hashlib.sha256(body.evidence.encode()).hexdigest())
    o = OutcomeRecord(user_id=current_user.id,
                      task_id=task.id if task else None,
                      project_id=project.id if project else None,
                      tool=body.tool, approach=body.approach,
                      verdict=body.verdict, evidence_hash=evidence_hash,
                      notes=redact_text(body.notes) if body.notes else None)
    session.add(o); session.commit(); session.refresh(o)
    record_audit(session, current_user.id, "memory", "outcome_recorded",
                 "success", {"outcome_id": str(o.id), "verdict": o.verdict,
                             "tool": o.tool})
    return _outcome_pub(o)


@router.post("/outcomes/from-task/{task_id}", status_code=201)
def outcome_from_task(task_id: uuid.UUID, session: SessionDep,
                      current_user: CurrentUserDep,
                      tool: str | None = None, approach: str | None = None):
    """Record the verified outcome of a Phase 3 task from its own
    status/result evidence (hashed; result content is not copied)."""
    task = session.execute(select(AgentTask).where(
        AgentTask.id == task_id,
        AgentTask.user_id == current_user.id)).scalar_one_or_none()
    if task is None:
        raise HTTPException(404, "Task not found")
    if task.status not in ("completed", "failed"):
        raise HTTPException(409, f"Task is {task.status}; no verified "
                                 "outcome yet")
    # Phase 6 audit fix: replaying from-task must not inflate the
    # ledger/stats with duplicate records for the same task.
    existing = session.execute(select(OutcomeRecord).where(
        OutcomeRecord.user_id == current_user.id,
        OutcomeRecord.task_id == task.id)).scalars().first()
    if existing is not None:
        return _outcome_pub(existing)
    evidence = json.dumps({"task_id": str(task.id), "status": task.status,
                           "result": task.result, "error": task.error},
                          sort_keys=True, default=str)
    o = OutcomeRecord(
        user_id=current_user.id, task_id=task.id, tool=tool,
        approach=approach or (task.plan or {}).get("selected_approach"),
        verdict="success" if task.status == "completed" else "failure",
        evidence_hash=hashlib.sha256(evidence.encode()).hexdigest())
    session.add(o); session.commit(); session.refresh(o)
    return _outcome_pub(o)


@router.get("/outcomes")
def list_outcomes(session: SessionDep, current_user: CurrentUserDep,
                  limit: int = Query(100, ge=1, le=500)):
    rows = session.execute(select(OutcomeRecord).where(
        OutcomeRecord.user_id == current_user.id)
        .order_by(OutcomeRecord.created_at.desc()).limit(limit)
    ).scalars().all()
    return [_outcome_pub(o) for o in rows]


def _stats(rows, key):
    groups: dict = {}
    for o in rows:
        name = getattr(o, key) or "(unspecified)"
        g = groups.setdefault(name, {"total": 0, "success": 0,
                                     "failure": 0, "partial": 0})
        g["total"] += 1
        g[o.verdict] += 1
    for g in groups.values():
        g["success_rate"] = (round(g["success"] / g["total"], 4)
                             if g["total"] else None)
    return groups


@router.get("/outcomes/stats")
def outcome_stats(session: SessionDep, current_user: CurrentUserDep):
    rows = session.execute(select(OutcomeRecord).where(
        OutcomeRecord.user_id == current_user.id)).scalars().all()
    total = len(rows)
    successes = sum(1 for o in rows if o.verdict == "success")
    return {"total_records": total,
            "success_rate": round(successes / total, 4) if total else None,
            "by_tool": _stats(rows, "tool"),
            "by_approach": _stats(rows, "approach"),
            "note": "Computed from recorded verified outcomes only; "
                    "empty ledger reports null, never a fabricated rate. "
                    "No retraining or prompt/policy mutation is driven "
                    "from this ledger."}


# --- Context assembly --------------------------------------------------------

@router.post("/context")
def assemble_context(body: ContextRequest, session: SessionDep,
                     current_user: CurrentUserDep):
    """Bounded context bundle: ranked memories + graph facts, with
    provenance, inside a character budget, redaction applied."""
    project = _project(session, current_user, body.project_id)
    rows = _owner_memories(session, current_user)
    if body.kinds:
        rows = [m for m in rows if m.kind in body.kinds]
    if body.tags:
        wanted = set(normalize_tags(body.tags))
        rows = [m for m in rows if wanted & set(m.tags or [])]
    if project:
        rows = [m for m in rows if m.project_id in (None, project.id)]
    ranked = bm25_rank(rows, body.query, limit=body.limit)

    budget = body.char_budget
    used, memories_out, truncated = 0, [], False
    for m, score, comp in ranked:
        content = redact_text(m.content)
        remaining = budget - used
        if remaining < 80:
            truncated = True
            break
        if len(content) > remaining:
            content = content[:remaining]
            truncated = True
        used += len(content)
        memories_out.append({
            "id": str(m.id), "kind": m.kind, "title": m.title,
            "content": content, "tags": m.tags or [], "score": score,
            "score_components": comp,
            "provenance": {"source": m.source,
                           "created_by": m.created_by,
                           "confidence": m.confidence,
                           "created_at": _aware(m.created_at)}})

    # Graph facts: entities matching the query or belonging to the project,
    # plus their direct relations.
    q_terms = set(tokenize(body.query))
    entities = session.execute(select(GraphEntity).where(
        GraphEntity.user_id == current_user.id)).scalars().all()
    selected = {}
    for e in entities:
        if project and e.project_id == project.id:
            selected[e.id] = e
        elif q_terms and q_terms & set(tokenize(f"{e.entity_type} {e.name}")):
            selected[e.id] = e
    rels = session.execute(select(GraphRelation).where(
        GraphRelation.user_id == current_user.id)).scalars().all()
    by_id = {e.id: e for e in entities}
    facts = []
    for r in rels:
        if r.source_entity_id not in selected \
                and r.target_entity_id not in selected:
            continue
        s, t = by_id.get(r.source_entity_id), by_id.get(r.target_entity_id)
        if not s or not t:
            continue
        fact = redact_text(
            f"{s.entity_type}:{s.name} -{r.relation_type}-> "
            f"{t.entity_type}:{t.name}")
        if used + len(fact) > budget:
            truncated = True
            continue
        used += len(fact)
        facts.append({"fact": fact,
                      "provenance": {"source": r.source,
                                     "confidence": r.confidence}})
        if len(facts) >= 50:
            break
    return {"query": body.query,
            "project_id": str(project.id) if project else None,
            "char_budget": budget, "chars_used": used,
            "approx_tokens": used // 4, "truncated": truncated,
            "memories": memories_out, "graph_facts": facts,
            "method": "lexical BM25 memories + knowledge-graph facts; "
                      "redaction applied; provenance on every item"}
