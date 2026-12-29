# ChatSpace · Real-time chat with FastAPI

ChatSpace lets people create rooms, join conversations and catch up on missed messages. FastAPI handles login, membership and history over HTTP. A WebSocket carries live messages and presence notifications for one room at a time.

**Deployment scope** — Run one Uvicorn worker. The connection registry lives in process memory. SQLite preserves accounts, memberships and messages across restarts.

## Try it locally

Use Python 3.11. The commands below run in Windows PowerShell. If you already have a checkout, open its root and skip the clone step.

```powershell
git clone https://github.com/RariRaj/ChatApplication_with_WebSockets_FASTAPI.git
Set-Location ChatApplication_with_WebSockets_FASTAPI
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Generate a local signing key once. This command preserves an existing environment file.

```powershell
if (-not (Test-Path .env)) {
    python -c "from pathlib import Path; import secrets; Path('.env').write_text('SECRET_KEY=' + secrets.token_hex(32) + '\nACCESS_TOKEN_EXPIRE_MINUTES=30\n', encoding='utf-8')"
}
python -m uvicorn app.main:app --reload --ws-max-size 16384
```

Open [ChatSpace](http://127.0.0.1:8000/chat), [Swagger UI](http://127.0.0.1:8000/docs) or the [database check](http://127.0.0.1:8000/health/database). Startup creates missing tables in `chat.db`. Keep the database, signing key and JWTs private. The tracked `.env.example` documents the settings.

### Two-user walkthrough

1. In tab A, register and sign in. Create a room. Its creator becomes the first member.
2. In tab B, register a second account and sign in. Click **Join** for that room. Existing members use **Open**.
3. Send a message in each direction. Each saved message should appear once per tab.
4. Disconnect tab B, send another message from A, then reopen the room in B. The history should include the missed message.
5. Create a different room in A. Confirm that B cannot open it before joining.

The browser holds its token in memory. Refreshing the page requires another login. **Disconnect** ends a live chat. **Leave room** removes membership. Room creators cannot leave while they own a room.

For a terminal client, run `python client.py` from a second activated terminal. Sign in and select an existing membership. Type `exit` to disconnect.

## How a message travels

```mermaid
sequenceDiagram
    participant A as Sender
    participant F as FastAPI
    participant D as SQLite
    participant B as Room member
    A->>F: Send JSON message
    F->>F: Validate content and identity
    F->>D: Check membership and insert
    D-->>F: Commit succeeds
    F-->>A: Saved ID and timestamp
    F-->>B: Same saved event
```

The server derives identity from the JWT and room from the URL. It checks membership inside a short SQLite write transaction. If saving fails, the sender gets a private error. A successful commit confirms storage. Clients that miss live delivery can retrieve the message from history.

## HTTP API

For protected requests send `Authorization: Bearer <access_token>`. In Swagger UI, call `POST /auth/login`, copy only the returned token value and paste it into **Authorize**. The browser chat interface handles this automatically.

| Method | Path | Access and purpose |
|---|---|---|
| GET | `/`, `/health`, `/health/database` | App information, liveness and database check |
| GET | `/chat`, `/connections` | Browser UI and local active socket count |
| POST | `/auth/register` | Register with username, email and password |
| POST | `/auth/login` | Exchange email and password for a JWT |
| GET | `/auth/me` | Retrieve the signed-in user's profile |
| POST | `/rooms` | Create a room with a name and optional description |
| GET | `/rooms?page=1&page_size=10` | List discoverable rooms |
| GET | `/rooms/{room_id}` | Retrieve a room |
| POST | `/rooms/{room_id}/join` | Create membership |
| DELETE | `/rooms/{room_id}/leave` | Remove membership and close that user's room sockets |
| GET | `/rooms/{room_id}/members` | Members can see usernames and join times |
| GET | `/rooms/{room_id}/messages` | Members can read retained history, including earlier conversations |

All room APIs require an active authenticated account. Room discovery is open to registered users. Anyone with an active account can join a discoverable room.

### History pagination

Request `GET /rooms/1/messages?limit=20` for the latest page. Each page is arranged in ascending message ID order. If `has_more` is true, use the returned `next_before_id` as the next request's exclusive cursor, for example `GET /rooms/1/messages?before_id=81&limit=20`. The maximum page size is 100. The browser uses saved IDs to merge history and live events without displaying the same record twice.

## WebSocket protocol

Connect to `ws://127.0.0.1:8000/ws/rooms/1` for room 1. Replace the ID with a room you have joined. Within five seconds send this first JSON text frame.

```json
{"type":"auth","token":"<access_token>"}
```

Wait for `auth_success`. Send only the event type and content. The server validates trimmed text from 1 to 2,000 characters and rejects unexpected fields.

```json
{"type":"message","content":"Can we review the API together?"}
```

Example saved event received by the sender and eligible connected members

```json
{"type":"message","id":42,"room_id":1,"user_id":7,"username":"rari","content":"Can we review the API together?","created_at":"2026-12-28T10:00:00Z"}
```

Presence notifications use `system`. Recoverable validation failures use `error` with a code and message. They stay private to the submitting client.

| Close code | Meaning |
|---|---|
| 1003 | Unsupported binary data |
| 1011 | Server or delivery failure |
| 4400 | Malformed authentication message |
| 4401 | Invalid or expired token |
| 4403 | Inactive account or missing membership |
| 4404 | Unknown room |
| 4408 | Authentication timeout |

## Project layout

| Location | Responsibility |
|---|---|
| `app/main.py` | Lifespan, static files, health checks and router registration |
| `app/config.py`, `app/security.py`, `app/dependencies.py` | Settings, Argon2 password hashing, JWT verification and authenticated HTTP dependencies |
| `app/database.py`, `app/models.py` | Async SQLAlchemy, aiosqlite, tables and constraints |
| `app/schemas.py` | Pydantic HTTP and WebSocket schemas |
| `app/routers/`, `app/services/` | Endpoints, room access, validation and persistence |
| `app/connection_manager.py` | Per-room socket tracking and broadcasts |
| `app/static/` | HTML, CSS and JavaScript client |
| `tests/` | Pytest integration suite |

## Data model

```mermaid
erDiagram
    USERS ||--o{ ROOMS : creates
    USERS ||--o{ ROOM_MEMBERS : joins
    ROOMS ||--o{ ROOM_MEMBERS : contains
    USERS ||--o{ MESSAGES : sends
    ROOMS ||--o{ MESSAGES : stores
```

The composite membership key prevents duplicate joins. An index on `messages(room_id, id)` supports history pagination. Disconnecting keeps membership and saved messages intact. Startup creates missing tables. Use migrations for changes to existing columns.

## Tests

From the project root, activate the virtual environment. The integration suite uses FastAPI TestClient and temporary SQLite databases. It creates test users and tokens automatically. No Uvicorn process or manual Swagger login is needed.

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -v
python -m unittest -v test_websocket_validation
python test_models.py
python test_message_persistence.py
```

The 48 integration cases cover authentication, room operations, WebSocket behaviour and history. The three separate commands check message validation, database constraints and persistence. The browser walkthrough above checks the user interface separately.

## Troubleshooting

| Symptom | Check |
|---|---|
| Missing or short signing key | Verify the project-root `.env` contains a generated 64-character hex secret and restart Uvicorn. |
| Login succeeds but chat closes with 4403 | Verify the account is active and select **Join** first. |
| Old interface appears | Open `/chat` through FastAPI and refresh with Ctrl+Shift+R. |
| Browser connection rejected | Use localhost or 127.0.0.1 on port 8000, matching the configured development origins. |
| No integration tests collected | Confirm the checkout includes `tests/`, `pytest.ini` and `requirements-dev.txt`. |

## Scaling and limitations

This project targets local development. Multiple workers would each have a separate socket registry. For horizontal scaling, distribute room events and access revocations through a broker such as Redis, keep sockets local to each worker and use a shared database for recovery. SQLite serialises writes, and this implementation sends sequentially and checks permissions per recipient.

Before public deployment, review HTTPS/WSS, origin settings, rate limits, token revocation, monitoring and database migrations. Retrying a submission can create a second record. Reliable retries would require an idempotency key.


## Technical Learning Notes

A detailed overview of the technical concepts practised,
implemented and tested throughout this project.

[View Learning Notes](./LEARNING_NOTES.md)