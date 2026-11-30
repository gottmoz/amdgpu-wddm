"""Long-running, review-gated coordinator for the existing Strata supervisor.

Run in a dedicated research worktree. Create STRATA_STOP to shut down cleanly.
GitHub status and inbox live on separate agent/* branches. No main writes.
"""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

import strata_supervisor as worker


CODE_ROOT = Path(__file__).resolve().parents[1]
ROOT = Path(os.getenv("STRATA_WORKTREE_ROOT", str(CODE_ROOT))).resolve()
RUNTIME = worker.RUNTIME
def env_path(name, default):
    return Path(os.getenv(name, str(default))).resolve()


QUEUE = env_path("STRATA_QUEUE_PATH", ROOT / "TASK_QUEUE.json")
INBOX_QUEUE = env_path("STRATA_INBOX_QUEUE_PATH", RUNTIME / "STRATA_INBOX_QUEUE.json")
GENERATED_QUEUE = env_path("STRATA_GENERATED_QUEUE_PATH", RUNTIME / "STRATA_GENERATED_QUEUE.json")
XBOX_QUEUE = env_path("STRATA_XBOX_QUEUE_PATH", ROOT / "XBOX_TASK_QUEUE.json")
# Templates belong to the coordinator checkout; sources are resolved from each worker root.
OBJECTIVES = env_path("STRATA_OBJECTIVES_PATH", CODE_ROOT / "STRATA_OBJECTIVES.json")
REVIEW_LOG = env_path("STRATA_REVIEW_LOG_PATH", ROOT / "STRATA_REVIEWED.json")
LOCK = env_path("STRATA_LOCK_PATH", RUNTIME / ".strata-daemon.lock")
STOP = env_path("STRATA_STOP_PATH", RUNTIME / "STRATA_STOP")
REJECTIONS = env_path("STRATA_REJECTIONS_PATH", RUNTIME / "STRATA_INBOX_REJECTIONS.json")
ENDURANCE = env_path("STRATA_ENDURANCE_PATH", RUNTIME / "STRATA_ENDURANCE.json")
RECOVERIES = env_path("STRATA_RECOVERIES_PATH", RUNTIME / "STRATA_RECOVERIES.json")
AREA_ROTATION = env_path("STRATA_AREA_ROTATION_PATH", RUNTIME / "STRATA_AREA_ROTATION.json")
LOG_DIR = env_path("STRATA_LOG_DIR", RUNTIME / "logs")
STATUS_BRANCH = os.getenv("STRATA_STATUS_BRANCH", "agent/strata-status")
STATUS_FILE = os.getenv("STRATA_STATUS_FILE", "AGENT_STATUS.json")
STATUS_MD_FILE = os.getenv("STRATA_STATUS_MD_FILE", "AGENT_STATUS.md")
INBOX_BRANCH = os.getenv("STRATA_INBOX_BRANCH", "agent/strata-inbox")
APPROVED_AREAS = set(json.loads(os.environ["STRATA_ALLOWED_AREAS"])) if os.getenv("STRATA_ALLOWED_AREAS") else {
    *(f"XRE{i:02d}" for i in range(1, 9)), *(f"RE{i:02d}" for i in range(1, 9))}
APPROVED_TYPES = set(json.loads(os.environ["STRATA_ALLOWED_TASK_TYPES"])) if os.getenv("STRATA_ALLOWED_TASK_TYPES") else set()
SENSITIVE = re.compile(r"\b(flash|reboot|voltage change|write register|extract key|bypass signature|install driver)\b", re.I)
TASK_BRANCHES = {
    "PS5": "research/ps5-firmware",
    "XBOX": "research/xbox-firmware",
    "NAGI": "agent/strata-nagi",
}
STOPPING = False


def worker_profile_active():
    return bool(os.getenv("STRATA_WORKER_ID"))


def task_queue_path():
    return QUEUE if worker_profile_active() else ROOT / "TASK_QUEUE.json"


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def endurance_state():
    if ENDURANCE.exists():
        return load(ENDURANCE)
    state = {"started_utc": utc_now(), "target_seconds": 28800, "work_seconds": 0,
             "idle_seconds": 0, "idle_reason": None, "worker_runs": 0}
    save(ENDURANCE, state)
    return state


def add_duration(field, seconds, reason=None):
    state = endurance_state()
    state[field] = round(state.get(field, 0) + max(0, seconds), 1)
    if reason:
        state["idle_reason"] = reason
    elif field == "work_seconds":
        state["idle_reason"] = None
    save(ENDURANCE, state)


def save(path, value):
    worker.atomic_json(path, value)


def load(path):
    if not path.exists():
        return {"schema_version": 1, "tasks": []}
    return json.loads(path.read_text(encoding="utf-8-sig"))


def git(*args):
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def gh_api(repo, path, method="GET", payload=None):
    argv = ["gh", "api", f"repos/{repo}/{path}", "-X", method, "-H", "Accept: application/vnd.github+json"]
    if payload is not None:
        argv += ["--input", "-"]
    result = subprocess.run(argv, input=json.dumps(payload) if payload is not None else None,
                            cwd=ROOT, capture_output=True, text=True, timeout=45)
    if result.returncode:
        if "HTTP 404" in result.stderr:
            return None
        raise RuntimeError(result.stderr.strip()[:500])
    return json.loads(result.stdout) if result.stdout.strip() else {}


def ensure_branch(repo, branch):
    if gh_api(repo, f"git/ref/heads/{branch}") is not None:
        return
    head = git("rev-parse", "HEAD")
    gh_api(repo, "git/refs", "POST", {"ref": f"refs/heads/{branch}", "sha": head})


def get_content(repo, branch, path):
    result = gh_api(repo, f"contents/{path}?ref={branch}")
    if result is None:
        return None, None
    return base64.b64decode(result["content"]).decode("utf-8"), result["sha"]


def put_content(repo, branch, path, content, message):
    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    for attempt in range(3):
        previous, sha = get_content(repo, branch, path)
        if previous == content:
            return False
        payload = {"message": message, "branch": branch, "content": encoded}
        if sha:
            payload["sha"] = sha
        try:
            gh_api(repo, f"contents/{path}", "PUT", payload)
            return True
        except RuntimeError as error:
            if "HTTP 409" not in str(error) or attempt == 2:
                raise
    return False


def task_key(task):
    return hashlib.sha256((task.get("area", "") + "\n" + task["objective"].strip().lower()).encode()).hexdigest()


def infer_task_type(area):
    if isinstance(area, str) and area.startswith("RE"):
        return "PS5"
    if isinstance(area, str) and area.startswith("XRE"):
        return "XBOX"
    if area == "NAGI":
        return "NAGI"
    return "UNKNOWN"


def validate_incoming(task, branch):
    if not isinstance(task, dict) or not re.fullmatch(r"IN-[A-Za-z0-9-]{3,48}", str(task.get("id", ""))):
        raise ValueError("invalid task ID")
    area = task.get("area")
    if area not in APPROVED_AREAS:
        raise ValueError("research area is outside the approved set")
    task_type = infer_task_type(area)
    if task.get("branch") != branch or branch != TASK_BRANCHES.get(task_type):
        raise ValueError("task branch does not match its approved worker")
    objective = task.get("objective")
    if not isinstance(objective, str) or not 20 <= len(objective) <= 1000 or SENSITIVE.search(objective):
        raise ValueError("objective is empty, oversized or outside offline research scope")
    sources = task.get("sources")
    if (not isinstance(sources, list) or not 1 <= len(sources) <= 8
            or not all(isinstance(source, str) and source for source in sources)):
        raise ValueError("one to eight exact task sources are required")
    if len(set(sources)) != len(sources):
        raise ValueError("task sources must be unique")
    allow_public_fetch = task.get("allow_public_fetch", False)
    if not isinstance(allow_public_fetch, bool):
        raise ValueError("allow_public_fetch must be a boolean")
    url_sources = [source for source in sources if source.startswith("https://")]
    if url_sources and not allow_public_fetch:
        raise ValueError("URL sources require allow_public_fetch=true")
    for source in sources:
        if source.startswith("https://"):
            parsed = worker.urlparse(source)
            if (parsed.hostname not in worker.PUBLIC_HOSTS or parsed.username or parsed.password
                    or parsed.query or parsed.fragment):
                raise ValueError("source URL is outside approved public documentation")
        else:
            path = worker.confined(source)
            if (not path.is_file() or path.suffix.lower() not in worker.SOURCE_SUFFIXES
                    or path.stat().st_size > 1_000_000):
                raise ValueError("source path must be an existing bounded text file")
    paths = task.get("allowed_writes")
    if not isinstance(paths, list) or not 1 <= len(paths) <= 2:
        raise ValueError("one or two output files are required")
    for relative in paths:
        path = worker.confined(relative, writable=True)
        if not (path.relative_to(ROOT).as_posix().startswith("docs/research/") and path.suffix == ".md"):
            raise ValueError("inbox tasks may write only research notes")
    if task.get("task_type", task_type) != task_type:
        raise ValueError("task type does not match its approved research area")
    if APPROVED_TYPES and task_type not in APPROVED_TYPES:
        raise ValueError("task type is outside this worker's configured scope")
    return {"id": task["id"], "area": task["area"], "branch": branch,
            "task_type": task_type, "objective": objective, "sources": sources,
            "allowed_writes": paths, "allow_public_fetch": allow_public_fetch, "status": "pending",
            "verify": [["python", "tools/quality/doclint.py", "--files", *paths]],
            "publish": False, "origin": "github_inbox"}


def import_inbox(repo, branch):
    content, _ = get_content(repo, INBOX_BRANCH, "TASK_INBOX.json")
    if content is None:
        put_content(repo, INBOX_BRANCH, "TASK_INBOX.json", '{"schema_version":1,"tasks":[]}\n', "agent: initialize task inbox")
        return 0
    incoming = json.loads(content)
    if incoming.get("schema_version") != 1 or not isinstance(incoming.get("tasks"), list):
        raise ValueError("invalid GitHub task inbox schema")
    inbox = load(INBOX_QUEUE)
    all_tasks = [task for path in (INBOX_QUEUE, XBOX_QUEUE, GENERATED_QUEUE, task_queue_path()) for task in load(path)["tasks"]]
    ids = {task["id"] for task in all_tasks}
    keys = {task_key(task) for task in all_tasks if "objective" in task}
    rejected = load(REJECTIONS)
    added = 0
    for raw in incoming["tasks"]:
        if isinstance(raw, dict) and raw.get("branch") in TASK_BRANCHES.values() and raw.get("branch") != branch:
            continue
        try:
            task = validate_incoming(raw, branch)
            if task["id"] in ids or task_key(task) in keys:
                continue
            inbox["tasks"].append(task)
            ids.add(task["id"])
            keys.add(task_key(task))
            added += 1
        except (ValueError, KeyError) as error:
            record = {"id": raw.get("id") if isinstance(raw, dict) else None, "reason": str(error)}
            if record not in rejected["tasks"]:
                rejected["tasks"].append(record)
    save(INBOX_QUEUE, inbox)
    save(REJECTIONS, rejected)
    return added


GENERATED = [
    {"id": "AUTO-XRE03-01", "area": "XRE03", "branch": "research/xbox-firmware",
     "objective": "Read XBOX_RESEARCH.md and the pinned XanaduXVD README at https://raw.githubusercontent.com/xboxoneresearch/XanaduXVD/50aa0dc89350de580b77f26ade1018b16b0bc1f8/README.md. Write a short source-derived note on documented XVD container fields and unknown Series X/S applicability. Do not read binaries.",
     "sources": ["XBOX_RESEARCH.md", "https://raw.githubusercontent.com/xboxoneresearch/XanaduXVD/50aa0dc89350de580b77f26ade1018b16b0bc1f8/README.md"],
     "allow_public_fetch": True,
     "allowed_writes": ["docs/research/xbox-xvd-source-note.md"]},
    {"id": "AUTO-XRE06-01", "area": "XRE06", "branch": "research/xbox-firmware",
     "objective": "Read XBOX_FIRMWARE_INVENTORY.json and tools/firmware/cyan_skillfish2.json. Write a short metadata-only comparison plan for public AMD microcode and unknown Xbox firmware identifiers. Do not read binary firmware.",
     "sources": ["XBOX_FIRMWARE_INVENTORY.json", "tools/firmware/cyan_skillfish2.json"],
     "allowed_writes": ["docs/research/xbox-amd-firmware-metadata-plan.md"]},
    {"id": "AUTO-NAGI-ADAPTER-OWNER-02", "area": "NAGI", "task_type": "NAGI",
     "branch": "agent/strata-nagi",
     "objective": "Summarize the adapter owner API and transition coverage in the listed source files. Report exercised transitions and one missing case only when supported by the tests. Do not infer hardware behavior. Keep the report under 150 words.",
     "sources": ["driver/kmd/adapter_owner.c", "driver/kmd/adapter_owner.h",
                 "driver/kmd/test/adapter_owner_test.c"],
     "allowed_writes": ["docs/research/strata/nagi-adapter-owner-coverage-review.md"]},
]


def generate_task(branch):
    generated = load(GENERATED_QUEUE)
    known = {task["id"] for path in (GENERATED_QUEUE, INBOX_QUEUE, XBOX_QUEUE, task_queue_path()) for task in load(path)["tasks"]}
    for template in GENERATED:
        if (template["branch"] == branch and template["id"] not in known
                and generated_sources_available(template)
                and (not worker_profile_active() or template.get("area") in APPROVED_AREAS)
                and (not APPROVED_TYPES or infer_task_type(template.get("area")) in APPROVED_TYPES)):
            task = dict(template, status="pending", origin="generated", publish=False,
                        verify=[["python", "tools/quality/doclint.py", "--files", *template["allowed_writes"]]])
            generated["tasks"].append(task)
            save(GENERATED_QUEUE, generated)
            return task
    return None


def generated_sources_available(template):
    for source in template.get("sources", []):
        if source.startswith("https://"):
            continue
        try:
            path = worker.confined(source)
        except ValueError:
            return False
        if (not path.is_file() or path.suffix.lower() not in worker.SOURCE_SUFFIXES
                or path.stat().st_size > 100_000):
            return False
    return True


def task_retry_is_due(task, now):
    retry_at = task.get("retry_at", 0)
    return (not isinstance(retry_at, bool) and isinstance(retry_at, (int, float))
            and retry_at <= now)


def task_is_ready(task, branch, now, tasks_by_id):
    dependencies = task.get("depends_on", [])
    if (task.get("branch") != branch or task.get("status") not in ("pending", "retry_scheduled")
            or not task_retry_is_due(task, now)
            or (worker_profile_active() and task.get("area") not in APPROVED_AREAS)
            or (APPROVED_TYPES and task.get("task_type", infer_task_type(task.get("area")))
                not in APPROVED_TYPES)):
        return False
    if not isinstance(dependencies, list) or not all(isinstance(task_id, str) for task_id in dependencies):
        return False
    return all((dependency := tasks_by_id.get(task_id)) is not None
               and dependency.get("status") == "done" for task_id in dependencies)


def task_path(relative, root, *, writable=False):
    if not isinstance(relative, str) or not relative:
        return None
    try:
        path = (root / relative).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if not path.is_relative_to(root):
        return None
    repo_relative = path.relative_to(root)
    public_manifest = relative == "tools/firmware/cyan_skillfish2.json" and not writable
    public_tool_source = (repo_relative.as_posix().startswith("tools/firmware/")
                          and path.suffix.lower() == ".py" and not writable)
    if (set(part.lower() for part in repo_relative.parts).intersection(worker.FORBIDDEN_PARTS)
            and not public_manifest and not public_tool_source):
        return None
    if (path.name.lower().startswith((".env", "credential", "secret"))
            or path.suffix.lower() in {".pem", ".key", ".pfx", ".p12"}):
        return None
    if writable and (path.suffix.lower() not in worker.TEXT_SUFFIXES
                     or (path.exists() and path.stat().st_size > 1_000_000)):
        return None
    return path


def replenish_backlog(branch, floor=20):
    """Queue only reviewed, source-scoped objectives until the useful backlog floor."""
    if not OBJECTIVES.exists():
        return 0
    queue = load(task_queue_path())
    templates = json.loads(OBJECTIVES.read_text(encoding="utf-8"))["tasks"]
    other_queues = [INBOX_QUEUE, GENERATED_QUEUE, XBOX_QUEUE]
    known_tasks = queue["tasks"] + [t for path in other_queues for t in load(path)["tasks"]]
    now = time.time()
    tasks_by_id = {task.get("id"): task for task in known_tasks if task.get("id")}
    ready = sum(task_is_ready(task, branch, now, tasks_by_id) for task in known_tasks)
    known = {t["id"] for t in known_tasks}
    known_objectives = {task_key(t) for t in known_tasks if isinstance(t.get("objective"), str)}
    root = ROOT.resolve()
    reserved_outputs = set()
    for existing in known_tasks:
        for target in existing.get("allowed_writes", []):
            path = task_path(target, root, writable=True)
            if path is not None:
                reserved_outputs.add(str(path).casefold())
    added = 0
    for template in templates:
        if ready >= floor: break
        if template.get("enabled", True) is False: continue
        objective_key = task_key(template)
        if template["id"] in known or objective_key in known_objectives: continue
        if branch != "agent/strata-v2":
            task_type = infer_task_type(template.get("area"))
            if (TASK_BRANCHES.get(task_type) != branch
                    or (template.get("branch") and template["branch"] != branch)
                    or template.get("area") not in APPROVED_AREAS
                    or (APPROVED_TYPES and task_type not in APPROVED_TYPES)):
                continue
        sources = template.get("sources")
        source_paths = [task_path(source, root) for source in sources] if isinstance(sources, list) else []
        if not source_paths or any(path is None or not path.is_file() for path in source_paths):
            continue
        outputs = template.get("allowed_writes")
        if not isinstance(outputs, list) or not outputs:
            continue
        output_paths = [task_path(target, root, writable=True) for target in outputs]
        output_keys = [str(path).casefold() for path in output_paths if path is not None]
        if (len(output_keys) != len(outputs) or len(set(output_keys)) != len(output_keys)
                or any(path.exists() for path in output_paths if path is not None)
                or reserved_outputs.intersection(output_keys)):
            continue
        task = dict(template, branch=branch, status="pending")
        task.setdefault("task_type", infer_task_type(task.get("area")))
        task.setdefault("publish", False)
        task.setdefault("verify", [["python","tools/quality/doclint.py","--files",*task["allowed_writes"]]])
        if not task_is_ready(task, branch, now, tasks_by_id):
            continue
        queue["tasks"].append(task)
        known_tasks.append(task)
        tasks_by_id[task["id"]] = task
        known.add(task["id"])
        known_objectives.add(objective_key)
        reserved_outputs.update(output_keys)
        ready += 1
        added += 1
    if added: save(task_queue_path(), queue)
    return added


def generate_followup_reviews(branch, floor=5):
    """Review generation is deliberately disabled; reviews are human-gated work."""
    return 0


def configured_backlog_floor():
    """Keep a useful ready-task buffer for each scoped worker."""
    raw = os.getenv("STRATA_BACKLOG_FLOOR", "20")
    try:
        floor = int(raw)
    except (TypeError, ValueError) as error:
        raise ValueError("STRATA_BACKLOG_FLOOR must be an integer from 1 to 100") from error
    if not 1 <= floor <= 100:
        raise ValueError("STRATA_BACKLOG_FLOOR must be an integer from 1 to 100")
    return floor


def next_task(branch):
    now = time.time()
    paths = (INBOX_QUEUE, GENERATED_QUEUE, XBOX_QUEUE, task_queue_path())
    all_tasks = [task for path in paths for task in load(path)["tasks"]]
    tasks_by_id = {task.get("id"): task for task in all_tasks if task.get("id")}
    scoped = [(path, task) for path in paths for task in load(path)["tasks"]
              if task.get("branch") == branch
              and (not worker_profile_active() or task.get("area") in APPROVED_AREAS)
              and (not APPROVED_TYPES or task.get("task_type", infer_task_type(task.get("area")))
                   in APPROVED_TYPES)]
    # Running entries are recoverable leases; only immediately runnable work
    # contributes to the ready count and may start a new attempt.
    running = next(((path, task) for path, task in scoped if task.get("status") == "running"
                    and task_retry_is_due(task, now)), None)
    if running:
        return running
    candidates = [(path, task) for path, task in scoped
                  if task_is_ready(task, branch, now, tasks_by_id)]
    if not candidates:
        return None, None
    rotation = load(AREA_ROTATION)
    areas = list(dict.fromkeys(task.get("area", "GENERAL") for _, task in candidates))
    last = rotation.get("last_area")
    start = (areas.index(last) + 1) % len(areas) if last in areas else 0
    selected_area = areas[start]
    selected = next(item for item in candidates if item[1].get("area", "GENERAL") == selected_area)
    save(AREA_ROTATION, {"schema_version": 1, "last_area": selected_area, "updated_utc": utc_now()})
    return selected


def update_failure(path, task, stalled=False, reason=None):
    queue = load(path)
    current = next(item for item in queue["tasks"] if item["id"] == task["id"])
    # The worker persists retry/quarantine state itself. Preserve that decision.
    if current.get("status") in ("retry_scheduled", "quarantined"):
        return
    error = current.get("error", reason or ("stalled worker" if stalled else "worker failed before checkpoint"))
    checkpoint = json.loads(worker.CHECKPOINT.read_text(encoding="utf-8")) if worker.CHECKPOINT.exists() else {}
    if checkpoint.get("task") == task["id"]:
        current["output_tokens_total"] = max(int(current.get("output_tokens_total", 0)),
                                              int(checkpoint.get("output_tokens_total", 0)))
        current["input_tokens_total"] = max(int(current.get("input_tokens_total", 0)),
                                             int(checkpoint.get("input_tokens_total", 0)))
        current["tool_call_counts"] = checkpoint.get("tool_call_counts", current.get("tool_call_counts", {}))
    retriable = stalled or any(word in error.lower() for word in ("worker failed before checkpoint", "urlerror", "timed out", "connection", "http 5"))
    attempts = current.get("attempts", 0) + 1
    current["attempts"] = attempts
    if retriable and attempts <= 3:
        current["status"] = "pending"
        current["retry_at"] = time.time() + min(90 * 2 ** (attempts - 1), 300)
    elif "tool round limit" in error.lower() or "context" in error.lower():
        children = current.get("split_tasks", [])
        if not children and len(current.get("sources", [])) > 1 and len(current.get("allowed_writes", [])) == 1:
            output = Path(current["allowed_writes"][0])
            if output.suffix == ".md":
                for index, source in enumerate(current["sources"], 1):
                    part = str(output.with_name(f"{output.stem}-part{index}.md")).replace("\\", "/")
                    children.append({"id": f"{current['id']}-P{index}", "area": current.get("area"),
                                     "objective": f"Inspect only {source}. Record a short source-derived note. Do not read binary firmware or infer boot compatibility.",
                                     "allowed_writes": [part], "sources": [source],
                                     "verify": [["python", "tools/quality/doclint.py", "--files", part]]})
        current["status"] = "split" if children else "blocked"
        for child in children:
            if child["id"] not in {item["id"] for item in queue["tasks"]}:
                queue["tasks"].append(dict(child, branch=current["branch"], status="pending", publish=False, origin="split"))
    else:
        current["status"] = "blocked"
        current["error"] = error[:500]
    save(path, queue)


def task_timeout_reached(started, now, timeout_seconds):
    return now - started >= timeout_seconds


def task_log_path(task):
    task_id = task.get("id") if isinstance(task, dict) else None
    if not isinstance(task_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task_id):
        raise ValueError("task ID is invalid for a worker log path")
    return LOG_DIR / f"{task_id}.log"


def task_command(path, task_id):
    return [sys.executable, str(CODE_ROOT / "tools/strata_supervisor.py"), "--once",
            "--queue", str(path), "--task-id", task_id]


def run_task(path, task, stall_seconds=None, tick=None):
    limits = worker.task_limits(task)
    execution_timeout = limits["max_execution_seconds"]
    progress_timeout = limits["max_progress_stall_seconds"] if stall_seconds is None else stall_seconds
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with task_log_path(task).open("ab") as worker_log:
        return _run_task_process(path, task, execution_timeout, progress_timeout, worker_log, tick)


def _run_task_process(path, task, execution_timeout, progress_timeout, worker_log, tick):
    command = task_command(path, task["id"])
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    process = subprocess.Popen(command, cwd=ROOT, creationflags=flags,
                               stdout=worker_log, stderr=subprocess.STDOUT)
    start = time.time()
    while process.poll() is None:
        if tick:
            tick(task)
        if STOP.exists() or STOPPING:
            process.terminate()
            process.wait(timeout=10)
            return "stopped"
        elapsed = time.time() - start
        if task_timeout_reached(start, time.time(), execution_timeout):
            process.kill()
            process.wait(timeout=10)
            prior = json.loads(worker.CHECKPOINT.read_text(encoding="utf-8")) if worker.CHECKPOINT.exists() else {}
            output_tokens_total = prior.get("output_tokens_total", task.get("output_tokens_total", 0)) if prior.get("task") == task["id"] else task.get("output_tokens_total", 0)
            input_tokens_total = prior.get("input_tokens_total", task.get("input_tokens_total", 0)) if prior.get("task") == task["id"] else task.get("input_tokens_total", 0)
            tool_call_counts = prior.get("tool_call_counts", task.get("tool_call_counts", {})) if prior.get("task") == task["id"] else task.get("tool_call_counts", {})
            worker.atomic_json(worker.CHECKPOINT, {"task": task["id"], "status": "worker_timeout",
                                                   "elapsed_seconds": round(elapsed, 1),
                                                   "input_tokens_total": input_tokens_total,
                                                   "output_tokens_total": output_tokens_total,
                                                   "tool_call_counts": tool_call_counts})
            update_failure(path, task, stalled=True, reason="TASK_EXECUTION_TIMEOUT")
            return "timed_out"
        checkpoint = worker.CHECKPOINT
        last = checkpoint.stat().st_mtime if checkpoint.exists() else start
        if time.time() - max(last, start) > progress_timeout:
            process.kill()
            process.wait(timeout=10)
            prior = json.loads(worker.CHECKPOINT.read_text(encoding="utf-8")) if worker.CHECKPOINT.exists() else {}
            output_tokens_total = prior.get("output_tokens_total", task.get("output_tokens_total", 0)) if prior.get("task") == task["id"] else task.get("output_tokens_total", 0)
            input_tokens_total = prior.get("input_tokens_total", task.get("input_tokens_total", 0)) if prior.get("task") == task["id"] else task.get("input_tokens_total", 0)
            tool_call_counts = prior.get("tool_call_counts", task.get("tool_call_counts", {})) if prior.get("task") == task["id"] else task.get("tool_call_counts", {})
            worker.atomic_json(worker.CHECKPOINT, {"task": task["id"], "status": "progress_stalled",
                                                   "elapsed_seconds": round(elapsed, 1),
                                                   "input_tokens_total": input_tokens_total,
                                                   "output_tokens_total": output_tokens_total,
                                                   "tool_call_counts": tool_call_counts})
            update_failure(path, task, stalled=True)
            return "stalled"
        time.sleep(5)
    if process.returncode:
        update_failure(path, task)
    return "completed" if process.returncode == 0 else "failed"


def status_payload(branch, state, task):
    tasks_by_id = {}
    for path in (INBOX_QUEUE, XBOX_QUEUE, GENERATED_QUEUE, task_queue_path()):
        for item in load(path)["tasks"]:
            tasks_by_id[item["id"]] = item
    tasks = list(tasks_by_id.values())
    metrics = json.loads(worker.METRICS.read_text(encoding="utf-8")) if worker.METRICS.exists() else {}
    endurance = endurance_state()
    now = datetime.now(timezone.utc)
    started = datetime.strptime(endurance["started_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    recoveries = load(RECOVERIES).get("automatic_recoveries", 0)
    reviewed_ids = set(load(REVIEW_LOG).get("reviewed_task_ids", []))
    next_item = next((item["id"] for item in tasks if item.get("branch") == branch and item.get("status") in ("pending", "retry_scheduled") and item.get("retry_at", 0) <= time.time()), None)
    return {"utc": utc_now(), "state": state, "current_task_id": task.get("id") if task else None,
            "research_area": task.get("area") if task else None,
            "completed_count": sum(item.get("branch") == branch and item.get("status") == "done" for item in tasks),
            "failed_count": sum(item.get("branch") == branch and item.get("status") in ("blocked", "quarantined") for item in tasks),
            "tool_calls": metrics.get("tool_calls", 0), "input_tokens": metrics.get("input_tokens"),
            "output_tokens": metrics.get("output_tokens"),
            "last_successful_validation_utc": metrics.get("last_validation_utc"),
            "uptime_seconds": int((now - started).total_seconds()),
            "endurance_target_seconds": endurance["target_seconds"],
            "actual_work_seconds": endurance["work_seconds"],
            "idle_seconds": endurance["idle_seconds"],
            "idle_reason": endurance.get("idle_reason"),
            "automatic_recoveries": recoveries,
            "pending_reviews": sum(item.get("branch") == branch and item.get("status") == "done" and item["id"] not in reviewed_ids for item in tasks),
            "published_commits": int(git("rev-list", "--count", f"--since={endurance['started_utc']}", "HEAD") or 0),
            "last_successful_commit": git("rev-parse", "HEAD"), "next_task_id": next_item,
            "work_branch": branch}


def heartbeat(repo, branch, state, task):
    payload = status_payload(branch, state, task)
    encoded = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    md = ("# Strata status\n\n" + "\n".join(f"- {key.replace('_', ' ')}: `{value}`" for key, value in payload.items()) + "\n")
    worker_id = os.getenv("STRATA_WORKER_ID")
    status_file = os.getenv("STRATA_STATUS_FILE", STATUS_FILE)
    status_md_file = os.getenv("STRATA_STATUS_MD_FILE", STATUS_MD_FILE)
    status_branch = os.getenv("STRATA_STATUS_BRANCH", STATUS_BRANCH)
    expected_status = {"ps5": "STRATA_PS5_STATUS.json", "xbox": "STRATA_XBOX_STATUS.json",
                       "nagi": "STRATA_NAGI_STATUS.json", "coordinator": "STRATA_V3_STATUS.json"}
    if worker_id and (status_file != expected_status.get(worker_id) or status_file == "AGENT_STATUS.json"):
        raise RuntimeError("worker status file is not isolated")
    put_content(repo, status_branch, status_file, encoded, "agent: update worker status")
    if status_md_file:
        put_content(repo, status_branch, status_md_file, md, "agent: update worker status summary")
    return payload


def acquire_lock():
    file = LOCK.open("a+b")
    file.write(b"0")
    file.flush()
    file.seek(0)
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return file


def signal_stop(_signum, _frame):
    global STOPPING
    STOPPING = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default="gottmoz/amdgpu-wddm")
    parser.add_argument("--poll-seconds", type=int, default=60)
    parser.add_argument("--heartbeat-seconds", type=int, default=300)
    parser.add_argument("--stall-seconds", type=int)
    parser.add_argument("--once", action="store_true", help="one poll and at most one task")
    parser.add_argument("--bootstrap-only", action="store_true", help="create inbox and publish an idle heartbeat")
    args = parser.parse_args()
    lock = acquire_lock()
    signal.signal(signal.SIGTERM, signal_stop)
    signal.signal(signal.SIGINT, signal_stop)
    branch = git("branch", "--show-current")
    configured_branch = os.getenv("STRATA_WORKER_BRANCH")
    if configured_branch:
        if branch != configured_branch or branch == "main":
            raise RuntimeError("run the worker in its exact configured branch")
    elif branch not in ("research/xbox-firmware", "research/ps5-firmware", "agent/strata-v2"):
        raise RuntimeError("run the coordinator in an approved research or agent branch")
    for name in (STATUS_BRANCH, INBOX_BRANCH):
        ensure_branch(args.repo, name)
    if args.bootstrap_only:
        import_inbox(args.repo, branch)
        heartbeat(args.repo, branch, "idle", None)
        lock.close()
        return 0
    last_heartbeat = 0
    endurance_state()
    state = "idle"
    task = None
    try:
        while not (STOP.exists() or STOPPING):
            task = None
            try:
                import_inbox(args.repo, branch)
                generate_task(branch)
                generate_followup_reviews(branch)
                replenish_backlog(branch, floor=configured_backlog_floor())
                path, task = next_task(branch)
                state = "working" if task else "idle"
                if time.time() - last_heartbeat >= args.heartbeat_seconds:
                    heartbeat(args.repo, branch, state, task)
                    last_heartbeat = time.time()
                if task:
                    def tick(active):
                        nonlocal last_heartbeat
                        if time.time() - last_heartbeat >= args.heartbeat_seconds:
                            heartbeat(args.repo, branch, "working", active)
                            last_heartbeat = time.time()
                    work_started = time.monotonic()
                    result = run_task(path, task, args.stall_seconds, tick=tick)
                    add_duration("work_seconds", time.monotonic() - work_started)
                    endurance = endurance_state()
                    endurance["worker_runs"] = endurance.get("worker_runs", 0) + 1
                    save(ENDURANCE, endurance)
                    state = "idle"
                    heartbeat(args.repo, branch, state, None)
                    last_heartbeat = time.time()
            except Exception as error:
                state = "error"
                (RUNTIME / "STRATA_DAEMON_ERROR.txt").write_text(f"{utc_now()} {type(error).__name__}: {error}\n", encoding="utf-8")
                try:
                    heartbeat(args.repo, branch, state, task)
                except Exception:
                    pass
            if args.once:
                break
            if task and state != "error":
                continue
            idle_started = time.monotonic()
            for _ in range(max(1, args.poll_seconds)):
                if STOP.exists() or STOPPING:
                    break
                time.sleep(1)
            idle_elapsed = time.monotonic() - idle_started
            add_duration("idle_seconds", idle_elapsed, "no eligible ready task (queue empty or waiting for retry)")
        if not args.once:
            heartbeat(args.repo, branch, "idle", None)
    finally:
        lock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
