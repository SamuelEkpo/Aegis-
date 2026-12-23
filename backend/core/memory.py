"""Phase 5 memory core: honest lexical retrieval + graph traversal.

Retrieval is BM25 over the owner's own memories, implemented locally.
There is no embedding model and no external service in Phase 5, so this
module never claims semantic/vector search: the ``embedding`` column
stays NULL and pgvector remains Planned for PostgreSQL. Ranking is
explained per result (score components), and secret-looking content is
rejected on write (reuse of the Phase 2 redactor + Sentinel patterns).
"""
from __future__ import annotations

import math
import re
from collections import Counter, deque
from datetime import datetime, timezone

from core.redact import redact_text

MEMORY_KINDS = ("conversation", "project", "procedural", "preference",
                "decision", "outcome")

_STOP = frozenset(
    "a an the and or of to in on for with is are was were be been it its "
    "this that as at by from".split())
_TOKEN = re.compile(r"[a-z0-9][a-z0-9_\-]*")

# Secret shapes the redactor does not cover (AWS) plus Sentinel's rules.
_EXTRA_SECRET = [
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)\b(?:api[_-]?key|access[_-]?token|password|passwd|"
               r"secret|client[_-]?secret)\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']"),
]


def contains_secret(text: str) -> bool:
    """True if text looks like it carries a credential. The value itself
    is never returned, logged, or stored by callers of this check."""
    if not text:
        return False
    if redact_text(text) != text:
        return True
    return any(p.search(text) for p in _EXTRA_SECRET)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall((text or "").lower())
            if t not in _STOP and len(t) > 1]


def normalize_tags(tags) -> list[str]:
    out = []
    for t in tags or []:
        t = str(t).strip().lower()[:32]
        if t and t not in out:
            out.append(t)
    return out[:20]


def _aware(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def is_expired(memory, now=None) -> bool:
    exp = _aware(getattr(memory, "expires_at", None))
    return bool(exp and exp <= (now or datetime.now(timezone.utc)))


def bm25_rank(memories, query: str, *, limit: int = 20):
    """Rank memories for query. Returns [(memory, score, components)].

    Components make the ranking inspectable: bm25 (lexical), tag_boost,
    title_boost, confidence and importance multipliers, recency factor.
    An empty query returns most-recent-first with score 0 (labelled).
    """
    docs = list(memories)
    q_terms = tokenize(query)
    if not q_terms:
        docs.sort(key=lambda m: (_aware(m.updated_at) or _aware(m.created_at)
                                 or datetime.min.replace(tzinfo=timezone.utc)),
                  reverse=True)
        return [(m, 0.0, {"bm25": 0.0, "note": "no query terms; "
                           "most recent first"}) for m in docs[:limit]]

    doc_tokens = []
    df: Counter = Counter()
    for m in docs:
        toks = tokenize(" ".join([m.title or "", m.content or "",
                                  " ".join(m.tags or [])]))
        doc_tokens.append(toks)
        df.update(set(toks))
    n = len(docs) or 1
    avgdl = (sum(len(t) for t in doc_tokens) / n) or 1.0
    k1, b = 1.5, 0.75
    now = datetime.now(timezone.utc)
    scored = []
    for m, toks in zip(docs, doc_tokens):
        tf = Counter(toks)
        dl = len(toks) or 1
        bm25 = 0.0
        matched = []
        for term in set(q_terms):
            if term not in tf:
                continue
            matched.append(term)
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            bm25 += idf * (tf[term] * (k1 + 1)) / (
                tf[term] + k1 * (1 - b + b * dl / avgdl))
        if bm25 <= 0:
            continue
        tags = set(m.tags or [])
        tag_boost = 0.5 * len(tags & set(q_terms))
        title_terms = set(tokenize(m.title or ""))
        title_boost = 0.25 * len(title_terms & set(q_terms))
        created = _aware(m.created_at) or now
        age_days = max(0.0, (now - created).total_seconds() / 86400.0)
        recency = 1.0 / (1.0 + age_days / 180.0)  # gentle, never dominant
        confidence = float(m.confidence if m.confidence is not None else 1.0)
        importance_factor = 1.0 + 0.05 * (int(m.importance or 1) - 1)
        score = (bm25 + tag_boost + title_boost) * confidence \
            * importance_factor * (0.9 + 0.1 * recency)
        scored.append((m, round(score, 6), {
            "bm25": round(bm25, 6),
            "tag_boost": round(tag_boost, 6),
            "title_boost": round(title_boost, 6),
            "confidence": confidence,
            "importance_factor": round(importance_factor, 6),
            "recency_factor": round(0.9 + 0.1 * recency, 6),
            "matched_terms": sorted(matched),
            "method": "lexical BM25 + tag/title boost (no embeddings)",
        }))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:limit]


def bfs_neighbors(adjacency: dict, start, max_depth: int, max_nodes: int = 200):
    """Bounded BFS. adjacency: node -> iterable of (neighbor, relation).
    Returns {node: depth}. Undirected traversal is the caller's choice."""
    depth = {start: 0}
    queue = deque([start])
    while queue and len(depth) < max_nodes:
        cur = queue.popleft()
        if depth[cur] >= max_depth:
            continue
        for nxt, _rel in adjacency.get(cur, []):
            if nxt not in depth:
                depth[nxt] = depth[cur] + 1
                queue.append(nxt)
                if len(depth) >= max_nodes:
                    break
    return depth


def bfs_path(adjacency: dict, start, goal, max_depth: int):
    """Shortest path (list of nodes) within max_depth hops, or None."""
    if start == goal:
        return [start]
    prev = {start: None}
    queue = deque([(start, 0)])
    while queue:
        cur, d = queue.popleft()
        if d >= max_depth:
            continue
        for nxt, _rel in adjacency.get(cur, []):
            if nxt in prev:
                continue
            prev[nxt] = cur
            if nxt == goal:
                path = [goal]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                return list(reversed(path))
            queue.append((nxt, d + 1))
    return None
