"""Where the assistant keeps what it remembers. Hosted when configured, local otherwise, so /ask never breaks.

| What                         | Hosted (free tier)                        | Fallback                         | Survives a Render redeploy? |
|------------------------------|-------------------------------------------|----------------------------------|-----------------------------|
| Model answer cache           | Upstash Redis (UPSTASH_REDIS_REST_URL/TOKEN) | files in app/llm_cache/        | hosted: yes; fallback: no   |
| Conversation + episodic memory | Supabase Postgres (SUPABASE_URL/KEY), table assistant_memory | SQLite file app/memory.db (not the claims DB) | hosted: yes; fallback: no |

The claims database is never written: memory lives in its own table or its own file.
Both hosted clients use plain HTTPS (urllib), so they add no dependencies.
"""
import json
import os
import sqlite3
import threading
import time
import urllib.parse
import urllib.request

from config import HERE

TIMEOUT = 4  # seconds: a slow memory service must not hold up an answer


def _http(method, url, headers, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


# ---------------------------------------------------------------- key-value cache

class Cache:
    """get/set JSON values. Upstash Redis REST when configured, else one file per key."""

    def __init__(self):
        self.url = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
        self.token = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")
        self.dir = os.environ.get("LLM_CACHE_DIR", os.path.join(HERE, "llm_cache"))
        self.backend = "upstash-redis" if self.url and self.token else "local-files"

    def get(self, key):
        if self.backend == "upstash-redis":
            try:
                out = _http("GET", f"{self.url}/get/{urllib.parse.quote(key)}", {"Authorization": f"Bearer {self.token}"})
                return json.loads(out["result"]) if out and out.get("result") else None
            except Exception as e:
                print(f"cache get failed, using local files: {type(e).__name__}")
        try:
            return json.load(open(self._path(key), encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _path(self, key):
        return os.path.join(self.dir, key.replace(":", "_") + ".json")  # ":" is not allowed in Windows file names

    def set(self, key, value, ttl=7 * 86400):
        if self.backend == "upstash-redis":
            try:
                _http("POST", f"{self.url}/set/{urllib.parse.quote(key)}?EX={ttl}", {"Authorization": f"Bearer {self.token}"}, value)
                return
            except Exception as e:
                print(f"cache set failed, using local files: {type(e).__name__}")
        try:
            os.makedirs(self.dir, exist_ok=True)
            json.dump(value, open(self._path(key), "w", encoding="utf-8"))
        except OSError:
            pass


# ---------------------------------------------------------------- memory of turns

SCHEMA_SQL = """create table if not exists assistant_memory (
  id bigserial primary key,
  user_id text not null,
  role text not null,
  conversation_id text,
  question text not null,
  answer text,            -- null when the answer held live data: it is re-fetched, never replayed
  claim_no text,
  kind text,              -- which tool answered: status, payable, documents, refusal ...
  volatile boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists assistant_memory_user on assistant_memory (user_id, role, created_at desc);
create index if not exists assistant_memory_conv on assistant_memory (conversation_id, user_id, created_at desc);
alter table assistant_memory enable row level security;  -- only the service key (server side) can read or write
"""


class Memory:
    """Turns stored per (user_id, role). Every read filters on both, so one user's memory never reaches another."""

    def __init__(self):
        self.url = os.environ.get("SUPABASE_URL", "").rstrip("/")
        self.key = os.environ.get("SUPABASE_SERVICE_KEY", "") or os.environ.get("SUPABASE_KEY", "")
        self.backend = "supabase" if self.url and self.key else "local-sqlite"
        self._lock = threading.Lock()
        self._db = None

    # local fallback
    def _local(self):
        if self._db is None:
            path = os.environ.get("MEMORY_DB", os.path.join(HERE, "memory.db"))
            self._db = sqlite3.connect(path, check_same_thread=False)
            self._db.row_factory = sqlite3.Row
            self._db.executescript(SCHEMA_SQL.replace("bigserial primary key", "integer primary key autoincrement")
                                   .replace("timestamptz not null default now()", "text not null default (datetime('now'))")
                                   .replace("boolean", "integer").split("alter table")[0])
        return self._db

    def _headers(self):
        return {"apikey": self.key, "Authorization": f"Bearer {self.key}", "Prefer": "return=minimal"}

    def add(self, user, conversation_id, question, answer, claim_no=None, kind=None, volatile=False):
        row = {"user_id": user["id"], "role": user["role"], "conversation_id": conversation_id, "question": question[:1000],
               "answer": None if volatile else (answer or "")[:2000], "claim_no": claim_no, "kind": kind, "volatile": bool(volatile)}
        if self.backend == "supabase":
            try:
                _http("POST", f"{self.url}/rest/v1/assistant_memory", self._headers(), row)
                return
            except Exception as e:
                detail = ""
                if hasattr(e, "code"):
                    try:
                        detail = f" {e.code}: {e.read().decode()[:200]}"
                    except Exception:
                        detail = f" {e.code}"
                print(f"memory write failed, using local SQLite: {type(e).__name__}{detail}")
        with self._lock:
            db = self._local()
            db.execute("insert into assistant_memory (user_id, role, conversation_id, question, answer, claim_no, kind, volatile) "
                       "values (?,?,?,?,?,?,?,?)", tuple(row.values()))
            db.commit()

    def recent(self, user, conversation_id=None, limit=5):
        """Most recent turns of this user in this role, newest first; only this conversation when one is given."""
        if self.backend == "supabase":
            try:
                q = {"user_id": f"eq.{user['id']}", "role": f"eq.{user['role']}", "order": "created_at.desc", "limit": str(limit),
                     "select": "conversation_id,question,answer,claim_no,kind,volatile,created_at"}
                if conversation_id:
                    q["conversation_id"] = f"eq.{conversation_id}"
                return _http("GET", f"{self.url}/rest/v1/assistant_memory?" + urllib.parse.urlencode(q),
                             {k: v for k, v in self._headers().items() if k != "Prefer"}) or []
            except Exception as e:
                print(f"memory read failed, using local SQLite: {type(e).__name__}")
        with self._lock:
            sql = ("select conversation_id, question, answer, claim_no, kind, volatile, created_at from assistant_memory "
                   "where user_id = ? and role = ?" + (" and conversation_id = ?" if conversation_id else "") +
                   " order by id desc limit ?")
            args = [user["id"], user["role"]] + ([conversation_id] if conversation_id else []) + [limit]
            return [dict(r) for r in self._local().execute(sql, args).fetchall()]


CACHE = Cache()
MEMORY = Memory()


def describe():
    return {"cache": CACHE.backend, "memory": MEMORY.backend, "checked_at": time.strftime("%Y-%m-%d %H:%M:%S")}
