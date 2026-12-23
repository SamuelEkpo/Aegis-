"""Phase 7 core: specialist registry/orchestration rules, MCP manifest,
SSRF guards, Sentinel-full helpers, threat model, voice parser, proactive
registry. Deterministic and rule-based throughout: no model output is
generated here, and nothing in this module claims AI reasoning. Model
content, when configured, still enters only via the Phase 2 gateway as
structured proposals that policy authorises.
"""
from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlparse

READ_TOOLS = ["get_system_status", "get_device_information",
              "list_authorized_files", "search_authorized_files",
              "read_project_metadata"]

# Permission scope is a subset of the Phase 1 allowlist (api/tools.TOOLS).
# No specialist holds open_application (risk 4): least privilege. Scope is
# code-defined; owner config can disable an agent or shrink its budget,
# never widen scope.
SPECIALISTS = {
    "architecture": {
        "title": "Architecture", "capabilities": ["system_design", "component_boundaries", "tradeoff_analysis"],
        "tools": READ_TOOLS + ["create_reminder", "create_text_document"],
        "keywords": ["architecture", "design", "component", "boundary", "structure", "diagram", "tradeoff"],
        "budget": {"max_steps": 8, "max_seconds": 300}},
    "backend": {
        "title": "Backend", "capabilities": ["api_design", "service_logic", "integration"],
        "tools": READ_TOOLS + ["create_text_document"],
        "keywords": ["backend", "api", "endpoint", "server", "service", "route", "fastapi"],
        "budget": {"max_steps": 12, "max_seconds": 600}},
    "frontend": {
        "title": "Frontend", "capabilities": ["ui_implementation", "pwa", "accessibility"],
        "tools": READ_TOOLS + ["create_text_document"],
        "keywords": ["frontend", "ui", "pwa", "react", "screen", "css", "component ui"],
        "budget": {"max_steps": 12, "max_seconds": 600}},
    "database": {
        "title": "Database", "capabilities": ["schema_design", "migration_review", "query_review"],
        "tools": READ_TOOLS,
        "keywords": ["database", "schema", "migration", "sql", "query", "table", "postgres"],
        "budget": {"max_steps": 8, "max_seconds": 300}},
    "security": {
        "title": "Security", "capabilities": ["threat_modelling", "sentinel_triage", "auth_review"],
        "tools": READ_TOOLS,
        "keywords": ["security", "sentinel", "vulnerability", "auth", "threat", "secret", "audit"],
        "budget": {"max_steps": 8, "max_seconds": 300}},
    "qa": {
        "title": "QA", "capabilities": ["test_planning", "regression_analysis", "verification"],
        "tools": READ_TOOLS + ["create_reminder"],
        "keywords": ["test", "qa", "verify", "regression", "acceptance", "quality"],
        "budget": {"max_steps": 10, "max_seconds": 300}},
    "devops": {
        "title": "DevOps", "capabilities": ["deployment_review", "ci_review", "container_review"],
        "tools": READ_TOOLS + ["create_reminder"],
        "keywords": ["deploy", "devops", "docker", "ci", "pipeline", "render", "railway", "container"],
        "budget": {"max_steps": 8, "max_seconds": 300}},
    "docs": {
        "title": "Documentation", "capabilities": ["documentation", "release_notes", "runbooks"],
        "tools": READ_TOOLS + ["create_reminder", "create_text_document"],
        "keywords": ["docs", "documentation", "readme", "write", "document", "runbook", "notes"],
        "budget": {"max_steps": 10, "max_seconds": 300}},
    "performance": {
        "title": "Performance", "capabilities": ["profiling_review", "bottleneck_analysis"],
        "tools": READ_TOOLS,
        "keywords": ["performance", "slow", "latency", "profile", "bottleneck", "optimise", "optimize"],
        "budget": {"max_steps": 8, "max_seconds": 300}},
    "research": {
        "title": "Research", "capabilities": ["option_research", "comparison", "evidence_gathering"],
        "tools": READ_TOOLS + ["create_reminder"],
        "keywords": ["research", "compare", "investigate", "options", "evaluate", "survey"],
        "budget": {"max_steps": 10, "max_seconds": 600}},
}
MODEL_POLICY = {"routing": "phase2_gateway", "preferred_capability": "reasoning",
                "fallback": "deterministic_rules_labelled",
                "note": "No provider configured => rule-based assignment only, "
                        "labelled as such; never fake AI output."}
MAX_DELEGATIONS = 20


def specialist_view(key, config=None):
    d = SPECIALISTS[key]
    enabled = True if config is None else bool(config.enabled)
    budget = dict(d["budget"])
    if config is not None and config.budget_steps:
        budget["max_steps"] = min(int(config.budget_steps), d["budget"]["max_steps"])
    return {"key": key, "title": d["title"], "capabilities": d["capabilities"],
            "permission_scope": list(d["tools"]), "enabled": enabled,
            "budget": budget,
            "model_policy": (config.model_policy if config is not None and config.model_policy
                             else MODEL_POLICY)}


def check_scope(key, tool):
    """(allowed, reason). Unknown agent/tool is never allowed."""
    if key not in SPECIALISTS:
        return False, f"unknown specialist: {key}"
    if tool not in SPECIALISTS[key]["tools"]:
        return False, (f"{key} specialist permission scope does not include "
                       f"{tool}; scope cannot be widened by owner config")
    return True, f"{tool} is within {key} permission scope"


def _step_text(step):
    parts = [str(step.get("title") or ""), str(step.get("description") or "")]
    args = step.get("input_data") or step.get("arguments") or {}
    if isinstance(args, dict):
        parts += [str(v) for v in args.values() if isinstance(v, (str, int))]
    return " ".join(parts).lower()


def step_target(step):
    args = step.get("input_data") or step.get("arguments") or {}
    if isinstance(args, dict):
        for k in ("path", "filename", "file", "target"):
            if args.get(k):
                return str(args[k])
    return None


def assign_steps(steps, enabled_keys):
    """Deterministic assignment: keyword score, tie-break registry order,
    only enabled specialists whose scope includes the step's tool.
    Returns (assignments, conflicts). Unassignable steps are reported,
    never silently given to an out-of-scope agent."""
    assignments = []
    for i, step in enumerate(steps, start=1):
        tool = step.get("tool_name") or step.get("tool")
        text = _step_text(step)
        scored = []
        for order, key in enumerate(SPECIALISTS):
            if key not in enabled_keys:
                continue
            ok, _ = check_scope(key, tool)
            if not ok:
                continue
            score = sum(1 for kw in SPECIALISTS[key]["keywords"] if kw in text)
            scored.append((-score, order, key))
        if not scored:
            assignments.append({"step_number": step.get("step_number", i),
                                "tool_name": tool, "agent": None,
                                "reason": "no enabled specialist has this tool "
                                          "in permission scope",
                                "target": step_target(step)})
            continue
        scored.sort()
        best = scored[0][2]
        assignments.append({"step_number": step.get("step_number", i),
                            "tool_name": tool, "agent": best,
                            "keyword_score": -scored[0][0],
                            "reason": ("keyword match" if scored[0][0] else
                                       "default eligible specialist (no keyword match)"),
                            "target": step_target(step)})
    return assignments, detect_conflicts(assignments)


def detect_conflicts(assignments):
    """Same target touched by steps assigned to different agents (or
    repeated writes) is a conflict needing sequencing/reconciliation."""
    by_target = {}
    for a in assignments:
        if a.get("target"):
            by_target.setdefault(a["target"], []).append(a)
    conflicts = []
    for target, rows in sorted(by_target.items()):
        agents = sorted({r["agent"] for r in rows if r["agent"]})
        if len(rows) > 1 and len(agents) > 1:
            conflicts.append({"target": target,
                              "steps": [r["step_number"] for r in rows],
                              "agents": agents,
                              "reason": "multiple specialists target the same "
                                        "file/target; sequence or merge manually"})
    return conflicts


def pick_verifier(executor_keys, enabled_keys):
    """Independent verifier: never one of the executors."""
    for cand in ("qa", "security", "architecture", "research"):
        if cand in enabled_keys and cand not in executor_keys:
            return cand
    for cand in SPECIALISTS:
        if cand in enabled_keys and cand not in executor_keys:
            return cand
    return None


# --- MCP manifest -------------------------------------------------------
TOOL_SCHEMAS = {
    "get_system_status": {"type": "object", "properties": {}, "additionalProperties": False},
    "get_device_information": {"type": "object", "properties": {}, "additionalProperties": False},
    "list_authorized_files": {"type": "object", "properties": {"path": {"type": "string"}}, "additionalProperties": False},
    "search_authorized_files": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"], "additionalProperties": False},
    "read_project_metadata": {"type": "object", "properties": {"path": {"type": "string"}}, "additionalProperties": False},
    "create_reminder": {"type": "object", "properties": {"title": {"type": "string"}, "when": {"type": "string"}}, "required": ["title"], "additionalProperties": False},
    "create_text_document": {"type": "object", "properties": {"filename": {"type": "string"}, "content": {"type": "string"}}, "required": ["filename", "content"], "additionalProperties": False},
    "open_application": {"type": "object", "properties": {"application": {"type": "string"}}, "required": ["application"], "additionalProperties": False},
}


def mcp_manifest(tools):
    return [{"name": name, "description": f"AEGIS allowlisted tool {name} "
             f"(risk {risk}; approval required: {risk >= 3})",
             "inputSchema": TOOL_SCHEMAS.get(name, {"type": "object"}),
             "annotations": {"risk_level": risk, "approval_required": risk >= 3,
                             "policy_routed": True}}
            for name, risk in tools.items()]


# --- SSRF guard for external MCP servers --------------------------------
_BLOCKED_SUFFIXES = (".local", ".internal", ".lan", ".home", ".corp",
                     ".intranet", ".localhost")


def validate_external_url(url):
    """Return (ok, reason). https only, no credentials, no IP literals,
    no localhost/private-style hostnames. DNS is checked separately at
    health-check time; registration never fetches."""
    try:
        u = urlparse(str(url or ""))
    except Exception:
        return False, "unparseable URL"
    if u.scheme != "https":
        return False, "external MCP server URL must be https"
    if u.username or u.password:
        return False, "URL must not embed credentials"
    host = (u.hostname or "").lower()
    if not host or "." not in host:
        return False, "URL host must be a public DNS name"
    if host in ("localhost",) or host.endswith(_BLOCKED_SUFFIXES):
        return False, "URL host is local/internal"
    try:
        ipaddress.ip_address(host)
        return False, "IP-literal hosts are not allowed; use a public DNS name"
    except ValueError:
        pass
    if u.port is not None and u.port not in (443, 8443):
        return False, "only ports 443/8443 are allowed"
    return True, "ok"


def resolved_ips_are_public(host):
    """Resolve and require every address to be globally routable.
    Residual risk (documented): the fetcher re-resolves, so a hostile
    DNS could rebind between check and fetch (TOCTOU)."""
    infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    ips = {info[4][0] for info in infos}
    if not ips:
        return False, "host did not resolve"
    for raw in ips:
        ip = ipaddress.ip_address(raw)
        if not ip.is_global:
            return False, f"host resolves to non-public address {raw}"
    return True, "ok"


# --- Sentinel full helpers ----------------------------------------------
SCAN_PROFILES = {
    "full": ["secret", "sast", "container", "iac", "sca"],
    "quick": ["secret", "sast"],
    "secrets": ["secret"],
    "code": ["sast"],
    "infra": ["container", "iac"],
    "dependencies": ["sca"],
}
LIFECYCLE = ("open", "triaged", "fixed", "verified", "wontfix")
LEGACY_ALIAS = {"acknowledged": "triaged", "resolved": "fixed",
                "false_positive": "wontfix"}
TRANSITIONS = {
    "open": {"triaged", "fixed", "wontfix", "acknowledged", "resolved", "false_positive"},
    "triaged": {"open", "fixed", "wontfix", "resolved", "false_positive"},
    "acknowledged": {"open", "fixed", "wontfix", "resolved", "false_positive", "triaged"},
    "fixed": {"verified", "open"},
    "resolved": {"verified", "open", "fixed"},
    "verified": {"open"},
    "wontfix": {"open", "triaged"},
    "false_positive": {"open", "wontfix"},
}


def threat_model(profile):
    """STRIDE checklist tied to scanned components/endpoints/deps.
    A checklist generator, not a proven threat analysis."""
    profile = profile or {}
    components = profile.get("components") or []
    endpoints = (profile.get("api_intelligence") or {}).get("endpoints") or []
    deps = profile.get("dependencies") or []
    stride = [
        ("Spoofing", "Authentication on every endpoint; session/token handling reviewed"),
        ("Tampering", "Input validation and integrity checks on writes"),
        ("Repudiation", "Audit logging for security-relevant actions"),
        ("Information disclosure", "No secrets in source/logs; error messages bounded"),
        ("Denial of service", "Rate limits and payload bounds on public endpoints"),
        ("Elevation of privilege", "Authorisation checked per owner/resource, not just login"),
    ]
    rows = []
    for c in components:
        name = c.get("name")
        comp_eps = [e for e in endpoints
                    if (e["file"].split("/")[0] if "/" in e["file"] else "(root)") == name]
        rows.append({"component": name, "files": c.get("files"),
                     "endpoints": [{"method": e["method"], "path": e["path"]}
                                   for e in comp_eps][:20],
                     "stride_checklist": [{"category": k, "check": v,
                                           "status": "to_review"}
                                          for k, v in stride]})
    return {"components": rows,
            "dependency_count": len(deps),
            "unpinned_dependencies": [d["name"] for d in deps if not d.get("pinned")],
            "vulnerability_status": "unknown",
            "note": "Generated STRIDE checklist from the static scan graph; "
                    "each item is to_review, not a confirmed threat or a "
                    "clean bill of health. No DAST/exploitation is performed."}


# --- Voice command parser ------------------------------------------------
def parse_voice_command(transcript):
    """Deterministic intents. Approval is never granted by voice."""
    text = re.sub(r"\s+", " ", str(transcript or "").strip())
    low = text.lower().rstrip(".!")
    if not low:
        return {"intent": "unknown", "executed": False,
                "reason": "empty transcript"}
    if re.match(r"^(approve|authorise|authorize|confirm|allow)\b", low):
        return {"intent": "approve", "executed": False,
                "requires_ui_confirmation": True,
                "reason": "Approvals are never granted by voice. Risk >= 3 "
                          "actions require explicit confirmation in the "
                          "AEGIS approvals UI."}
    if re.match(r"^(emergency stop|halt|stop everything)\b", low):
        return {"intent": "emergency_stop", "executed": False,
                "requires_ui_confirmation": True,
                "reason": "Use the emergency-stop control in the UI so the "
                          "action is deliberate and visible."}
    m = re.match(r"^(?:create|add|new)\s+(?:a\s+)?task[:\s]+(.+)$", low)
    if m:
        title = text[len(text) - len(m.group(1)):].strip()[:200]
        return {"intent": "create_task", "executed": False, "title": title}
    m = re.match(r"^remind me to\s+(.+)$", low)
    if m:
        return {"intent": "create_task", "executed": False,
                "title": ("Reminder: " + m.group(1))[:200]}
    if re.match(r"^(status|what(?:'s| is) (?:my |the )?status|how are things)\b", low):
        return {"intent": "status", "executed": False}
    return {"intent": "unknown", "executed": False,
            "reason": "No deterministic voice intent matched. Try "
                      "'create task …' or 'status'.",
            "supported_intents": ["create_task", "status",
                                  "approve (refused: UI confirmation required)"]}


# --- Proactive registry ---------------------------------------------------
PROACTIVE_CHECKS = {
    "project_rescan_due": {"title": "Project rescan due", "default_threshold_days": 7,
                           "description": "Project not scanned within the threshold"},
    "dependency_stale": {"title": "Dependency review due", "default_threshold_days": 7,
                         "description": "Unpinned dependencies present (vulnerability status unknown, no SCA feed)"},
    "task_stale": {"title": "Stale task", "default_threshold_days": 2,
                   "description": "Pending/awaiting-approval task older than the threshold"},
}
