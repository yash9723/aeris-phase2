"""R4 authentication and role-based access.

* Users live in SQLite with bcrypt password hashes (replaces Phase-1 unsalted SHA-256).
* Four roles: operator, supervisor, field_staff, admin.
* One policy table (POLICY) says which roles may call which route. The HTTP middleware
  enforces it and tests/test_rbac_matrix.py is generated from it, so a route without a
  policy entry is denied by default and fails the test.
* Session token = HMAC(username:role:expiry:password-fingerprint); changing a password
  invalidates old sessions.
"""
import hashlib
import hmac
import ipaddress
import re
import sqlite3
import threading
import time

import bcrypt

from src.db import connect

ROLES = ("operator", "supervisor", "field_staff", "admin", "viewer")
STAFF = ("operator", "supervisor", "admin")          # control-room roles
WATCH = STAFF + ("viewer",)                         # + read-only viewer: dashboard and live video, nothing else
ANY = ROLES                                          # any logged-in user
PUBLIC = "public"
INTERNAL = "internal"                                # vision worker / media server only

# (methods, path regex, allowed roles | PUBLIC | INTERNAL). First match wins.
POLICY = [
    ({"GET", "POST"}, r"/login", PUBLIC),
    ({"GET", "POST"}, r"/logout", PUBLIC),
    ({"GET"}, r"/health", PUBLIC),
    ({"GET"}, r"/get_mode", PUBLIC),
    ({"GET"}, r"/api/auth/check", PUBLIC),
    ({"GET"}, r"/(static|field)(/.*)?", PUBLIC),          # JS/CSS/PWA shell; data comes from APIs
    ({"GET"}, r"/(manifest\.webmanifest|sw\.js|favicon\.ico)", PUBLIC),
    ({"POST"}, r"/cameras/update_stats", INTERNAL),
    ({"POST"}, r"/cameras/state", INTERNAL),
    ({"POST"}, r"/api/vision/(update|frame/[\w-]+)", INTERNAL),

    # live video: control room only (R4.3 "video feeds are protected")
    ({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}, r"/(hls|webrtc|stream)/.*", WATCH),
    ({"GET"}, r"/abr/.*", WATCH),
    # nginx auth_request target for /hls/ and /webrtc/ (deployment/nginx.conf). Kept outside /api/ so
    # the 240/min API limit never answers 429 to a video segment. 2xx here = same roles as the video rows.
    ({"GET"}, r"/auth/video", WATCH),
    ({"GET"}, r"/(Videos|recordings)/.*", ("supervisor", "admin")),
    ({"GET"}, r"/api/feeds(/[\w-]+/(mjpeg|frame\.jpg))?", WATCH),

    # dashboard + read APIs
    ({"GET"}, r"/", WATCH),
    ({"GET"}, r"/ops", STAFF),
    ({"GET"}, r"/cameras", WATCH),
    ({"GET"}, r"/forecast/history\.csv", WATCH),
    ({"GET"}, r"/api/notifications", STAFF),
    ({"POST"}, r"/api/stream-events", WATCH),
    ({"GET"}, r"/api/smoke_test", ("admin",)),
    ({"GET"}, r"/commercial", STAFF),

    # R3 workflow
    ({"GET"}, r"/api/alerts", STAFF),
    ({"POST"}, r"/api/alerts/[\w-]+/ack", ("operator", "supervisor")),
    ({"POST"}, r"/api/alerts/[\w-]+/resolve", ("supervisor",)),
    ({"POST"}, r"/api/alerts/[\w-]+/dispatch", ("supervisor",)),
    ({"GET"}, r"/api/field-staff", ("supervisor",)),
    ({"GET"}, r"/api/report(\.pdf|\.csv)?", ("supervisor", "admin")),
    ({"GET"}, r"/api/tasks/mine", ("field_staff",)),
    ({"POST"}, r"/api/tasks/[\w-]+/(delivered|done)", ("field_staff",)),
    ({"GET"}, r"/api/zones", STAFF),
    ({"GET"}, r"/ws", ANY),

    # admin
    ({"GET"}, r"/admin(/.*)?", ("admin",)),
    ({"GET"}, r"/api/audit", ("admin",)),
    ({"GET", "POST"}, r"/api/users", ("admin",)),
    ({"GET"}, r"/api/proof", ("admin",)),
    ({"GET", "POST"}, r"/api/(cameras|mission-control|drone-analytics|recordings|stream-diagnostics)(/.*)?", ("admin",)),
    ({"GET", "POST"}, r"/api/notifications/clear", ("admin",)),
    ({"POST"}, r"/cameras/[\w-]+/(start|stop)", ("admin",)),
    ({"POST"}, r"/set_mode", ("admin",)),
]
_COMPILED = [(m, re.compile(p + r"\Z"), r) for m, p, r in POLICY]


def rule_for(method, path):
    for methods, rx, roles in _COMPILED:
        if method in methods and rx.match(path):
            return roles
    return None  # deny by default


def client_ip(peer, forwarded, trusted):
    """Real client address. X-Real-IP is believed only when the TCP peer is a trusted proxy (nginx),
    otherwise any caller could rotate the header to dodge the login limiter."""
    return forwarded if forwarded and peer in trusted else peer


def is_internal_caller(client_host, worker_token, expected_token):
    if expected_token and worker_token and hmac.compare_digest(worker_token, expected_token):
        return True
    try:
        ip = ipaddress.ip_address(client_host or "")
    except ValueError:
        return False
    if ip.is_loopback:  # same-host worker / MediaMTX hooks
        return True
    # Under docker, browser traffic via a published port also arrives from 172.16/12, so the
    # bridge is trusted only when no WORKER_TOKEN is configured (dev). With a token set it is required.
    return not expected_token and ip in ipaddress.ip_network("172.16.0.0/12")


def decide(method, path, user, client_host="", worker_token="", expected_token=""):
    """Returns 'allow', 'login' (401) or 'forbid' (403)."""
    roles = rule_for(method, path)
    if roles == PUBLIC:
        return "allow"
    if roles == INTERNAL:
        return "allow" if is_internal_caller(client_host, worker_token, expected_token) else "forbid"
    if user is None:
        return "login"
    if roles is None or user["role"] not in roles:
        return "forbid"
    return "allow"


class RateLimiter:
    """R4.2 fixed-window limiter -> HTTP 429. Rules: (methods, path regex, max requests, window seconds).

    ponytail: in-process counters; move to Redis if the server ever runs as several workers.
    """
    RULES = [
        ({"POST"}, re.compile(r"/login\Z"), 5, 60),            # brute-force guard
        ({"POST"}, re.compile(r"/api/(alerts|tasks|users)/?.*"), 60, 60),
        ({"GET", "POST"}, re.compile(r"/api/(?!vision/|feeds/).*"), 240, 60),
    ]

    def __init__(self, clock=time.time):
        self.clock, self.hits, self.lock = clock, {}, threading.Lock()

    def check(self, method, path, key):
        """Returns seconds to wait (int > 0) if limited, else 0."""
        now = self.clock()
        for i, (methods, rx, limit, window) in enumerate(self.RULES):
            if method in methods and rx.match(path):
                slot = (i, key, int(now // window))
                with self.lock:
                    n = self.hits.get(slot, 0) + 1
                    self.hits[slot] = n
                    if len(self.hits) > 50_000:  # drop old windows
                        cur = int(now // 60)
                        self.hits = {k: v for k, v in self.hits.items() if k[2] >= cur - 1}
                return int(window - now % window) + 1 if n > limit else 0
        return 0


class UserStore:
    def __init__(self, db_path, secret):
        if len(secret or "") < 32:
            raise RuntimeError("SECRET_KEY must be at least 32 characters (set it in .env)")
        self.secret = secret.encode()
        self.db = connect(db_path)
        self.db.execute("CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, role TEXT NOT NULL, "
                        "pw_hash BLOB NOT NULL, display_name TEXT, created_at REAL)")
        self.lock = threading.Lock()

    def create(self, username, password, role, display_name=""):
        if role not in ROLES:
            raise ValueError(f"unknown role {role}")
        if not re.fullmatch(r"[a-z0-9_.-]{3,32}", username or ""):
            raise ValueError("username: 3-32 chars, a-z 0-9 _ . -")
        if len(password or "") < 8:
            raise ValueError("password must be at least 8 characters")
        h = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12))
        try:  # plain INSERT: "create" must never overwrite an existing account's password or role
            with self.lock, self.db:
                self.db.execute("INSERT INTO users VALUES(?,?,?,?,?)",
                                (username, role, h, display_name or username, time.time()))
        except sqlite3.IntegrityError:
            raise ValueError("username already exists") from None

    def verify(self, username, password):
        with self.lock:
            row = self.db.execute("SELECT * FROM users WHERE username=?", (username or "",)).fetchone()
        # always spend a bcrypt check so a wrong username is not faster than a wrong password
        h = row["pw_hash"] if row else _DUMMY_HASH
        if h.startswith(SHA256_TAG):  # account configured with a SHA-256 hex digest (same format as CCTV_MONITOR)
            ok = hmac.compare_digest(hashlib.sha256((password or "").encode()).hexdigest().encode(), h[len(SHA256_TAG):])
        else:
            ok = bcrypt.checkpw((password or "").encode()[:72], h)
        return {"username": row["username"], "role": row["role"], "display_name": row["display_name"]} if ok and row else None

    def ensure_env_accounts(self, env):
        """The same two logins as CCTV_MONITOR, from the same variables: ADMIN_USERNAME / ADMIN_PASSWORD (or
        ADMIN_PASSWORD_HASH, a SHA-256 hex digest) and VIEWER_*. The environment wins on every start; an account
        with no password set is not created. Secrets live in .env, never in the repo."""
        made = []
        for prefix, role in (("ADMIN", "admin"), ("VIEWER", "viewer")):
            user = (env.get(f"{prefix}_USERNAME") or prefix.lower()).strip()
            password, digest = env.get(f"{prefix}_PASSWORD") or "", (env.get(f"{prefix}_PASSWORD_HASH") or "").strip().lower()
            if password:
                h = bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt(rounds=12))
            elif digest:
                h = SHA256_TAG + digest.encode()
            else:
                continue
            with self.lock, self.db:
                self.db.execute("INSERT INTO users VALUES(?,?,?,?,?) ON CONFLICT(username) DO UPDATE SET "
                                "role=excluded.role, pw_hash=excluded.pw_hash", (user, role, h, user, time.time()))
            made.append(user)
        return made

    def list(self, role=None):
        q, a = "SELECT username, role, display_name FROM users", ()
        if role:
            q, a = q + " WHERE role=?", (role,)
        with self.lock:
            return [dict(r) for r in self.db.execute(q + " ORDER BY username", a)]

    def seed(self, password, users):
        """Create fictional demo users if the table is empty. users: [(username, role, display)]"""
        with self.lock:
            if self.db.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
                return False
        for u, r, d in users:
            self.create(u, password, r, d)
        return True

    # ----- sessions -----
    def _fingerprint(self, username):
        with self.lock:
            row = self.db.execute("SELECT pw_hash FROM users WHERE username=?", (username,)).fetchone()
        return hashlib.sha256(row["pw_hash"]).hexdigest()[:16] if row else None

    def issue(self, user, ttl=8 * 3600):
        exp = int(time.time()) + ttl
        payload = f"{user['username']}:{user['role']}:{exp}"
        sig = hmac.new(self.secret, f"{payload}:{self._fingerprint(user['username'])}".encode(), hashlib.sha256).hexdigest()
        return f"{payload}:{sig}"

    def check(self, token):
        try:
            username, role, exp, sig = (token or "").split(":")
            if int(exp) < time.time() or role not in ROLES:
                return None
        except ValueError:
            return None
        fp = self._fingerprint(username)
        if fp is None:
            return None
        good = hmac.new(self.secret, f"{username}:{role}:{exp}:{fp}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        with self.lock:
            row = self.db.execute("SELECT role, display_name FROM users WHERE username=?", (username,)).fetchone()
        if row is None or row["role"] != role:
            return None
        return {"username": username, "role": role, "display_name": row["display_name"]}


SHA256_TAG = b"sha256$"
_DUMMY_HASH = bcrypt.hashpw(b"timing-equaliser", bcrypt.gensalt(rounds=12))

DEMO_USERS = [  # fictional people only (hackathon rule: no real personal data)
    ("operator1", "operator", "Operator Ravi"),
    ("supervisor1", "supervisor", "Supervisor Lakshmi"),
    ("field1", "field_staff", "Field Volunteer Arjun"),
    ("field2", "field_staff", "Field Volunteer Sita"),
    ("admin1", "admin", "Admin Kiran"),
]
