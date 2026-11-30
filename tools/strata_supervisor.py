"""Small, restartable task runner for the local Strata OpenAI-compatible API.

Run from the repository root: python tools/strata_supervisor.py [--once]
Only task-declared text files can be published. Never run on main.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import strata_state
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen


ROOT = Path(os.getenv("STRATA_WORKTREE_ROOT", str(Path(__file__).resolve().parents[1]))).resolve()
WORKSPACE = Path(os.getenv("BC250_ROOT", str(ROOT.parent))).resolve()
RUNTIME = Path(os.getenv("STRATA_RUNTIME_DIR", str(ROOT))).resolve()
RUNTIME.mkdir(parents=True, exist_ok=True)
QUEUE = Path(os.getenv("STRATA_QUEUE_PATH", str(ROOT / "TASK_QUEUE.json"))).resolve()
CHECKPOINT = Path(os.getenv("STRATA_CHECKPOINT_PATH", str(RUNTIME / "STRATA_CHECKPOINT.json"))).resolve()
MEMORY = Path(os.getenv("STRATA_MEMORY_PATH", str(RUNTIME / "STRATA_MEMORY.jsonl"))).resolve()
METRICS = Path(os.getenv("STRATA_METRICS_PATH", str(RUNTIME / "STRATA_METRICS.json"))).resolve()
STATE_DB = Path(os.getenv("STRATA_SQLITE_PATH", str(RUNTIME / "strata-state.sqlite3"))).resolve()
MODEL_URL = os.getenv("STRATA_URL", "http://127.0.0.1:8080").rstrip("/")
PUBLIC_HOSTS = {"raw.githubusercontent.com", "github.com", "learn.microsoft.com", "www.xbox.com", "news.xbox.com", "www.amd.com", "blog.playstation.com"}
STATS = {"tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "last_validation_utc": None}
if METRICS.exists():
    STATS.update(json.loads(METRICS.read_text(encoding="utf-8")))
TEXT_SUFFIXES = {".md", ".json", ".py", ".ps1", ".yml", ".yaml", ".txt", ".c", ".h"}
SOURCE_SUFFIXES = TEXT_SUFFIXES | {".inf"}
FORBIDDEN_PARTS = {".git", "evidence", "secrets", "firmware", "scratch", "toolchain"}
SAFE_COMMANDS = {
    "rg": {"--files", "-n", "-i", "-g", "--glob", "--max-count"},
    "python": {"-m", "-B"},
    "git": {"status", "diff", "log", "show", "branch", "rev-parse"},
}
DEFAULT_TASK_LIMITS = {
    "max_response_tokens": ("STRATA_MAX_RESPONSE_TOKENS", 8192),
    "max_output_tokens": ("STRATA_MAX_TASK_OUTPUT_TOKENS", 20000),
    "max_input_tokens": ("STRATA_MAX_TASK_INPUT_TOKENS", 40000),
    "max_steps": ("STRATA_MAX_TASK_STEPS", 8),
    "max_execution_seconds": ("STRATA_TASK_TIMEOUT_SECONDS", 900),
    "max_progress_stall_seconds": ("STRATA_PROGRESS_TIMEOUT_SECONDS", 900),
    "max_identical_tool_calls": ("STRATA_MAX_IDENTICAL_TOOL_CALLS", 2),
    "max_history_groups": ("STRATA_MAX_HISTORY_GROUPS", 3),
}


def task_limits(task):
    limits = {}
    for name, (env_name, default) in DEFAULT_TASK_LIMITS.items():
        value = int(os.getenv(env_name, str(default)))
        if value <= 0:
            raise ValueError(f"{env_name} must be a positive integer")
        limits[name] = value
    overrides = task.get("execution_limits", {})
    if not isinstance(overrides, dict) or set(overrides) - set(limits):
        raise ValueError("execution_limits contains an unsupported setting")
    justification = task.get("budget_justification", "")
    for name, value in overrides.items():
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"execution_limits.{name} must be a positive integer")
        if value > limits[name] and not (isinstance(justification, str) and justification.strip()):
            raise ValueError("larger task budgets require budget_justification")
        limits[name] = value
    return limits


def task_in_worker_scope(task):
    raw_types = os.getenv("STRATA_ALLOWED_TASK_TYPES")
    raw_areas = os.getenv("STRATA_ALLOWED_AREAS")
    if raw_types is None and raw_areas is None:
        return True
    allowed_types = set(json.loads(raw_types)) if raw_types is not None else set()
    allowed_areas = set(json.loads(raw_areas)) if raw_areas is not None else set()
    area = task.get("area")
    task_type = task.get("task_type")
    if task_type is None:
        task_type = "PS5" if isinstance(area, str) and area.startswith("RE") else (
            "XBOX" if isinstance(area, str) and area.startswith("XRE") else (
                "NAGI" if area == "NAGI" else "UNKNOWN"))
    return (not allowed_types or task_type in allowed_types) and (not allowed_areas or area in allowed_areas)


def response_token_limit(task):
    limits = task_limits(task)
    remaining = limits["max_output_tokens"] - int(task.get("output_tokens_total", 0))
    if remaining <= 0:
        raise RuntimeError("TASK_OUTPUT_TOKEN_BUDGET_EXCEEDED")
    return min(limits["max_response_tokens"], remaining)


class ToolCallGuard:
    """Stop a task after it repeats the same tool call beyond its configured allowance."""

    def __init__(self, limit=2, counts=None):
        self.limit = limit
        self.counts = {
            fingerprint: int(count)
            for fingerprint, count in (counts or {}).items()
            if isinstance(fingerprint, str) and re.fullmatch(r"[0-9a-f]{64}", fingerprint)
            and isinstance(count, int) and not isinstance(count, bool) and count > 0
        }

    def observe(self, name, arguments):
        canonical = json.dumps({"tool": name, "arguments": arguments}, sort_keys=True,
                               separators=(",", ":"), ensure_ascii=True)
        fingerprint = hashlib.sha256(canonical.encode("ascii")).hexdigest()
        count = self.counts.get(fingerprint, 0) + 1
        self.counts[fingerprint] = count
        return {"fingerprint": fingerprint, "count": count, "repeated_limit": count > self.limit}


def compact_history(recent, compact, step, max_groups):
    while len(recent) > max_groups:
        old = recent.pop(0)
        for item in old:
            for call in item.get("tool_calls", []):
                compact.append(f"step {step}: {call['function']['name']} {call['function']['arguments'][:120]}")
            if item.get("role") == "tool":
                compact.append(f"step {step}: tool result {str(item.get('content', ''))[:240]}")
    return compact[-12:]


def atomic_json(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def mark_task_success(task, summary):
    task.update(status="done", summary=summary[:1000])
    task.pop("error", None)
    task.pop("validation_error", None)


def publication_review_reason(task, error):
    """Return a review disposition for deterministic publication-policy holds."""
    if task.get("status") != "done":
        return None
    message = str(error).lower()
    markers = ("automatic publication rejects", "automatic publication requires",
               "publication requires", "possible credential in publication",
               "publication branch mismatch or main")
    return "validated result is awaiting manual publication review" if any(marker in message for marker in markers) else None


def mark_publication_held(task, error):
    reason = publication_review_reason(task, error)
    if reason is None:
        return False
    task["status"] = "done"
    task["review_status"] = "pending"
    task["publication_error"] = str(error)[:500]
    task["error"] = reason
    task.pop("retry_at", None)
    return True


def handle_task_exception(task, error):
    """Persist task failures as retryable, quarantined, or review-held states."""
    attempts = int(task.get("attempts", 0)) + 1
    detail = str(error)
    if mark_publication_held(task, detail):
        task["attempts"] = attempts
        return
    if detail.startswith("TASK_LOOP_DETECTED"):
        loops = int(task.get("loop_retries", 0)) + 1
        task["loop_retries"] = loops
        status = "retry_scheduled" if loops == 1 else "quarantined"
    elif detail.startswith(("TASK_OUTPUT_TOKEN_BUDGET_EXCEEDED",
                            "TASK_INPUT_TOKEN_BUDGET_EXCEEDED",
                            "TASK_STEP_BUDGET_EXCEEDED")):
        status = "quarantined"
    else:
        status = "retry_scheduled" if attempts <= 1 else "quarantined"
    task.update(status=status, attempts=attempts, error=detail[:1000])
    if status == "retry_scheduled":
        task["retry_at"] = time.time() + min(60 * 2 ** (attempts - 1), 900)
    else:
        task.pop("retry_at", None)


def persist_metrics():
    """Merge counters monotonically so an older worker cannot roll metrics back."""
    latest = {}
    if METRICS.exists():
        try:
            latest = json.loads(METRICS.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            latest = {}
    for key in ("tool_calls", "input_tokens", "output_tokens"):
        STATS[key] = max(int(STATS.get(key, 0)), int(latest.get(key, 0)))
    timestamps = [value for value in (STATS.get("last_validation_utc"), latest.get("last_validation_utc")) if value]
    STATS["last_validation_utc"] = max(timestamps) if timestamps else None
    atomic_json(METRICS, STATS)


def confined(relative, *, writable=False):
    path = (ROOT / relative).resolve()
    repo_relative = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else ""
    public_manifest = relative == "tools/firmware/cyan_skillfish2.json" and not writable
    public_tool_source = repo_relative.startswith("tools/firmware/") and path.suffix.lower() == ".py"
    if (not path.is_relative_to(ROOT) or (FORBIDDEN_PARTS.intersection(path.relative_to(ROOT).parts)
                                           and not public_manifest and not public_tool_source)
            or path.name.lower().startswith((".env", "credential", "secret"))
            or path.suffix.lower() in {".pem", ".key", ".pfx", ".p12"}):
        raise ValueError("path outside allowed source and documentation tree")
    if writable and (path.suffix.lower() not in TEXT_SUFFIXES or (path.exists() and path.stat().st_size > 1_000_000)):
        raise ValueError("only small text files may be written")
    return path


def declared_output_snapshots(task):
    """Capture declared output hashes so pre-existing files are not mistaken for task results."""
    snapshots = {}
    for relative in task.get("allowed_writes", []):
        path = confined(relative, writable=True)
        snapshots[relative] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return snapshots


def declared_outputs_changed(task, snapshots):
    """Return true only when this attempt created or changed a declared output."""
    for relative in task.get("allowed_writes", []):
        path = confined(relative, writable=True)
        if not path.is_file():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != snapshots.get(relative):
            return True
    return False


def apply_patch_file(relative, patch_text, task):
    """Apply one unified diff to one exact task-declared file."""
    if relative not in task.get("allowed_writes", []):
        raise ValueError("patch target is not declared in task")
    if not isinstance(patch_text, str) or len(patch_text.encode("utf-8")) > 20_000:
        raise ValueError("patch must be text no larger than 20 KB")
    path = confined(relative, writable=True)
    if not path.is_file():
        raise ValueError("apply_patch requires an existing declared file")
    normalized = relative.replace("\\", "/")
    lines = patch_text.splitlines()
    expected = f"diff --git a/{normalized} b/{normalized}"
    if (sum(line.startswith("diff --git ") for line in lines) != 1
            or lines.count(expected) != 1
            or lines.count(f"--- a/{normalized}") != 1
            or lines.count(f"+++ b/{normalized}") != 1):
        raise ValueError("patch must change only one declared file")
    for check in (True, False):
        argv = ["git", "apply"]
        if check:
            argv.append("--check")
        argv.extend(("--whitespace=nowarn", "-"))
        env = {key: value for key, value in os.environ.items()
               if key != "GIT_CONFIG_COUNT" and not key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
        result = subprocess.run(argv, cwd=ROOT, input=patch_text, capture_output=True,
                                text=True, timeout=30, check=False, env=env)
        if result.returncode:
            message = (result.stderr or result.stdout).strip()[:1000]
            raise ValueError(f"patch {'check' if check else 'application'} failed: {message}")
    return {"changed": normalized, "patch_bytes": len(patch_text.encode("utf-8"))}


def run(argv, timeout=120):
    result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=timeout, shell=False)
    return {"exit_code": result.returncode, "stdout": result.stdout[-6000:], "stderr": result.stderr[-3000:]}


def command(args):
    argv = args["argv"]
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
        raise ValueError("argv must be a string list")
    executable = Path(argv[0]).name.lower().removesuffix(".exe")
    if executable not in SAFE_COMMANDS:
        raise ValueError("command is outside the read-only allowlist")
    if executable == "git" and (len(argv) < 2 or argv[1] not in SAFE_COMMANDS["git"]):
        raise ValueError("git mutation is reserved for the supervisor")
    approved_python = argv[1:3] == ["-m", "unittest"] or argv[1:4] == ["-B", "-m", "unittest"] or argv[1:3] == ["-B", "tools/facts/gen_facts.py"]
    if executable == "python" and not approved_python:
        raise ValueError("only approved host tests are allowed")
    if executable == "rg" and any(x.startswith("-") and x not in SAFE_COMMANDS["rg"] for x in argv[1:]):
        raise ValueError("unsupported rg option")
    return run(argv, 90)


def tool(name, args, task):
    sources = task.get("sources")
    if sources:
        if name == "read_file" and args["path"] not in sources:
            raise ValueError("read path is not a declared task source")
        if name == "fetch_url" and args["url"] not in sources:
            raise ValueError("URL is not a declared task source")
        if name not in ("read_file", "fetch_url", "write_file", "apply_patch") and not (name == "terminal" and task.get("allow_tests")):
            raise ValueError("source-scoped task permits only source reads and declared writes")
    if name == "list_files":
        if Path(args["glob"]).is_absolute() or ".." in Path(args["glob"]).parts:
            raise ValueError("glob must stay within repository")
        return {"files": [str(p.relative_to(ROOT)).replace("\\", "/") for p in ROOT.glob(args["glob"]) if p.is_file() and not FORBIDDEN_PARTS.intersection(p.relative_to(ROOT).parts)][:80]}
    if name == "read_file":
        source = confined(args["path"]).read_text(encoding="utf-8", errors="replace")
        if "start_line" not in args and "max_lines" not in args:
            return {"content": source[:12000], "truncated": len(source) > 12000}
        start_line = args.get("start_line", 1)
        max_lines = args.get("max_lines", 200)
        if (isinstance(start_line, bool) or not isinstance(start_line, int) or not 1 <= start_line <= 1_000_000
                or isinstance(max_lines, bool) or not isinstance(max_lines, int) or not 1 <= max_lines <= 400):
            raise ValueError("read_file line range must use start_line 1..1000000 and max_lines 1..400")
        lines = source.splitlines(keepends=True)
        selected = lines[start_line - 1:start_line - 1 + max_lines]
        content = "".join(selected)
        return {"content": content[:12000], "start_line": start_line,
                "end_line": start_line + len(selected) - 1,
                "truncated": start_line - 1 + len(selected) < len(lines) or len(content) > 12000}
    if name == "fetch_url":
        url = args["url"]
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in PUBLIC_HOSTS or parsed.username or parsed.password:
            raise ValueError("URL is outside approved public source hosts")
        class PublicRedirects(HTTPRedirectHandler):
            def redirect_request(self, request, fp, code, msg, headers, new_url):
                target = urlparse(new_url)
                if target.scheme != "https" or target.hostname not in PUBLIC_HOSTS:
                    raise ValueError("redirect leaves approved public source hosts")
                return super().redirect_request(request, fp, code, msg, headers, new_url)
        request = Request(url, headers={"User-Agent": "BC250-source-review/1.0"})
        with build_opener(PublicRedirects()).open(request, timeout=30) as response:
            content_type = response.headers.get("Content-Type", "").lower()
            if not any(value in content_type for value in ("text/", "application/json")):
                raise ValueError("only public text sources are admitted")
            return {"url": response.url, "content": response.read(12000).decode("utf-8", errors="replace")}
    if name == "write_file":
        if args["path"] not in task["allowed_writes"]:
            raise ValueError("write target is not declared in task")
        path = confined(args["path"], writable=True)
        content = args["content"]
        if len(content.encode("utf-8")) > 100_000:
            raise ValueError("write exceeds task limit")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return {"written": args["path"], "bytes": len(content.encode("utf-8"))}
    if name == "apply_patch":
        return apply_patch_file(args["path"], args["patch"], task)
    if name in ("terminal", "git"):
        return command(args)
    if name == "compile":
        return run(["pwsh", "-NoProfile", "-File", "driver/kmd/build.ps1", "-Kits", str(WORKSPACE / "toolchain/nuget"), "-Out", str(WORKSPACE / "scratch/strata-kmd"), "-QualityWorkspace", str(WORKSPACE), "-CompileOnly", "-Flavour", "release"], 1800)
    if name == "ghidra_headless":
        ghidra = os.getenv("GHIDRA_HEADLESS")
        if not ghidra or not Path(ghidra).is_file():
            return {"error": "GHIDRA_HEADLESS is not configured"}
        target = (WORKSPACE / args["path"]).resolve()
        if not target.is_relative_to(WORKSPACE) or not target.is_file():
            raise ValueError("analysis input must be an existing workspace file")
        if target.suffix.lower() not in {".bin", ".elf", ".exe", ".dll", ".sys"}:
            raise ValueError("unsupported static analysis input")
        project = WORKSPACE / "scratch/ghidra"
        project.mkdir(parents=True, exist_ok=True)
        return run([ghidra, str(project), "strata", "-import", str(target), "-deleteProject"], 1200)
    raise ValueError("unknown tool")


def definitions(task):
    def spec(name, description, properties, required):
        return {"type": "function", "function": {"name": name, "description": description, "parameters": {"type": "object", "properties": properties, "required": required}}}
    string = {"type": "string"}
    argv = {"type": "array", "items": string}
    all_tools = [
        spec("list_files", "List up to 80 matching repository paths", {"glob": string}, ["glob"]),
        spec("read_file", "Read a declared source prefix or a bounded line window", {
            "path": string,
            "start_line": {"type": "integer", "minimum": 1, "maximum": 1000000},
            "max_lines": {"type": "integer", "minimum": 1, "maximum": 400}}, ["path"]),
        spec("fetch_url", "Read at most 12k bytes of an approved public source", {"url": string}, ["url"]),
        spec("write_file", "Write only a task-declared text file", {"path": string, "content": string}, ["path", "content"]),
        spec("apply_patch", "Apply one small unified diff to one task-declared existing file", {
            "path": string, "patch": string}, ["path", "patch"]),
        spec("terminal", "Read-only search or approved host test", {"argv": argv}, ["argv"]),
        spec("git", "Read-only Git inspection", {"argv": argv}, ["argv"]),
        spec("compile", "Build KMD CompileOnly without installation", {}, []),
        spec("ghidra_headless", "Static analysis when GHIDRA_HEADLESS is configured", {"path": string}, ["path"]),
    ]
    allowed=set(task.get("tools", []))
    if task.get("sources"):
        sources = task["sources"]
        if any(not source.startswith("https://") for source in sources):
            allowed.add("read_file")
        allowed.add("write_file")
        if task.get("allow_public_fetch") and any(source.startswith("https://") for source in sources):
            allowed.add("fetch_url")
        if task.get("allow_tests"): allowed.add("terminal")
        if any(path.replace("\\", "/").startswith(("tools/tests/", "tools/firmware/", "tools/release/"))
               for path in task.get("allowed_writes", [])):
            allowed.add("apply_patch")
    if not allowed: allowed.update(("read_file", "list_files", "write_file"))
    return [item for item in all_tools if item["function"]["name"] in allowed]


def api(messages, model, task, step=0):
    tools=definitions(task)
    max_tokens = response_token_limit(task)
    body = json.dumps({"model": model, "messages": messages, "tools": tools, "tool_choice": "auto", "max_tokens": max_tokens, "temperature": 0}).encode()
    headers = {"Content-Type": "application/json"}
    if os.getenv("STRATA_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["STRATA_API_KEY"]
    request = Request(MODEL_URL + "/v1/chat/completions", data=body, headers=headers)
    with urlopen(request, timeout=float(os.getenv("STRATA_API_TIMEOUT", "240"))) as response:
        payload = json.load(response)
    usage = payload.get("usage") or {}
    prompt_tokens = usage.get("prompt_tokens", 0)
    output_tokens = usage.get("completion_tokens", max_tokens)
    if isinstance(prompt_tokens, int) and prompt_tokens > 0:
        STATS["input_tokens"] += prompt_tokens
        task["input_tokens_total"] = int(task.get("input_tokens_total", 0)) + prompt_tokens
    if not isinstance(output_tokens, int) or output_tokens < 0:
        output_tokens = max_tokens
    STATS["output_tokens"] += output_tokens
    task["output_tokens_total"] = int(task.get("output_tokens_total", 0)) + output_tokens
    telemetry = {"task": task["id"], "step": step, "status": "model_response",
                             "input_tokens_this_response": prompt_tokens if isinstance(prompt_tokens, int) and prompt_tokens > 0 else None,
                             "input_tokens_total": task.get("input_tokens_total", 0),
                             "output_tokens_this_response": output_tokens,
                             "output_tokens_total": task["output_tokens_total"],
                             "max_tokens_this_response": max_tokens}
    atomic_json(CHECKPOINT, telemetry)
    persist_metrics()
    db = strata_state.connect(STATE_DB)
    try:
        strata_state.event(db, "model_response", {key: telemetry[key] for key in (
            "task", "step", "input_tokens_this_response", "input_tokens_total",
            "output_tokens_this_response", "output_tokens_total",
            "max_tokens_this_response")})
    finally:
        db.close()
    if output_tokens > max_tokens:
        telemetry["status"] = "response_token_limit_exceeded"
        atomic_json(CHECKPOINT, telemetry)
        raise RuntimeError("MODEL_RESPONSE_TOKEN_LIMIT_EXCEEDED")
    try:
        choice=payload["choices"][0]
        if not isinstance(choice.get("message"),dict): raise ValueError("missing message")
        return choice
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise RuntimeError(f"MALFORMED_MODEL_RESPONSE: {exc}") from exc


def active_model():
    with urlopen(MODEL_URL + "/v1/models", timeout=10) as response:
        models = json.load(response)["data"]
    return models[0]["id"]


def current_branch():
    return run(["git", "branch", "--show-current"])["stdout"].strip()


def publish(task):
    if task.get("publication_policy") != "unit-tested-code":
        raise RuntimeError("automatic publication requires unit-tested-code policy")
    allowed_prefixes = ("tools/firmware/", "tools/tests/", "tools/release/")
    declared = task.get("allowed_writes", [])
    if not declared or any(not path.replace("\\", "/").startswith(allowed_prefixes)
                           or Path(path).suffix.lower() not in {".py", ".json"} for path in declared):
        raise RuntimeError("automatic publication is limited to declared Python tools/tests and JSON metadata")
    checks = task.get("verify", [])
    if not any(isinstance(check, list) and len(check) >= 3 and check[:2] == ["python", "-m"]
               and check[2] == "unittest" for check in checks):
        raise RuntimeError("automatic publication requires a declared unittest validation")
    branch = current_branch()
    if branch != task["branch"] or branch == "main":
        raise RuntimeError("publication branch mismatch or main")
    if run(["git", "diff", "--cached", "--quiet"])["exit_code"] != 0:
        raise RuntimeError("publication requires an empty Git index")
    paths = list(declared)
    for relative in paths:
        tracked = run(["git", "ls-files", "--error-unmatch", "--", relative])
        if tracked["exit_code"] == 0:
            change = run(["git", "diff", "--numstat", "--", relative])
            if change["stdout"].strip():
                fields = change["stdout"].splitlines()[0].split("\t")
                if len(fields) != 3 or not fields[0].isdigit() or not fields[1].isdigit():
                    raise RuntimeError("could not validate changed-line counts")
                added, deleted = int(fields[0]), int(fields[1])
                if deleted > 20 or deleted > added:
                    raise RuntimeError("automatic publication rejects large deletion from an existing file")
        path = confined(relative)
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES or path.stat().st_size > 100_000:
            raise RuntimeError("publication requires small declared text files")
        content = path.read_text(encoding="utf-8")
        if re.search(r"-----BEGIN .*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}", content):
            raise RuntimeError("possible credential in publication")
        if relative.replace("\\", "/").startswith("tools/tests/") and not re.search(r"\bassert\b|\.assert[A-Z]\w*\(", content):
            raise RuntimeError("automatic publication requires test assertions in each test artifact")
    review_log = Path(os.getenv("STRATA_REVIEW_LOG_PATH", str(ROOT / "STRATA_REVIEWED.json"))).resolve()
    review_data = json.loads(review_log.read_text(encoding="utf-8")) if review_log.exists() else {"schema_version": 1, "reviewed_task_ids": []}
    if task["id"] not in review_data["reviewed_task_ids"]:
        review_data["reviewed_task_ids"].append(task["id"])
    review_data["reviewed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    review_data["review_basis"] = "Automatically published after declared deterministic unittest validation and restricted-path/credential checks."
    atomic_json(review_log, review_data)
    try:
        review_path = review_log.relative_to(ROOT).as_posix()
    except ValueError:
        review_path = None
    if review_path and review_path not in paths:
        paths.append(review_path)
    for argv in (["git", "add", "--", *paths], ["git", "commit", "-m", task["commit_message"]], ["git", "push", "origin", branch]):
        result = run(argv, 120)
        if result["exit_code"]:
            raise RuntimeError(result["stderr"] or result["stdout"])
    return run(["git", "rev-parse", "HEAD"])["stdout"].strip()


def work(task, model):
    limits = task_limits(task)
    output_snapshots = declared_output_snapshots(task)
    checkpoint = json.loads(CHECKPOINT.read_text(encoding="utf-8")) if CHECKPOINT.exists() else {}
    if checkpoint.get("task") == task["id"]:
        task["output_tokens_total"] = max(int(task.get("output_tokens_total", 0)),
                                           int(checkpoint.get("output_tokens_total", 0)))
        task["input_tokens_total"] = max(int(task.get("input_tokens_total", 0)),
                                          int(checkpoint.get("input_tokens_total", 0)))
        task["tool_call_counts"] = checkpoint.get("tool_call_counts", task.get("tool_call_counts", {}))
    started = time.monotonic()
    tool_guard = ToolCallGuard(limits["max_identical_tool_calls"], task.get("tool_call_counts"))
    memory = MEMORY.read_text(encoding="utf-8").splitlines()[-8:] if MEMORY.exists() else []
    fixed_sources = task.get("sources", [])
    local_sources = [source for source in fixed_sources if not source.startswith("https://")]
    url_sources = [source for source in fixed_sources if source.startswith("https://")]
    available_tools = [item["function"]["name"] for item in definitions(task)]
    examples = {}
    if "read_file" in available_tools:
        examples["read_file"] = {"path": local_sources[0] if local_sources else "README.md"}
    if "fetch_url" in available_tools:
        examples["fetch_url"] = {"url": url_sources[0]}
    if "list_files" in available_tools:
        examples["list_files"] = {"glob": task.get("list_glob", "docs/research/ps5-dump-strata-review.md")}
    if "write_file" in available_tools:
        examples["write_file"] = {"path": task["allowed_writes"][0] if task.get("allowed_writes") else "", "content": "..."}
    if "apply_patch" in available_tools:
        examples["apply_patch"] = {"path": task["allowed_writes"][0] if task.get("allowed_writes") else "",
                                   "patch": "diff --git a/<path> b/<path>\\n--- a/<path>\\n+++ b/<path>\\n@@ -1 +1 @@\\n-old\\n+new\\n"}
    if "terminal" in available_tools:
        examples["terminal"] = {"argv": task.get("test_command", ["python", "-m", "unittest", "tools.test_strata_daemon"])}
    base = [
        {"role": "system", "content": "You are a local BC-250 engineering agent. Use only the exposed task-scoped tools. File access is not implicit: read_file may read only exact paths in sources, and write_file or apply_patch may change only exact paths in allowed_writes. Never read user-profile, Strata application, environment, secret or undeclared paths. Do not touch hardware or firmware bytes. Read only the minimum source window needed, once. Never reread a file or repeat a tool call. For code tasks, prefer apply_patch with one small unified diff to an existing file. Do not replace an existing source or test file with a full-file write. For terminal, run only the supplied test_command, once; after failure make one bounded correction and rerun once. If it still fails, stop and report the exact error. For Markdown output, keep sentences to 25 words or fewer. Avoid semicolons, en or em dashes, and synonym rotation. If a source is insufficient, stop and state the blocker. Complete only the declared artifact and keep the final summary concise."},
        {"role": "user", "content": json.dumps({"objective": task["objective"], "sources": fixed_sources, "allowed_writes": task["allowed_writes"], "available_tools": available_tools, "tool_limits": {"read_file": "exact local source paths only; optional bounded start_line/max_lines window", "fetch_url": "exact public URLs listed in sources only", "write_file": "exact paths listed in allowed_writes only", "apply_patch": "one unified diff under 20 KB for one exact declared existing file", "terminal": "only test_command"}, "execution_limits": limits, "examples": examples, "test_command": task.get("test_command"), "previous_validation_error": task.get("validation_error"), "prior_tool_errors": [{"tool": item.get("tool"), "reason": "A prior call was rejected by task-scoped permissions."} for item in task.get("invalid_tool_history", [])[-3:] if isinstance(item, dict)], "prior_memory": memory}, ensure_ascii=False)},
    ]
    recent = []
    compact = []
    for step in range(limits["max_steps"]):
        elapsed = time.monotonic() - started
        if elapsed >= limits["max_execution_seconds"]:
            atomic_json(CHECKPOINT, {"task": task["id"], "step": step, "status": "task_timeout",
                                     "elapsed_seconds": round(elapsed, 1),
                                     "output_tokens_total": task.get("output_tokens_total", 0)})
            raise RuntimeError("TASK_EXECUTION_TIMEOUT")
        if int(task.get("input_tokens_total", 0)) >= limits["max_input_tokens"]:
            if declared_outputs_changed(task, output_snapshots):
                task["artifact_changed"] = True
                return "Declared artifact exists at the input-token limit. It will be validated."
            raise RuntimeError("TASK_INPUT_TOKEN_BUDGET_EXCEEDED")
        if int(task.get("output_tokens_total", 0)) >= limits["max_output_tokens"]:
            if declared_outputs_changed(task, output_snapshots):
                task["artifact_changed"] = True
                return "Output artifact exists at the task output-token limit. It will be validated."
            atomic_json(CHECKPOINT, {"task": task["id"], "step": step, "status": "output_budget_exhausted",
                                     "output_tokens_total": task.get("output_tokens_total", 0)})
            raise RuntimeError("TASK_OUTPUT_TOKEN_BUDGET_EXCEEDED")
        summary = [{"role": "user", "content": "Earlier tool actions, compacted:\n" + "\n".join(compact[-20:])}] if compact else []
        messages = base + summary + [message for group in recent for message in group]
        choice = api(messages, model, task, step=step)
        if int(task.get("input_tokens_total", 0)) > limits["max_input_tokens"]:
            atomic_json(CHECKPOINT, {"task": task["id"], "step": step,
                                     "status": "input_token_budget_exceeded",
                                     "input_tokens_total": task.get("input_tokens_total", 0),
                                     "output_tokens_total": task.get("output_tokens_total", 0)})
            if declared_outputs_changed(task, output_snapshots):
                task["artifact_changed"] = True
                return "Declared artifact exists at the input-token limit. It will be validated."
            raise RuntimeError("TASK_INPUT_TOKEN_BUDGET_EXCEEDED")
        message = choice["message"]
        group = [{k: v for k, v in message.items() if k in ("role", "content", "tool_calls")}]
        calls = message.get("tool_calls") or []
        if not calls:
            if declared_outputs_changed(task, output_snapshots):
                task["artifact_changed"] = True
                atomic_json(CHECKPOINT, {"task": task["id"], "step": step, "status": "response", "summary": (message.get("content") or "")[:3000]})
                return message.get("content") or ""
            group.append({"role": "user", "content": "No declared output changed during this attempt. Make the smallest allowed change, then run the supplied validation."})
        else:
            for call in calls:
                STATS["tool_calls"] += 1
                args = {}
                try:
                    args = json.loads(call["function"]["arguments"])
                    name=call["function"]["name"]
                    loop = tool_guard.observe(name, args)
                    task["tool_call_counts"] = dict(tool_guard.counts)
                    db = strata_state.connect(STATE_DB)
                    try:
                        strata_state.event(db, "tool_call", {
                            "task": task["id"], "step": step, "tool": name,
                            "fingerprint": loop["fingerprint"], "occurrence": loop["count"]})
                    finally:
                        db.close()
                    if loop["repeated_limit"]:
                        atomic_json(CHECKPOINT, {"task": task["id"], "step": step, "status": "repeated_tool_call",
                                                 "tool": name, "fingerprint": loop["fingerprint"],
                                                 "repeat_count": loop["count"],
                                                 "tool_call_counts": task["tool_call_counts"],
                                                 "input_tokens_total": task.get("input_tokens_total", 0),
                                                 "output_tokens_total": task.get("output_tokens_total", 0)})
                        raise RuntimeError("TASK_LOOP_DETECTED: repeated identical tool call")
                    if name not in {x["function"]["name"] for x in definitions(task)}:
                        raise PermissionError(f"TOOL_NOT_ALLOWED: {name}")
                    result = tool(name, args, task)
                except Exception as error:
                    if isinstance(error, RuntimeError) and str(error).startswith("TASK_LOOP_DETECTED"):
                        raise
                    code="TOOL_NOT_ALLOWED" if isinstance(error,PermissionError) else "INVALID_TOOL_CALL"
                    history = task.setdefault("invalid_tool_history", [])
                    history.append({"tool": call.get("function", {}).get("name", "unknown"),
                                    "argument_keys": sorted(args) if isinstance(args, dict) else [],
                                    "path": args.get("path") if isinstance(args, dict) else None,
                                    "reason": str(error)[:300]})
                    del history[:-3]
                    result = {"error_code":code,"reason":str(error),"available_tools":[x["function"]["name"] for x in definitions(task)],"suggested_action":f"Do not retry that path. Read only one of these exact declared sources: {fixed_sources}. Write only to: {task['allowed_writes']}. For terminal, use the supplied test_command: {task.get('test_command')}"}
                    invalid=int(task.get("invalid_tool_calls",0))+1; task["invalid_tool_calls"]=invalid
                    if invalid>=3:
                        atomic_json(CHECKPOINT,{"task":task["id"],"status":"retry_scheduled","reason":code,"invalid_calls":invalid,"last_error":history[-1]})
                        raise RuntimeError("RETRY_SCHEDULED: repeated invalid tool calls")
                group.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result, ensure_ascii=False)[:7000]})
                atomic_json(CHECKPOINT, {"task": task["id"], "step": step, "status": "tool",
                                         "tool": call["function"]["name"], "result": str(result)[:1000],
                                         "tool_call_counts": task.get("tool_call_counts", {}),
                                         "input_tokens_total": task.get("input_tokens_total", 0),
                                         "output_tokens_total": task.get("output_tokens_total", 0)})
                db = strata_state.connect(STATE_DB)
                try: strata_state.checkpoint(db, task["id"], {"step": step, "tool": call["function"]["name"], "tool_call_counts": task.get("tool_call_counts", {}), "result": str(result)[:1000]})
                finally: db.close()
                persist_metrics()
        recent.append(group)
        compact = compact_history(recent, compact, step, limits["max_history_groups"])
    raise RuntimeError("TASK_STEP_BUDGET_EXCEEDED: split the task")


def main():
    global QUEUE
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--queue", type=Path, default=QUEUE)
    parser.add_argument("--task-id")
    args = parser.parse_args()
    QUEUE = args.queue if args.queue.is_absolute() else ROOT / args.queue
    approved_branch = os.getenv("STRATA_WORKER_BRANCH")
    if approved_branch and current_branch() != approved_branch:
        raise RuntimeError("current branch does not match the configured worker branch")
    model = active_model()
    state_db = strata_state.connect(STATE_DB)
    strata_state.recover_running(state_db)
    while True:
        queue = json.loads(QUEUE.read_text(encoding="utf-8"))
        task = next((item for item in queue["tasks"] if (item["status"] in ("pending", "retry_scheduled") or (args.task_id and item["id"] == args.task_id and item["status"] == "running")) and item.get("retry_at",0)<=time.time() and (not args.task_id or item["id"] == args.task_id) and task_in_worker_scope(item)), None)
        if task is None:
            return 0
        if current_branch() != task["branch"] or task["branch"] == "main":
            raise RuntimeError("switch to the task branch before running")
        task["invalid_tool_calls"] = 0
        task["status"] = "running"
        atomic_json(QUEUE, queue)
        strata_state.upsert_task(state_db, task, "running")
        try:
            summary = work(task, model)
            if task.get("artifact_changed") is not True:
                raise RuntimeError("task returned without creating or changing a declared output")
            for check in task.get("verify", []):
                result = run(check, 180)
                if result["exit_code"]:
                    detail=result["stdout"][-1500:]+result["stderr"][-1500:]
                    task["validation_error"]=detail
                    raise RuntimeError("validation failed. Correct the declared output and retry. " + detail)
            if task.get("verify"):
                STATS["last_validation_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                with state_db: state_db.execute("INSERT INTO validations(task_id,result,created_utc) VALUES(?,?,?)",(task["id"],"passed",STATS["last_validation_utc"]))
            mark_task_success(task, summary)
            atomic_json(QUEUE, queue)
            commit = publish(task) if task.get("publish") else None
            if commit:
                task["commit"] = commit
        except Exception as error:
            handle_task_exception(task, error)
        finally:
            try:
                atomic_json(QUEUE, queue)
                strata_state.upsert_task(state_db, task, task["status"])
                with MEMORY.open("a", encoding="utf-8") as file:
                    file.write(json.dumps({"id": task["id"], "status": task["status"], "summary": task.get("summary"), "error": task.get("error"), "commit": task.get("commit")}, ensure_ascii=False) + "\n")
                atomic_json(CHECKPOINT, {"task": task["id"], "status": task["status"], "attempts": task.get("attempts",0),
                                         "input_tokens_total": task.get("input_tokens_total", 0),
                                         "output_tokens_total": task.get("output_tokens_total", 0),
                                         "tool_call_counts": task.get("tool_call_counts", {})})
                persist_metrics()
            except Exception as persist_error:
                strata_state.event(state_db,"persistence_error",{"task":task.get("id"),"error":str(persist_error)})
        if args.once: state_db.close(); return 0 if task["status"]=="done" else 1
        time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
