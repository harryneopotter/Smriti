import os
import argparse
import json
import hashlib
import time
from pathlib import Path
from datetime import datetime

def _default_root():
    p = Path("src")
    return p if p.exists() else Path(".")

def _parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=None)
    parser.add_argument("--include-ext", default=".ts,.tsx,.js,.jsx,.py")
    parser.add_argument("--exclude-dir", action="append", default=None)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--feedback", default=None)
    parser.add_argument("--auto-init", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--tools", default=None)
    parser.add_argument("--templates", default=None)
    parser.add_argument("--max-memory-updates", type=int, default=50)
    parser.add_argument("--config", default="smriti.config.json")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--diff", action="store_true")
    parser.add_argument("--metrics", action="store_true")
    parser.add_argument("--semantic", action="store_true")
    return parser.parse_args()

def _ext_set(s):
    items = []
    for x in s.split(","):
        t = x.strip()
        if not t:
            continue
        if not t.startswith("."):
            t = "." + t
        items.append(t)
    return set(items)

def _default_excludes():
    return {"node_modules", "dist", "build", ".git", ".hg", ".svn", ".venv", "venv", "__pycache__"}

def discover_files(root, include_ext, exclude_dirs):
    r = Path(root).resolve()
    files = []
    for dirpath, dirnames, filenames in os.walk(r):
        dirnames[:] = [d for d in dirnames if d not in exclude_dirs]
        base = Path(dirpath)
        for fn in filenames:
            p = base / fn
            if p.suffix in include_ext:
                files.append(p)
    return files

def file_stats(p):
    try:
        with open(p, "rb") as f:
            data = f.read()
        lines = data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
        size = len(data)
        return lines, size
    except Exception:
        return 0, 0

def collect_file_stats(files):
    items = []
    total_lines = 0
    total_bytes = 0
    for p in files:
        l, b = file_stats(p)
        items.append((p, l, b))
        total_lines += l
        total_bytes += b
    return items, total_lines, total_bytes

def build_summary(root, items, elapsed):
    rr = Path(root).resolve()
    out = []
    out.append("# Project Summary")
    out.append(f"Root: {rr}")
    out.append(f"Files: {len(items)}")
    out.append(f"ElapsedSeconds: {elapsed:.3f}")
    out.append("")
    for p, l, b in items:
        try:
            rel = str(p.relative_to(rr))
        except Exception:
            rel = os.path.relpath(str(p), str(rr))
        out.append(f"- {rel} (lines: {l}, bytes: {b})")
    out.append("")
    total_lines = sum(l for _, l, _ in items)
    total_bytes = sum(b for _, _, b in items)
    out.append(f"TotalLines: {total_lines}")
    out.append(f"TotalBytes: {total_bytes}")
    summary = "\n".join(out)
    payload_files = []
    for p, l, b in items:
        try:
            relp = str(p.relative_to(rr))
        except Exception:
            relp = os.path.relpath(str(p), str(rr))
        payload_files.append({"path": relp, "lines": l, "bytes": b})
    payload = {"root": str(rr), "files": payload_files, "elapsed_seconds": elapsed, "total_lines": total_lines, "total_bytes": total_bytes}
    return summary, payload

def _ensure_dir():
    Path(".smriti").mkdir(exist_ok=True)

def _prev_hash():
    p = Path(".smriti/context.hash")
    if p.exists():
        try:
            return p.read_text(encoding="utf-8").strip()
        except Exception:
            return None
    return None

def write_outputs(summary, payload, write_json, force, max_updates):
    _ensure_dir()
    h = hashlib.sha256(summary.encode("utf-8")).hexdigest()
    prev = _prev_hash()
    changed = force or (h != prev)
    if changed:
        Path(".smriti/context.md").write_text(summary, encoding="utf-8")
        Path(".smriti/context.hash").write_text(h, encoding="utf-8")
        with Path(".smriti/memory.log").open("a", encoding="utf-8") as f:
            f.write(f"\n\n[SMRITI_UPDATE - {datetime.now()}]\n")
            f.write(summary)
        if max_updates and max_updates > 0:
            rotate_memory_log(max_updates)
    if write_json:
        Path(".smriti/context.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return changed

def write_feedback(text):
    if not text:
        return
    _ensure_dir()
    with Path(".smriti/feedback.log").open("a", encoding="utf-8") as f:
        f.write(f"\n\n[FEEDBACK - {datetime.now()}]\n")
        f.write(text)

def detect_tools(root):
    rr = Path(root).resolve()
    found = {}
    found["cursor_rules_dir"] = (rr / ".cursor" / "rules").exists()
    found["cursorrules"] = (rr / ".cursorrules").exists()
    found["windsurf_rules_dir"] = (rr / ".windsurf" / "rules").exists()
    found["windsurfrules"] = (rr / ".windsurfrules").exists()
    found["claude_md"] = (rr / "claude.md").exists()
    found["agents_md"] = (rr / "AGENTS.md").exists()
    found["copilot_instructions"] = (rr / ".github" / "copilot-instructions.md").exists()
    found["cline_config"] = (rr / ".cline" / "config.json").exists()
    return found

def _write_if_changed(path, content):
    h_new = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if Path(path).exists():
        try:
            old = Path(path).read_text(encoding="utf-8")
            h_old = hashlib.sha256(old.encode("utf-8")).hexdigest()
            if h_new == h_old:
                return False
        except Exception:
            pass
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(content, encoding="utf-8")
    return True

def _cursor_context_content(payload):
    total_files = len(payload.get("files", []))
    total_lines = payload.get("total_lines", 0)
    ts = datetime.now().isoformat()
    lines = []
    lines.append("---")
    lines.append("description: Smriti project summary integration")
    lines.append("alwaysApply: true")
    lines.append("---")
    lines.append("")
    lines.append("# Smriti Context")
    lines.append(f"- Summary: .smriti/context.md")
    lines.append(f"- Files: {total_files}")
    lines.append(f"- TotalLines: {total_lines}")
    lines.append(f"- Generated: {ts}")
    return "\n".join(lines)

def _windsurf_context_content(payload):
    total_files = len(payload.get("files", []))
    total_lines = payload.get("total_lines", 0)
    ts = datetime.now().isoformat()
    lines = []
    lines.append("# Smriti Context")
    lines.append(f"- Summary: .smriti/context.md")
    lines.append(f"- Files: {total_files}")
    lines.append(f"- TotalLines: {total_lines}")
    lines.append(f"- Generated: {ts}")
    return "\n".join(lines)

def _claude_context_content(payload):
    total_files = len(payload.get("files", []))
    total_lines = payload.get("total_lines", 0)
    ts = datetime.now().isoformat()
    lines = []
    lines.append("## Smriti Context")
    lines.append(f"- Summary: .smriti/context.md")
    lines.append(f"- Files: {total_files}")
    lines.append(f"- TotalLines: {total_lines}")
    lines.append(f"- Generated: {ts}")
    lines.append("SMRITI_CONTEXT_MARKER")
    return "\n".join(lines)

def _agents_context_content(payload):
    total_files = len(payload.get("files", []))
    total_lines = payload.get("total_lines", 0)
    ts = datetime.now().isoformat()
    lines = []
    lines.append("## Smriti Context")
    lines.append(f"- Summary: .smriti/context.md")
    lines.append(f"- Files: {total_files}")
    lines.append(f"- TotalLines: {total_lines}")
    lines.append(f"- Generated: {ts}")
    lines.append("SMRITI_CONTEXT_MARKER")
    return "\n".join(lines)

def _cursorrules_context_content(payload):
    total_files = len(payload.get("files", []))
    total_lines = payload.get("total_lines", 0)
    ts = datetime.now().isoformat()
    lines = []
    lines.append("# Smriti Context")
    lines.append(f"- Summary: .smriti/context.md")
    lines.append(f"- Files: {total_files}")
    lines.append(f"- TotalLines: {total_lines}")
    lines.append(f"- Generated: {ts}")
    lines.append("SMRITI_CONTEXT_MARKER")
    return "\n".join(lines)

def _copilot_instructions_content(payload):
    total_files = len(payload.get("files", []))
    total_lines = payload.get("total_lines", 0)
    ts = datetime.now().isoformat()
    lines = []
    lines.append("# Copilot Instructions")
    lines.append("Use the Smriti summary for project context.")
    lines.append(f"- Summary: .smriti/context.md")
    lines.append(f"- Files: {total_files}")
    lines.append(f"- TotalLines: {total_lines}")
    lines.append(f"- Generated: {ts}")
    lines.append("SMRITI_CONTEXT_MARKER")
    return "\n".join(lines)

def _cline_instructions_content(payload):
    total_files = len(payload.get("files", []))
    total_lines = payload.get("total_lines", 0)
    ts = datetime.now().isoformat()
    lines = []
    lines.append("# Cline Instructions")
    lines.append("Use the Smriti summary to guide plan/act.")
    lines.append(f"- Summary: .smriti/context.md")
    lines.append(f"- Files: {total_files}")
    lines.append(f"- TotalLines: {total_lines}")
    lines.append(f"- Generated: {ts}")
    lines.append("SMRITI_CONTEXT_MARKER")
    return "\n".join(lines)

def _append_if_missing(path, content, marker):
    p = Path(path)
    if p.exists():
        try:
            t = p.read_text(encoding="utf-8")
            if marker in t:
                return False
            p.write_text(t + ("\n\n" + content), encoding="utf-8")
            return True
        except Exception:
            return False
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return True

def _timestamp():
    return datetime.now().isoformat()

def render_template(templates_dir, name, payload):
    if not templates_dir:
        return None
    p = Path(templates_dir) / name
    if not p.exists():
        return None
    try:
        t = p.read_text(encoding="utf-8")
    except Exception:
        return None
    t = t.replace("{{SMRITI_SUMMARY_PATH}}", ".smriti/context.md")
    t = t.replace("{{TOTAL_FILES}}", str(len(payload.get("files", []))))
    t = t.replace("{{TOTAL_LINES}}", str(payload.get("total_lines", 0)))
    t = t.replace("{{GENERATED_AT}}", _timestamp())
    t = t.replace("{{SMRITI_CONTEXT_MARKER}}", "SMRITI_CONTEXT_MARKER")
    return t

def auto_init_integrations(root, payload, dry_run=False, tools_override=None, templates_dir=None):
    rr = Path(root).resolve()
    found = detect_tools(rr)
    changed_paths = []
    tovs = set()
    if tools_override:
        for x in str(tools_override).split(","):
            x = x.strip()
            if x:
                tovs.add(x)
    if found.get("cursor_rules_dir") or ("cursor" in tovs):
        p = rr / ".cursor" / "rules" / "smriti-context.mdc"
        content = render_template(templates_dir, "cursor.mdc.tpl", payload) or _cursor_context_content(payload)
        if "cursor" in tovs:
            p.parent.mkdir(parents=True, exist_ok=True)
        if dry_run or _write_if_changed(p, content):
            changed_paths.append(str(p))
    if found.get("windsurf_rules_dir") or ("windsurf" in tovs):
        p = rr / ".windsurf" / "rules" / "smriti-context.md"
        content = render_template(templates_dir, "windsurf.md.tpl", payload) or _windsurf_context_content(payload)
        if "windsurf" in tovs:
            p.parent.mkdir(parents=True, exist_ok=True)
        if dry_run or _write_if_changed(p, content):
            changed_paths.append(str(p))
    if found.get("claude_md") or ("claude" in tovs):
        p = rr / "claude.md"
        content = render_template(templates_dir, "claude.md.tpl", payload) or _claude_context_content(payload)
        if dry_run:
            changed_paths.append(str(p))
        else:
            if _append_if_missing(p, content, "SMRITI_CONTEXT_MARKER"):
                changed_paths.append(str(p))
    if found.get("agents_md") or ("agents" in tovs):
        p = rr / "AGENTS.md"
        content = render_template(templates_dir, "agents.md.tpl", payload) or _agents_context_content(payload)
        if dry_run:
            changed_paths.append(str(p))
        else:
            if _append_if_missing(p, content, "SMRITI_CONTEXT_MARKER"):
                changed_paths.append(str(p))
    if (found.get("cursorrules") and not found.get("cursor_rules_dir")) or ("cursorrules" in tovs):
        p = rr / ".cursorrules"
        content = render_template(templates_dir, "cursorrules.md.tpl", payload) or _cursorrules_context_content(payload)
        if dry_run:
            changed_paths.append(str(p))
        else:
            if _append_if_missing(p, content, "SMRITI_CONTEXT_MARKER"):
                changed_paths.append(str(p))
    if found.get("cline_config") or ("cline" in tovs):
        p = rr / ".cline" / "instructions.md"
        content = render_template(templates_dir, "cline.md.tpl", payload) or _cline_instructions_content(payload)
        if "cline" in tovs:
            p.parent.mkdir(parents=True, exist_ok=True)
        if dry_run or _write_if_changed(p, content):
            changed_paths.append(str(p))
    if (not any(found.values())) or ("copilot" in tovs):
        p = rr / ".github" / "copilot-instructions.md"
        content = render_template(templates_dir, "copilot.md.tpl", payload) or _copilot_instructions_content(payload)
        p.parent.mkdir(parents=True, exist_ok=True)
        if dry_run or _write_if_changed(p, content):
            changed_paths.append(str(p))
    return changed_paths

def rotate_memory_log(max_updates):
    p = Path(".smriti/memory.log")
    if not p.exists():
        return
    try:
        t = p.read_text(encoding="utf-8")
    except Exception:
        return
    marker = "\n\n[SMRITI_UPDATE - "
    idxs = []
    start = 0
    while True:
        i = t.find(marker, start)
        if i == -1:
            break
        idxs.append(i)
        start = i + len(marker)
    if len(idxs) <= max_updates:
        return
    cut_index = idxs[-max_updates]
    new_content = t[cut_index:]
    try:
        p.write_text(new_content, encoding="utf-8")
    except Exception:
        return

def compute_diff(prev_payload, curr_payload):
    prev = {f["path"]: (f.get("lines", 0), f.get("bytes", 0)) for f in prev_payload.get("files", [])}
    curr = {f["path"]: (f.get("lines", 0), f.get("bytes", 0)) for f in curr_payload.get("files", [])}
    added = [p for p in curr.keys() if p not in prev]
    removed = [p for p in prev.keys() if p not in curr]
    modified = [p for p in curr.keys() if p in prev and curr[p] != prev[p]]
    return len(added), len(removed), len(modified)

def _relpath(rr, p):
    try:
        return str(Path(p).resolve().relative_to(Path(rr).resolve()))
    except Exception:
        return os.path.relpath(str(p), str(rr))

def _truncate(s, n=200):
    if s is None:
        return None
    if len(s) <= n:
        return s
    return s[:n]

def extract_python_semantics(root, path):
    try:
        import ast
        t = Path(path).read_text(encoding="utf-8")
        m = ast.parse(t)
    except Exception:
        return None
    mod_doc = ast.get_docstring(m)
    funcs = []
    classes = []
    for node in m.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs.append({"name": node.name, "doc": _truncate(ast.get_docstring(node))})
        elif isinstance(node, ast.ClassDef):
            methods = []
            for ch in node.body:
                if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.append({"name": ch.name, "doc": _truncate(ast.get_docstring(ch))})
            classes.append({"name": node.name, "doc": _truncate(ast.get_docstring(node)), "methods": methods})
    return {"path": _relpath(root, path), "module_doc": _truncate(mod_doc), "functions": funcs, "classes": classes}

def extract_typescript_semantics(root, path):
    try:
        t = Path(path).read_text(encoding="utf-8")
    except Exception:
        return None
    exports = []
    in_doc = False
    doc_lines = []
    pending_doc = None
    for line in t.splitlines():
        s = line.strip()
        if s.startswith("/**"):
            if "*/" in s:
                start = s.find("/**") + 3
                end = s.find("*/")
                pending_doc = _truncate(s[start:end].strip("* "))
                in_doc = False
                doc_lines = []
            else:
                in_doc = True
                doc_lines = []
            continue
        if in_doc:
            if "*/" in s:
                in_doc = False
                cleaned = []
                for dl in doc_lines:
                    cleaned.append(dl.lstrip("* "))
                pending_doc = _truncate("\n".join(cleaned))
                doc_lines = []
                continue
            doc_lines.append(s)
            continue
        import re
        m = re.match(r"export\s+default\s+class\s+(\w+)", s)
        if m:
            exports.append({"kind": "class", "name": m.group(1), "default": True, "doc": pending_doc})
            pending_doc = None
            continue
        m = re.match(r"export\s+class\s+(\w+)", s)
        if m:
            exports.append({"kind": "class", "name": m.group(1), "default": False, "doc": pending_doc})
            pending_doc = None
            continue
        m = re.match(r"export\s+default\s+function\s*(\w+)?", s)
        if m:
            nm = m.group(1) or "default"
            exports.append({"kind": "function", "name": nm, "default": True, "doc": pending_doc})
            pending_doc = None
            continue
        m = re.match(r"export\s+function\s+(\w+)", s)
        if m:
            exports.append({"kind": "function", "name": m.group(1), "default": False, "doc": pending_doc})
            pending_doc = None
            continue
        m = re.match(r"export\s+const\s+(\w+)", s)
        if m:
            exports.append({"kind": "const", "name": m.group(1), "doc": pending_doc})
            pending_doc = None
            continue
        m = re.match(r"export\s+(let|var)\s+(\w+)", s)
        if m:
            exports.append({"kind": m.group(1), "name": m.group(2), "doc": pending_doc})
            pending_doc = None
            continue
        m = re.match(r"export\s+type\s+(\w+)", s)
        if m:
            exports.append({"kind": "type", "name": m.group(1), "doc": pending_doc})
            pending_doc = None
            continue
        m = re.match(r"export\s+interface\s+(\w+)", s)
        if m:
            exports.append({"kind": "interface", "name": m.group(1), "doc": pending_doc})
            pending_doc = None
            continue
        m = re.match(r"export\s*\{([^}]+)\}", s)
        if m:
            names = [x.strip() for x in m.group(1).split(",") if x.strip()]
            for nm in names:
                exports.append({"kind": "named", "name": nm, "doc": pending_doc})
            pending_doc = None
            continue
    return {"path": _relpath(root, path), "exports": exports}

def compute_semantics(root, files):
    py = []
    ts = []
    for p in files:
        ext = Path(p).suffix.lower()
        if ext == ".py":
            r = extract_python_semantics(root, p)
            if r:
                py.append(r)
        elif ext in {".ts", ".tsx"}:
            r = extract_typescript_semantics(root, p)
            if r:
                ts.append(r)
    return {"python": py, "typescript": ts}

def summary_with_semantics(summary, semantics):
    py_mods = len(semantics.get("python", []))
    py_funcs = sum(len(m.get("functions", [])) for m in semantics.get("python", []))
    py_classes = sum(len(m.get("classes", [])) for m in semantics.get("python", []))
    ts_exports = sum(len(m.get("exports", [])) for m in semantics.get("typescript", []))
    lines = []
    lines.append("SemanticOverview:")
    lines.append(f"PythonModules: {py_mods}")
    lines.append(f"PythonFunctions: {py_funcs}")
    lines.append(f"PythonClasses: {py_classes}")
    lines.append(f"TypeScriptExports: {ts_exports}")
    return summary + "\n" + "\n".join(lines) + "\n"

def load_config(path):
    p = Path(path)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}

def merge_cfg_args(cfg, args):
    out = {}
    out["root"] = str(args.root) if args.root else cfg.get("root")
    out["include_ext"] = args.include_ext if args.include_ext else cfg.get("include_ext")
    out["exclude_dir"] = (args.exclude_dir if args.exclude_dir else cfg.get("exclude_dir")) or []
    out["json"] = bool(args.json) if args.json else bool(cfg.get("json", False))
    out["quiet"] = bool(args.quiet) if args.quiet else bool(cfg.get("quiet", False))
    out["force"] = bool(args.force) if args.force else bool(cfg.get("force", False))
    out["feedback"] = args.feedback if args.feedback else cfg.get("feedback")
    out["auto_init"] = bool(args.auto_init) if args.auto_init else bool(cfg.get("auto_init", False))
    out["dry_run"] = bool(args.dry_run) if args.dry_run else bool(cfg.get("dry_run", False))
    out["tools"] = args.tools if args.tools else cfg.get("tools")
    out["templates"] = args.templates if args.templates else cfg.get("templates")
    out["max_memory_updates"] = args.max_memory_updates if args.max_memory_updates else int(cfg.get("max_memory_updates", 50))
    out["verbose"] = bool(args.verbose) if args.verbose else bool(cfg.get("verbose", False))
    out["diff"] = bool(args.diff) if args.diff else bool(cfg.get("diff", False))
    out["metrics"] = bool(args.metrics) if args.metrics else bool(cfg.get("metrics", False))
    return out

def write_metrics_entry(root, payload, elapsed, changed, diff_counts, integrations_count, changed_paths):
    Path(".smriti").mkdir(exist_ok=True)
    entry = {
        "timestamp": datetime.now().isoformat(),
        "root": str(root),
        "files": len(payload.get("files", [])),
        "total_lines": payload.get("total_lines", 0),
        "total_bytes": payload.get("total_bytes", 0),
        "elapsed_seconds": elapsed,
        "changed": bool(changed),
        "diff": {"added": diff_counts[0], "removed": diff_counts[1], "modified": diff_counts[2]},
        "integrations_updated": integrations_count,
        "integration_paths": changed_paths,
    }
    with Path(".smriti/metrics.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

def write_diff_json(prev_payload, curr_payload):
    a, r, m = compute_diff(prev_payload or {"files": []}, curr_payload)
    prev = {f["path"]: (f.get("lines", 0), f.get("bytes", 0)) for f in (prev_payload or {"files": []}).get("files", [])}
    curr = {f["path"]: (f.get("lines", 0), f.get("bytes", 0)) for f in curr_payload.get("files", [])}
    added = [p for p in curr.keys() if p not in prev]
    removed = [p for p in prev.keys() if p not in curr]
    modified = [p for p in curr.keys() if p in prev and curr[p] != prev[p]]
    payload = {"added": added, "removed": removed, "modified": modified, "counts": {"added": a, "removed": r, "modified": m}}
    Path(".smriti").mkdir(exist_ok=True)
    Path(".smriti/diff.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

def main():
    args = _parse_args()
    cfg = load_config(args.config)
    merged = merge_cfg_args(cfg, args)
    candidate = merged.get("root") or _default_root()
    p = Path(candidate)
    if not p.exists():
        if not merged.get("quiet", False):
            print(f"Root '{candidate}' not found; falling back to current directory.")
        p = Path(".")
    root = p.resolve()
    include_ext = _ext_set(merged.get("include_ext") or ".ts,.tsx,.js,.jsx,.py")
    exclude_dirs = _default_excludes()
    if merged.get("exclude_dir"):
        for d in merged.get("exclude_dir"):
            exclude_dirs.add(d)
    t0 = time.perf_counter()
    files = discover_files(root, include_ext, exclude_dirs)
    items, _, _ = collect_file_stats(files)
    elapsed = time.perf_counter() - t0
    summary, payload = build_summary(root, items, elapsed)
    sem = None
    if merged.get("semantic"):
        sem = compute_semantics(root, files)
        payload["semantic"] = sem
        summary = summary_with_semantics(summary, sem)
    prev_payload = None
    cp = Path(".smriti/context.json")
    if cp.exists():
        try:
            prev_payload = json.loads(cp.read_text(encoding="utf-8"))
        except Exception:
            prev_payload = None
    changed = write_outputs(summary, payload, merged.get("json", False), merged.get("force", False), merged.get("max_memory_updates", 50))
    write_feedback(merged.get("feedback"))
    paths = []
    if merged.get("auto_init"):
        paths = auto_init_integrations(root, payload, dry_run=merged.get("dry_run", False), tools_override=merged.get("tools"), templates_dir=merged.get("templates"))
        if not args.quiet:
            print(f"AutoInit: {len(paths)} integration file(s) {'planned' if args.dry_run else 'updated'}.")
    if not args.quiet:
        status = "updated" if changed else "no changes"
        msg = f"🧠 Smriti summary {status}. Files: {len(items)}. Elapsed: {elapsed:.3f}s."
        if prev_payload:
            a, r, m = compute_diff(prev_payload, payload)
            msg += f" Diff: +{a} -{r} ~{m}."
        print(msg)
        if merged.get("verbose"):
            print(f"Root: {root}")
            print(f"IncludeExt: {','.join(sorted(include_ext))}")
            print(f"ExcludeDirs: {','.join(sorted(exclude_dirs))}")
            if merged.get("auto_init"):
                print(f"IntegrationsUpdated: {len(paths)}")
                for p in paths:
                    print(f"- {p}")
    if merged.get("diff") and prev_payload:
        write_diff_json(prev_payload, payload)
    if merged.get("metrics"):
        a, r, m = compute_diff(prev_payload or {"files": []}, payload)
        write_metrics_entry(root, payload, elapsed, changed, (a, r, m), len(paths), paths)

if __name__ == "__main__":
    main()
