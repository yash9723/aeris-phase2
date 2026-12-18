# M4 · Role-based access and feed protection (R4): owner Bhavya

**What it does:** makes sure only the right people can see feeds or change data, and that every critical action leaves a trace.

**Files:** `src/auth.py`, `src/audit.py`, rate limits in `lite_server.py`, admin audit view.

**How it works:**
- **Roles:** operator, supervisor, field_staff, admin. Each route declares its allowed roles with `Depends(require_role(...))`, and a wrong role gets 403.
- **Passwords:** bcrypt hashes in SQLite, replacing Phase 1's unsalted SHA-256. Secrets live only in `.env`, which git ignores.
- **Input:** pydantic models validate all input. A global error handler means bad input returns 4xx and never crashes the server.
- **Rate limits:** slowapi on login and the main APIs returns 429 when exceeded.
- **Audit log:** append-only rows of user, role, time, action and target, readable only by admin.

**Done when (checked at MC-3):** 4 roles with 403; validation and 429; hashed passwords, no secrets in responses or logs; admin-visible audit.

**Proof:** `tests/test_rbac_matrix.py` builds the test cases from the real route table, so every route × role pair is tested.

**Be ready to explain:** why bcrypt and not SHA-256; authentication vs authorisation; why the RBAC test is generated rather than hand-written.

Reviewed by owner: [ ]
