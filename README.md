# English Learning API — server version

This version stores account data in one server-side SQLite database. Each registered account has its own profile fields and its own interests, attempts, observations, goals, and login sessions.

## Table structure

- `users`: registration data **and** profile fields (`display_name`, `native_language`, `english_level`, `learning_goal`, `study_frequency`). There is no separate `profile` table.
- `sessions`: hashed access-token records for logout and session revocation.
- `interests`, `attempts`, `observations`, `goals`: each row belongs to a user through `user_id`.

## Local start

From the `server_backend` folder:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env`, then replace `JWT_SECRET_KEY` with a random secret. Generate one with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Start the API:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open API docs at `http://127.0.0.1:8000/docs`.

## Hosting

Set these environment variables in the backend hosting dashboard:

```env
JWT_SECRET_KEY=<unique-random-secret>
ENGLISH_APP_DB_PATH=/data/english_app.db
CORS_ORIGINS=https://english.elcyan.online
ACCESS_TOKEN_EXPIRE_DAYS=7
```

Mount the provider's **persistent disk** at `/data`. The database is stored at `/data/english_app.db`. A folder inside a temporary container is not a persistent disk.

Run command (the hosting provider may supply its own `$PORT`):

```bash
uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
```

Deploy the `server_backend` folder as the backend project root, or adjust the start command if your repository layout differs.

## API changes

1. `POST /api/v1/auth/register` registers a user and returns `access_token`, `token_type`, and `user`. Profile fields can be sent during registration; if omitted, defaults are used.
2. `POST /api/v1/auth/login` returns a token.
3. Send `Authorization: Bearer <access_token>` on all account-specific API requests.
4. `GET /api/v1/profile` now returns fields directly from the authenticated `users` row.
5. `PATCH /api/v1/profile` updates fields in `users`. `POST /api/v1/profile` is temporarily retained for compatibility with an older frontend.
6. `POST /api/v1/auth/logout` revokes the current session.

Example frontend request header:

```javascript
headers: {
  Authorization: `Bearer ${accessToken}`,
  "Content-Type": "application/json"
}
```

## Existing database warning

Back up the current database before deploying this version. The startup migration can move a previous single-profile database to the only existing account. If old learning data has no `user_id` and multiple accounts already exist, startup deliberately stops rather than guessing who owns that data. For a completely new deployment, point `ENGLISH_APP_DB_PATH` to a new empty database file.

SQLite is suitable as a simple first server database on a single backend instance with a persistent disk. For multiple backend instances or heavier concurrent writes, plan a migration to PostgreSQL.
