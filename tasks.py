"""Background work, like Claude: every AI request runs in its own background thread inside the app's
server, so it keeps going when you switch pages, refresh, or close the tab. Pages only *show*
the progress; they never stop it (except the Stop button).

A task streams its text into `task.text` while it runs. When it ends, an optional `on_done(task)`
saves the result (for example, a chat reply into the chat file) before the task is marked done."""
import threading
import time
import traceback

import anthropic

import core
import storage

_TASKS = {}           # key -> Task (lives as long as the app's server process)
_LOCK = threading.Lock()
NOTIFY_AFTER_SECONDS = 25  # Mac pop-up when a task this long finishes


class Task:
    def __init__(self, key: str, title: str, kind: str, meta: dict):
        self.key, self.title, self.kind, self.meta = key, title, kind, meta or {}
        self.status = "running"          # running | done | stopped | error
        self.text = ""                   # reply so far (streams in)
        self.tool = ""                   # what it's doing right now
        self.steps = []                  # tools used, in order
        self.error, self.error_is_key = "", False
        self.started, self.finished = time.time(), None
        self.started_stamp = storage.now()
        self._stop = threading.Event()

    @property
    def running(self) -> bool:
        return self.status == "running"

    @property
    def result(self) -> str:
        return self.text.strip()

    def stop(self):
        self._stop.set()

    @property
    def stopping(self) -> bool:
        return self._stop.is_set() and self.running


def error_text(e: Exception, web: bool = False):
    """(friendly message, is_key_problem)"""
    if isinstance(e, (core.MissingKeyError, anthropic.AuthenticationError)):
        return ("🔑 Your Claude API key isn't working (it may have expired). Open ⚙️ Settings and paste a new key.",
                True)
    if isinstance(e, anthropic.RateLimitError):
        return "Claude is busy right now (rate limit). Wait a minute and try again.", False
    if isinstance(e, anthropic.BadRequestError) and "credit balance" in str(e).lower():
        return "💳 Your Claude credit balance is too low. Add credit at platform.claude.com (Billing).", False
    if web and isinstance(e, (anthropic.BadRequestError, anthropic.PermissionDeniedError)):
        return ("Web search didn't work. It may need to be turned on for your account in Claude Console "
                f"(platform.claude.com, Settings, Privacy). Details: {e}"), False
    if isinstance(e, anthropic.APIConnectionError):
        return "Couldn't reach Claude. Check your internet connection and try again.", False
    return f"Something went wrong: {e}", False


def get(key: str):
    return _TASKS.get(key)


def running() -> list:
    return [t for t in _TASKS.values() if t.running]


def recent(seconds: int = 600) -> list:
    now = time.time()
    return sorted([t for t in _TASKS.values() if t.running or (t.finished and now - t.finished < seconds)],
                  key=lambda t: t.started, reverse=True)


def clear(key: str):
    with _LOCK:
        t = _TASKS.get(key)
        if t and not t.running:
            _TASKS.pop(key, None)


def start(key: str, title: str, prompt, *, history=None, web: bool = False, extra_system: str = "",
          max_searches: int = 5, on_done=None, kind: str = "task", meta: dict = None) -> Task:
    """Starts a background AI task (or returns the one already running under this key)."""
    with _LOCK:
        t = _TASKS.get(key)
        if t and t.running:
            return t
        t = Task(key, title, kind, meta)
        _TASKS[key] = t
    threading.Thread(target=_run, args=(t, prompt, list(history or []), web, extra_system, max_searches, on_done),
                     daemon=True, name=f"task:{key}").start()
    return t


def _run(t: Task, prompt, history, web, extra_system, max_searches, on_done):
    final = "done"
    try:
        client = core.get_client()
        gen = core.stream_turn(client, history, prompt, web=web, extra_system=extra_system,
                               max_searches=max_searches)
        try:
            for kind, value in gen:
                if t._stop.is_set():
                    final = "stopped"
                    break
                if kind == "tool":
                    t.tool = core.tool_label(value)
                    t.steps.append(t.tool)
                else:
                    t.text += value
                    t.tool = ""
        finally:
            gen.close()
        if final == "stopped" and t.text:
            t.text += "\n\n_(Stopped)_"
        if on_done:
            try:
                on_done(t)
            except Exception:
                print(f"[task {t.key}] saving the result failed:\n{traceback.format_exc()}", flush=True)
    except Exception as e:  # noqa: BLE001 - every error is shown to the user
        final = "error"
        t.error, t.error_is_key = error_text(e, web)
        if not isinstance(e, anthropic.APIError):
            print(f"[task {t.key}] error:\n{traceback.format_exc()}", flush=True)
    t.tool = ""
    t.finished = time.time()
    t.status = final
    if final == "done" and t.finished - t.started >= NOTIFY_AFTER_SECONDS and storage.settings().get("notifications"):
        try:
            from scheduler import notify
            notify("Manu Agent", f"✅ Done: {t.title}")
        except Exception:
            pass
