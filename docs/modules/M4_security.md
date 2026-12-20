# M4 · Role-based access and feed protection (R4): owner HWA26-FGDS

**What it does:** makes sure only the right people can see feeds or change data, and that every critical action leaves a trace.

**Files:** `src/auth.py` (users, roles, `POLICY` table, rate limiter), `src/audit.py`, the request gate in `lite_server.py`, admin audit view.

**How it works:**
- **Roles:** operator, supervisor, field_staff, admin, plus a read-only viewer. One table, `src/auth.POLICY`, lists the roles allowed on each route; a middleware checks every request against it, denies anything not listed, and a wrong role gets 403.
- **Passwords:** bcrypt hashes in SQLite, replacing Phase 1's unsalted SHA-256. Secrets live only in `.env`, which git ignores.
- **Input:** pydantic models validate all input. A global error handler means bad input returns 4xx and never crashes the server.
- **Rate limits:** a fixed-window limiter in `src/auth.py` returns 429: 5 sign-ins a minute per client, plus limits on the main APIs.
- **Audit log:** append-only rows of user, role, time, action and target, readable only by admin.

**Done when (checked at MC-3):** 4 roles with 403 (a fifth, read-only viewer was added on 19 Dec); validation and 429; hashed passwords, no secrets in responses or logs; admin-visible audit.

**Proof:** `tests/test_rbac_matrix.py` builds the test cases from the real route table, so every route × role pair is tested.

**Be ready to explain:** why bcrypt and not SHA-256; authentication vs authorisation; why the RBAC test is generated rather than hand-written.

Reviewed by owner: [ ]
