"""Saves and loads all your data in the data/ folder (kept private by .gitignore).

The app and the background helper (scheduler.py) run at the same time, so every change to
your data happens inside `locked()`, which lets only one of them write at a time."""
import fcntl
import json
import os
import re
import threading
import uuid
from contextlib import contextmanager
from datetime import date, datetime
from functools import wraps
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATA_FILE = DATA_DIR / "tracker.json"
RESUME_FILE = DATA_DIR / "resume.txt"
HISTORY_FILE = DATA_DIR / "chat_history.json"          # old single chat (migrated into chats/)
TERMINAL_HISTORY_FILE = DATA_DIR / "terminal_history.json"
CHATS_DIR = DATA_DIR / "chats"
UPLOADS_DIR = DATA_DIR / "uploads"
DOCS_DIR = DATA_DIR / "documents"
LOCK_FILE = DATA_DIR / ".lock"
ENV_FILE = ROOT / ".env"

DEFAULT_SETTINGS = {
    "auto_email_sync": True,
    "model": "claude-sonnet-5-5",
    "key_expires": "2027-01-05",
    "needs_sponsorship": False,
    "job_alerts": True,
    "job_alert_time": "07:30",
    "job_location": "Dallas, TX",
    "notifications": True,
    "notify_time": "08:30",
}


def _default():
    return {"interests": [], "applications": [], "reminders": [], "memories": [], "wishlist": [],
            "job_leads": [], "job_leads_updated": "", "outreach": [], "contacts": [], "hiring": [],
            "hiring_updated": "", "processed_emails": [], "last_email_sync": "", "last_email_summary": "",
            "ats_history": [], "documents": [], "scheduler": {}, "settings": dict(DEFAULT_SETTINGS),
            "next_id": 1}


# ---------- Locking (app + background helper never overwrite each other) ----------

_thread_lock = threading.RLock()
_depth = 0
_fd = None


@contextmanager
def locked():
    global _depth, _fd
    with _thread_lock:
        if _depth == 0:
            DATA_DIR.mkdir(exist_ok=True)
            _fd = open(LOCK_FILE, "w")
            fcntl.flock(_fd, fcntl.LOCK_EX)
        _depth += 1
        try:
            yield
        finally:
            _depth -= 1
            if _depth == 0:
                fcntl.flock(_fd, fcntl.LOCK_UN)
                _fd.close()
                _fd = None


def atomic(func):
    """Decorator: run a function that changes data while holding the lock."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        with locked():
            return func(*args, **kwargs)
    return wrapper


# ---------- Main data file ----------

def load() -> dict:
    DATA_DIR.mkdir(exist_ok=True)
    data = _default()
    if DATA_FILE.exists():
        with open(DATA_FILE, encoding="utf-8") as f:
            data.update(json.load(f))
    for key, value in _default().items():
        data.setdefault(key, value)
    for key, value in DEFAULT_SETTINGS.items():
        data["settings"].setdefault(key, value)
    return data


def _safe_write(path: Path, obj) -> None:
    # Write to a temp file first, then swap it in, so a crash can't corrupt your data
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    tmp.replace(path)


def save(data: dict) -> None:
    with locked():
        _safe_write(DATA_FILE, data)


@atomic
def update_settings(**changes) -> dict:
    data = load()
    data["settings"].update(changes)
    save(data)
    return data["settings"]


def settings() -> dict:
    return load()["settings"]


def new_id(data: dict) -> int:
    i = data["next_id"]
    data["next_id"] += 1
    return i


def today() -> str:
    return date.today().isoformat()


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ---------- Chats (a list of conversations, like Claude) ----------

def _chat_path(chat_id: str) -> Path:
    return CHATS_DIR / f"{chat_id}.json"


def _migrate_old_history() -> None:
    if HISTORY_FILE.exists() and not any(CHATS_DIR.glob("*.json")):
        try:
            messages = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            messages = []
        if messages:
            chat = new_chat(title="Earlier chat")
            chat["messages"] = messages
            save_chat(chat)
        HISTORY_FILE.rename(HISTORY_FILE.with_suffix(".json.migrated"))


def list_chats(mode: str = "chat") -> list:
    """Newest first. Each item: {id, title, updated, mode}."""
    CHATS_DIR.mkdir(parents=True, exist_ok=True)
    _migrate_old_history()
    chats = []
    for p in CHATS_DIR.glob("*.json"):
        try:
            c = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if c.get("mode", "chat") == mode and c.get("messages"):
            chats.append({"id": c["id"], "title": c.get("title", "Chat"), "updated": c.get("updated", ""),
                          "mode": c.get("mode", "chat"), "meta": c.get("meta", {})})
    return sorted(chats, key=lambda c: c["updated"], reverse=True)


def new_chat(title: str = "New chat", mode: str = "chat", meta: dict = None) -> dict:
    return {"id": datetime.now().strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:6], "title": title,
            "mode": mode, "meta": meta or {}, "created": now(), "updated": now(), "messages": []}


def load_chat(chat_id: str):
    p = _chat_path(chat_id)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def save_chat(chat: dict) -> None:
    chat["updated"] = now()
    if chat.get("title") in ("New chat", "", None):
        first = next((m["content"] for m in chat["messages"] if m["role"] == "user"), "")
        if first:
            line = re.sub(r"\s+", " ", first).strip()
            chat["title"] = line[:45] + ("..." if len(line) > 45 else "")
    _safe_write(_chat_path(chat["id"]), chat)


def delete_chat(chat_id: str) -> None:
    p = _chat_path(chat_id)
    if p.exists():
        p.unlink()


# ---------- Terminal version's history ----------

def load_history() -> list:
    if not TERMINAL_HISTORY_FILE.exists():
        return []
    try:
        return json.loads(TERMINAL_HISTORY_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def save_history(history: list) -> None:
    _safe_write(TERMINAL_HISTORY_FILE, history)


def clear_history() -> None:
    if TERMINAL_HISTORY_FILE.exists():
        TERMINAL_HISTORY_FILE.unlink()


# ---------- The private .env file (API key, Gmail) ----------

def clean_key(raw: str) -> str:
    """Removes spaces/new lines, and keeps only the first key if it was pasted several times."""
    k = re.sub(r"\s+", "", raw or "")
    if k.count("sk-ant-") > 1:
        rest = k.split("sk-ant-", 1)[1]
        k = "sk-ant-" + rest.split("sk-ant-", 1)[0]
    return k


def write_env(set_values: dict, remove: tuple = ()) -> None:
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    drop = set(set_values) | set(remove)
    keep = [line for line in lines if line.split("=", 1)[0].strip() not in drop]
    keep += [f"{k}={v}" for k, v in set_values.items()]
    ENV_FILE.write_text("\n".join(keep) + "\n", encoding="utf-8")
    os.chmod(ENV_FILE, 0o600)
    os.environ.update(set_values)
    for k in remove:
        os.environ.pop(k, None)


# ---------- Where you left off (survives refresh, new tabs and restarts) ----------

UI_FILE = DATA_DIR / "ui_state.json"


def ui_get(key: str, default=None):
    try:
        return json.loads(UI_FILE.read_text(encoding="utf-8")).get(key, default)
    except (OSError, json.JSONDecodeError):
        return default


def ui_set(**values) -> None:
    with locked():
        try:
            state = json.loads(UI_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            state = {}
        state.update(values)
        _safe_write(UI_FILE, state)
