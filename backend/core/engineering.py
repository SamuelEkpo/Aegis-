"""Phase 4 engineering workspace: Context Engine / Codebase X-Ray /
Digital Twin v1 / Sentinel basics.

Pure static analysis over files already inside a user's confined sandbox
project directory. No network, no code execution, no shell. Findings are
hypotheses with evidence locations, never proof of a defect or of
exploitability. Secret values are never returned or stored: secret
findings carry only rule, file and line.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import tomllib
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

MAX_FILES = 2000
MAX_FILE_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 16 * 1024 * 1024
SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".venv",
             "venv", ".next", "target", ".idea", ".vscode", "coverage"}
BINARY_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf",
               ".zip", ".gz", ".tar", ".woff", ".woff2", ".ttf", ".mp3",
               ".mp4", ".pyc", ".so", ".dll", ".exe", ".class", ".jar"}
LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".kt": "Kotlin",
    ".java": "Java", ".go": "Go", ".rs": "Rust", ".rb": "Ruby",
    ".php": "PHP", ".c": "C", ".h": "C", ".cpp": "C++", ".cs": "C#",
    ".html": "HTML", ".css": "CSS", ".sql": "SQL", ".sh": "Shell",
    ".md": "Markdown", ".json": "JSON", ".toml": "TOML",
    ".yaml": "YAML", ".yml": "YAML",
}
CODE_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".kt", ".java", ".go",
             ".rs", ".rb", ".php", ".c", ".cpp", ".cs", ".sh"}

# --- Sentinel: secret detection (values never captured into output) ---
_SECRET_RULES = [
    ("aws_access_key", "critical", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", "critical",
     re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("provider_api_key", "critical",
     re.compile(r"\b(?:nvapi-[A-Za-z0-9_\-]{8,}|sk-(?:ant-|proj-)?[A-Za-z0-9_\-]{16,}|AIza[A-Za-z0-9_\-]{20,}|xai-[A-Za-z0-9_\-]{16,})")),
    ("private_key_block", "critical",
     re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("jwt_literal", "high",
     re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    # key = "literal" assignments; placeholder-ish values excluded below
    ("hardcoded_credential", "high",
     re.compile(r"(?i)\b(?:api[_-]?key|access[_-]?token|password|passwd|secret|client[_-]?secret)\s*[:=]\s*[\"']([^\"'\s]{8,})[\"']")),
]
_PLACEHOLDER = re.compile(
    r"(?i)^(x+|\*+|changeme|example|placeholder|your[-_]|test|dummy|"
    r"redacted|\$\{|<|process\.env|os\.environ|settings\.|env\.)")

# --- Sentinel: SAST-lite risky patterns (risks, not confirmed vulns) ---
_SAST_RULES = [
    ("eval_call", "high", re.compile(r"\beval\s*\("),
     "eval() can execute arbitrary code if input is untrusted"),
    ("exec_call", "high", re.compile(r"\bexec\s*\("),
     "exec() can execute arbitrary code if input is untrusted"),
    ("shell_true", "high", re.compile(r"shell\s*=\s*True"),
     "subprocess shell=True risks command injection"),
    ("os_system", "high", re.compile(r"\bos\.system\s*\("),
     "os.system risks command injection"),
    ("pickle_loads", "high", re.compile(r"\bpickle\.loads?\s*\("),
     "unpickling untrusted data can execute code"),
    ("yaml_unsafe_load", "medium",
     re.compile(r"\byaml\.load\s*\((?![^)]*SafeLoader)"),
     "yaml.load without SafeLoader can construct arbitrary objects"),
    ("dangerous_html", "medium", re.compile(r"dangerouslySetInnerHTML"),
     "dangerouslySetInnerHTML risks XSS if content is untrusted"),
    ("inner_html_assign", "medium", re.compile(r"\.innerHTML\s*="),
     "innerHTML assignment risks XSS if content is untrusted"),
    ("sql_string_format", "medium",
     re.compile(r"(?i)\b(?:execute|executemany)\s*\(\s*(?:f[\"']|[\"'][^\"']*[\"']\s*%|[\"'][^\"']*[\"']\s*\+)"),
     "SQL built by string formatting risks injection; use parameters"),
    ("tls_verify_disabled", "medium", re.compile(r"verify\s*=\s*False"),
     "TLS certificate verification disabled"),
]

_ROUTE_PY = re.compile(
    r"@(?:\w+)\.(get|post|put|patch|delete|head|options)\s*\(\s*[\"']([^\"']*)[\"']")
_ROUTE_FLASK = re.compile(
    r"@(?:\w+)\.route\s*\(\s*[\"']([^\"']*)[\"'](?:[^)]*methods\s*=\s*\[([^\]]*)\])?")
_ROUTE_JS = re.compile(
    r"\b(?:app|router|server)\.(get|post|put|patch|delete|all)\s*\(\s*[\"'`]([^\"'`]*)[\"'`]")
_TODO = re.compile(r"\b(TODO|FIXME|HACK|XXX)\b[:\s]*(.*)")
_BRANCH = re.compile(r"\b(if|elif|for|while|case|catch|except|&&|\|\|)\b")


def _finding(rule, severity, kind, path, line, message, occurrence=0):
    # Phase 7 audit fix: the fingerprint no longer includes the line
    # number, so triage status survives code moving up/down a file.
    # ``occurrence`` distinguishes repeated same-rule hits in one file.
    fp = hashlib.sha256(
        f"{kind}|{rule}|{path}|{occurrence}".encode()).hexdigest()
    return {"rule": rule, "severity": severity, "kind": kind, "file": path,
            "line": line, "message": message, "confidence": "likely",
            "fingerprint": fp}


def _iter_files(root: Path):
    out, total, truncated = [], 0, False
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts[:-1]):
            continue
        if p.is_symlink() or not p.is_file():
            continue  # never follow symlinks out of the sandbox
        rel = p.relative_to(root).as_posix()
        if len(out) >= MAX_FILES or total >= MAX_TOTAL_BYTES:
            truncated = True
            break
        size = p.stat().st_size
        total += min(size, MAX_FILE_BYTES)
        out.append((rel, p, size))
    return out, truncated


def _read(p: Path, size: int):
    if p.suffix.lower() in BINARY_EXTS or size > MAX_FILE_BYTES:
        return None
    try:
        return p.read_bytes().decode("utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def _parse_deps(rel, text, deps):
    name = PurePosixPath(rel).name
    try:
        if name == "package.json":
            data = json.loads(text)
            for section in ("dependencies", "devDependencies"):
                for dep, spec in (data.get(section) or {}).items():
                    deps.append({"name": dep, "spec": str(spec), "source": rel,
                                 "ecosystem": "npm",
                                 "pinned": bool(re.fullmatch(r"\d+\.\d+\.\d+.*", str(spec)))})
        elif name.startswith("requirements") and name.endswith(".txt"):
            for line in text.splitlines():
                line = line.split("#")[0].strip()
                if not line or line.startswith("-"):
                    continue
                m = re.match(r"([A-Za-z0-9_.\-]+)(\[[^\]]*\])?\s*(.*)", line)
                if m:
                    spec = (m.group(3) or "").strip()
                    deps.append({"name": m.group(1), "spec": spec or "(unpinned)",
                                 "source": rel, "ecosystem": "pypi",
                                 "pinned": spec.startswith("==")})
        elif name == "pyproject.toml":
            data = tomllib.loads(text)
            specs = list((data.get("project") or {}).get("dependencies") or [])
            for extra in ((data.get("project") or {}).get("optional-dependencies") or {}).values():
                specs += list(extra or [])
            for spec in specs:
                m = re.match(r"([A-Za-z0-9_.\-]+)(\[[^\]]*\])?\s*(.*)", str(spec))
                if m:
                    rest = (m.group(3) or "").strip()
                    deps.append({"name": m.group(1), "spec": rest or "(unpinned)",
                                 "source": rel, "ecosystem": "pypi",
                                 "pinned": rest.startswith("==")})
    except Exception:
        pass  # malformed manifest: recorded as file, deps simply absent


def _py_imports(text):
    mods = []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return mods
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative: encode dots for resolver
                mods.append("." * node.level + (node.module or ""))
            elif node.module:
                mods.append(node.module)
    return mods


_JS_IMPORT = re.compile(
    r"""(?:from\s+|require\s*\(\s*|import\s*\(\s*)["']([^"']+)["']""")


def _resolve_import(src_rel, mod, file_set):
    """Resolve an import specifier to a project file, or None (external)."""
    if mod.startswith(".") and "/" not in mod and not mod.endswith((".js", ".ts")):
        # Python relative import: .sibling / ..pkg.mod
        level = len(mod) - len(mod.lstrip("."))
        rest = mod[level:]
        base = PurePosixPath(src_rel).parent
        for _ in range(level - 1):
            base = base.parent
        cand = (base / rest.replace(".", "/")).as_posix() if rest else base.as_posix()
        for c in (cand + ".py", cand + "/__init__.py"):
            if c in file_set:
                return c
        return None
    if mod.startswith("."):  # JS/TS relative path
        base = PurePosixPath(src_rel).parent
        cand = (base / mod).as_posix()
        # normalise ../ segments
        parts = []
        for seg in cand.split("/"):
            if seg == "..":
                if parts:
                    parts.pop()
            elif seg not in (".", ""):
                parts.append(seg)
        cand = "/".join(parts)
        for c in (cand, cand + ".ts", cand + ".tsx", cand + ".js",
                  cand + ".jsx", cand + "/index.ts", cand + "/index.js"):
            if c in file_set:
                return c
        return None
    # Python absolute module: a.b.c -> a/b/c.py or a/b/c/__init__.py,
    # also try suffix matches (src layout: backend/api/x imported as api.x)
    path = mod.replace(".", "/")
    for c in (path + ".py", path + "/__init__.py"):
        if c in file_set:
            return c
    suffix = "/" + path + ".py"
    hits = [f for f in file_set if f.endswith(suffix)]
    return hits[0] if len(hits) == 1 else None


def _cycles(graph):
    """Simple DFS cycle detection; returns up to 20 distinct cycles."""
    cycles, seen_keys = [], set()
    state, stack = {}, []

    def dfs(node):
        state[node] = 1
        stack.append(node)
        for nxt in graph.get(node, []):
            if state.get(nxt) == 1:
                cyc = stack[stack.index(nxt):] + [nxt]
                key = frozenset(cyc)
                if key not in seen_keys:
                    seen_keys.add(key)
                    cycles.append(cyc)
            elif state.get(nxt, 0) == 0 and len(cycles) < 20:
                dfs(nxt)
        stack.pop()
        state[node] = 2

    for n in sorted(graph):
        if state.get(n, 0) == 0:
            dfs(n)
    return cycles[:20]



def _infra_findings(rel, text):
    """Container/IaC config checks (Phase 7 Sentinel full). Static
    pattern checks only; a hit is a risk to review, not proof of
    exploitability."""
    name = PurePosixPath(rel).name
    out = []
    lines = text.splitlines()
    if name == "Dockerfile" or name.startswith("Dockerfile."):
        users = [(i, ln.strip()) for i, ln in enumerate(lines, 1)
                 if re.match(r"(?i)USER\s+", ln.strip())]
        for i, ln in enumerate(lines, 1):
            m = re.match(r"(?i)FROM\s+(\S+)", ln.strip())
            if m:
                image = m.group(1)
                if "@sha256:" not in image and (
                        ":" not in image.rsplit("/", 1)[-1]
                        or image.rsplit(":", 1)[-1] == "latest"):
                    out.append(_finding(
                        "unpinned_base_image", "medium", "container", rel, i,
                        "Base image is unpinned/latest; pin a version or digest"))
            if re.search(r"(?i)(curl|wget)[^|]*\|\s*(sh|bash)\b", ln):
                out.append(_finding(
                    "curl_pipe_shell", "high", "container", rel, i,
                    "Remote script piped to a shell at build time"))
        if not users:
            out.append(_finding(
                "container_root_user", "high", "container", rel, 1,
                "No USER instruction: container runs as root by default"))
        elif re.match(r"(?i)USER\s+(root|0)(\s|:|$)", users[-1][1]):
            out.append(_finding(
                "container_root_user", "high", "container", rel, users[-1][0],
                "Final USER is root; run as a non-root user"))
    if re.match(r"(?i)(docker-)?compose.*\.ya?ml$", name):
        for i, ln in enumerate(lines, 1):
            if re.search(r"(?i)privileged\s*:\s*true", ln):
                out.append(_finding(
                    "compose_privileged", "high", "container", rel, i,
                    "privileged: true grants broad host access"))
            if re.search(r"(?i)network_mode\s*:\s*[\"']?host", ln):
                out.append(_finding(
                    "compose_host_network", "medium", "container", rel, i,
                    "network_mode: host removes network isolation"))
            if "docker.sock" in ln:
                out.append(_finding(
                    "compose_docker_sock", "high", "container", rel, i,
                    "Docker socket mount is effectively host root access"))
    if name.endswith(".tf"):
        for i, ln in enumerate(lines, 1):
            if "0.0.0.0/0" in ln:
                out.append(_finding(
                    "iac_open_ingress", "medium", "iac", rel, i,
                    "0.0.0.0/0 in IaC: confirm this exposure is intended"))
            if re.search(r"(?i)acl\s*=\s*[\"']public-read", ln):
                out.append(_finding(
                    "iac_public_acl", "high", "iac", rel, i,
                    "Public-read ACL in IaC"))
    return out


def scan_project(root: Path, previous_hashes: dict | None = None,
                 profile: str = "full") -> dict:
    """Run the full X-Ray + Sentinel scan. Returns {profile, findings}."""
    root = Path(root)
    files, truncated = _iter_files(root)
    file_set = {rel for rel, _, _ in files}
    inventory, hashes, languages, deps, routes, findings = [], {}, {}, [], [], []
    graph: dict[str, list[str]] = {}
    external_imports: dict[str, list[str]] = {}
    debt_items, todo_count, large_files, complex_files = [], 0, [], []
    total_lines = 0

    for rel, path, size in files:
        ext = path.suffix.lower()
        lang = LANGUAGES.get(ext, "Other")
        text = _read(path, size)
        lines = text.count("\n") + 1 if text else 0
        total_lines += lines
        if text is not None:
            hashes[rel] = hashlib.sha256(text.encode()).hexdigest()
            languages[lang] = languages.get(lang, 0) + lines
        inventory.append({"path": rel, "language": lang, "bytes": size,
                          "lines": lines})
        if text is None:
            continue
        _parse_deps(rel, text, deps)
        # routes (API intelligence)
        if ext == ".py":
            for m in _ROUTE_PY.finditer(text):
                routes.append({"method": m.group(1).upper(), "path": m.group(2),
                               "file": rel, "framework": "fastapi-style"})
            for m in _ROUTE_FLASK.finditer(text):
                methods = re.findall(r"[\"'](\w+)[\"']", m.group(2) or "") or ["GET"]
                for meth in methods:
                    routes.append({"method": meth.upper(), "path": m.group(1),
                                   "file": rel, "framework": "flask-style"})
        if ext in (".js", ".jsx", ".ts", ".tsx"):
            for m in _ROUTE_JS.finditer(text):
                routes.append({"method": m.group(1).upper(), "path": m.group(2),
                               "file": rel, "framework": "express-style"})
        # imports -> graph
        if ext in CODE_EXTS:
            mods = _py_imports(text) if ext == ".py" else _JS_IMPORT.findall(text)
            edges, ext_mods = [], []
            for mod in mods:
                target = _resolve_import(rel, mod, file_set)
                if target and target != rel:
                    if target not in edges:
                        edges.append(target)
                elif not target:
                    ext_mods.append(mod)
            if edges:
                graph[rel] = sorted(edges)
            if ext_mods:
                external_imports[rel] = sorted(set(ext_mods))[:50]
        # tech debt
        for i, line in enumerate(text.splitlines(), 1):
            m = _TODO.search(line)
            if m and ext in CODE_EXTS:
                todo_count += 1
                if len(debt_items) < 100:
                    debt_items.append({"kind": m.group(1), "file": rel,
                                       "line": i, "text": m.group(2).strip()[:160]})
        if lines > 500:
            large_files.append({"file": rel, "lines": lines})
        if ext in CODE_EXTS:
            branches = len(_BRANCH.findall(text))
            if branches > 50:
                complex_files.append({"file": rel, "branch_estimate": branches,
                                      "lines": lines})
        # Sentinel (skip test fixtures naming? No: report, user can mark
        # false_positive; but never store the secret value itself.)
        for i, line in enumerate(text.splitlines(), 1):
            for rule, severity, pattern in _SECRET_RULES:
                m = pattern.search(line)
                if not m:
                    continue
                if rule == "hardcoded_credential" and _PLACEHOLDER.match(m.group(1)):
                    continue
                findings.append(_finding(
                    rule, severity, "secret", rel, i,
                    "Possible secret in source (value redacted, not stored); "
                    "rotate it if real and move it to environment/secret storage"))
                break  # one secret finding per line
            if ext in CODE_EXTS:
                for rule, severity, pattern, msg in _SAST_RULES:
                    if pattern.search(line):
                        findings.append(_finding(rule, severity, "sast", rel, i, msg))

    # Phase 7: container/IaC + SCA-lite findings, then profile filter.
    for rel, path, size in files:
        text = _read(path, size)
        if text is not None:
            findings.extend(_infra_findings(rel, text))
    for dep in deps:
        if not dep["pinned"]:
            findings.append(_finding(
                "unpinned_dependency", "low", "sca", dep["source"], 1,
                f"Dependency {dep['name']} ({dep['ecosystem']}) is unpinned "
                f"({dep['spec']}); vulnerability status is unknown (no SCA "
                "feed) - pin it and review, this is not a CVE finding"))
    from core.phase7 import SCAN_PROFILES
    kinds = SCAN_PROFILES.get(profile, SCAN_PROFILES["full"])
    findings = [f for f in findings if f["kind"] in kinds]
    # Stable occurrence index per (kind, rule, file) for fingerprints.
    seen = {}
    for f in findings:
        key = (f["kind"], f["rule"], f["file"])
        occ = seen.get(key, 0)
        seen[key] = occ + 1
        f["fingerprint"] = _finding(f["rule"], f["severity"], f["kind"],
                                    f["file"], f["line"], f["message"],
                                    occurrence=occ)["fingerprint"]

    # components: top-level directory (or "(root)") grouping
    components: dict[str, dict] = {}
    for item in inventory:
        top = item["path"].split("/")[0] if "/" in item["path"] else "(root)"
        c = components.setdefault(top, {"name": top, "files": 0, "lines": 0,
                                        "languages": {}})
        c["files"] += 1
        c["lines"] += item["lines"]
        c["languages"][item["language"]] = \
            c["languages"].get(item["language"], 0) + item["lines"]

    prev = previous_hashes or {}
    changed = sorted(r for r, h in hashes.items() if r in prev and prev[r] != h)
    added = sorted(r for r in hashes if r not in prev)
    removed = sorted(r for r in prev if r not in hashes)

    unpinned = [d for d in deps if not d["pinned"]]
    profile = {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "provenance": "static scan of sandbox snapshot; no code executed, "
                      "no network calls, no repo clone",
        "truncated": truncated,
        "file_count": len(inventory),
        "total_lines": total_lines,
        "languages": dict(sorted(languages.items(), key=lambda kv: -kv[1])),
        "inventory": inventory[:500],
        "components": sorted(components.values(), key=lambda c: -c["lines"]),
        "dependencies": deps,
        "dependency_intelligence": {
            "total": len(deps), "unpinned_count": len(unpinned),
            "unpinned": unpinned,
            "note": "Pin analysis only. Outdated/vulnerability status is "
                    "NOT checked (no network/SCA feed in Phase 4) and is "
                    "reported as unknown, never as safe.",
            "vulnerability_status": "unknown",
        },
        "api_intelligence": {"endpoint_count": len(routes), "endpoints": routes},
        "import_graph": graph,
        "external_imports": external_imports,
        "circular_dependencies": _cycles(graph),
        "tech_debt": {
            "todo_fixme_count": todo_count, "items": debt_items,
            "large_files": large_files, "complex_files": complex_files,
            "note": "Heuristics (markers, >500-line files, branch count); "
                    "indicators, not proven defects.",
        },
        "file_hashes": hashes,
        "incremental": {
            "has_previous": bool(prev), "changed": changed, "added": added,
            "removed": removed,
            "unchanged_count": len(hashes) - len(changed) - len(added),
        },
        "sentinel_summary": {
            "scan_profile": profile,
            "finding_count": len(findings),
            "by_kind": {k: sum(1 for f in findings if f["kind"] == k)
                        for k in ("secret", "sast", "container", "iac", "sca")},
            "by_severity": {s: sum(1 for f in findings if f["severity"] == s)
                            for s in ("critical", "high", "medium", "low")},
            "note": "Pattern matches labelled likely; a hit is not proof "
                    "of exploitability.",
        },
    }
    return {"profile": profile, "findings": findings}


def digital_twin(profile: dict) -> dict:
    """Component/dependency graph JSON from a stored profile."""
    nodes = [{"id": f"component:{c['name']}", "type": "component",
              "name": c["name"], "files": c["files"], "lines": c["lines"]}
             for c in profile.get("components", [])]
    files = [i["path"] for i in profile.get("inventory", [])]
    nodes += [{"id": f"file:{f}", "type": "file", "name": f} for f in files]
    edges = []
    for src, targets in (profile.get("import_graph") or {}).items():
        for tgt in targets:
            edges.append({"from": f"file:{src}", "to": f"file:{tgt}",
                          "type": "imports"})
    for f in files:
        top = f.split("/")[0] if "/" in f else "(root)"
        edges.append({"from": f"component:{top}", "to": f"file:{f}",
                      "type": "contains"})
    seen_deps = set()
    for dep in profile.get("dependencies", []):
        dep_id = f"dependency:{dep['ecosystem']}:{dep['name']}"
        if dep_id in seen_deps:
            continue
        seen_deps.add(dep_id)
        nodes.append({"id": dep_id,
                      "type": "dependency", "name": dep["name"],
                      "spec": dep["spec"], "pinned": dep["pinned"]})
    return {"nodes": nodes, "edges": edges,
            "circular_dependencies": profile.get("circular_dependencies", []),
            "generated_from_scan_at": profile.get("scanned_at"),
            "note": "Digital Twin v1: static structure only; no runtime/"
                    "data-flow simulation (Phase 7)."}


def _is_test(path: str) -> bool:
    name = PurePosixPath(path).name
    return (name.startswith("test_") or name.endswith("_test.py")
            or ".test." in name or ".spec." in name
            or "/tests/" in f"/{path}" or path.startswith("tests/"))


def impact_analysis(profile: dict, changed_files: list[str]) -> dict:
    """Change-impact + regression intelligence from the import graph."""
    graph = profile.get("import_graph") or {}
    known = {i["path"] for i in profile.get("inventory", [])}
    reverse: dict[str, list[str]] = {}
    for src, targets in graph.items():
        for tgt in targets:
            reverse.setdefault(tgt, []).append(src)
    changed = [c for c in changed_files]
    affected, queue, depth = {}, list(changed), {c: 0 for c in changed}
    while queue:
        cur = queue.pop(0)
        for importer in reverse.get(cur, []):
            if importer not in depth:
                depth[importer] = depth[cur] + 1
                affected[importer] = depth[importer]
                queue.append(importer)
    all_touched = set(changed) | set(affected)
    stems = {PurePosixPath(c).stem for c in all_touched}
    likely_tests = sorted(
        f for f in known if _is_test(f) and (
            f in all_touched
            or PurePosixPath(f).stem.replace("test_", "").replace("_test", "")
            .split(".")[0] in stems
            or any(t in all_touched for t in graph.get(f, []))))
    components = sorted({c.split("/")[0] if "/" in c else "(root)"
                         for c in all_touched})
    endpoints = [e for e in profile.get("api_intelligence", {})
                 .get("endpoints", []) if e["file"] in all_touched]
    return {
        "changed_files": changed,
        "unknown_files": [c for c in changed if c not in known],
        "directly_affected": sorted(f for f, d in affected.items() if d == 1),
        "transitively_affected": sorted(f for f, d in affected.items() if d > 1),
        "affected_components": components,
        "affected_endpoints": endpoints,
        "likely_tests": likely_tests,
        "note": "Static import-graph estimate; dynamic imports/reflection "
                "are not traced. Run likely_tests plus broader suites "
                "before merging.",
    }
