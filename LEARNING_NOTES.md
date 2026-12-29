# ChatSpace | Technical learning notes

I built a room-based chat application with FastAPI, WebSockets and SQLite. My main learning goal was to understand how two people can exchange messages live and how someone who goes offline can catch up later.

The most useful distinction I learned was between **identity**, **membership** and **connection**. One person can sign in, join a room once and open two tabs. That gives them one account, one membership and two live connections. Closing a tab changes only the connection count.

[Project setup and API reference](README.md) · [Integration tests](tests/)

## Concepts I practised

| Area | How I used it | Where to look |
| --- | --- | --- |
| Python and asynchronous programming | Used type hints, classes, exception handling and async/await to handle multiple clients while waiting for network and database operations. | [Connection manager](app/connection_manager.py) |
| FastAPI and ASGI | Ran FastAPI with Uvicorn, registered routers, served the browser client and used application lifespan for startup work. | [Application entry point](app/main.py) |
| REST API design | Used POST to create and join rooms, GET to retrieve data and DELETE to leave. Used path parameters for room IDs and query parameters for pagination. | [Routers](app/routers/) |
| Authentication | Hashed passwords with Argon2, verified credentials at login and issued signed JWT access tokens with an expiry time. | [Security](app/security.py) |
| Configuration | Loaded the signing key and token lifetime from environment settings. Kept local secrets out of version control. | [Configuration](app/config.py) |
| Dependency injection and authorization | Reused account checks across protected HTTP routes. Checked room membership before allowing access to chat and history. | [Dependencies](app/dependencies.py) and [services](app/services/) |
| Pydantic validation | Defined schemas for HTTP data and WebSocket events. Validated message type, trimmed text length and unexpected fields. | [Schemas](app/schemas.py) |
| WebSocket lifecycle | Handled authentication, room-specific broadcasts, presence events, private errors, close codes and disconnect cleanup. | [Routers](app/routers/) and [connection manager](app/connection_manager.py) |
| Relational modelling | Linked messages to their author and room with foreign keys. Modelled users and rooms as a many-to-many relationship using a membership table. | [Models](app/models.py) |
| Async SQLAlchemy and SQLite | Used an async engine, sessions and aiosqlite. Kept membership verification and message insertion together in a short write transaction. | [Database](app/database.py) and [services](app/services/) |
| Browser integration | Used HTML, CSS and JavaScript with Fetch for HTTP requests and the browser WebSocket API for live updates. Merged messages by saved ID. | [Browser client](app/static/) |
| Python client | Practised signing in, selecting a joined room and exchanging messages from a terminal. | [Terminal client](client.py) |
| Testing | Used pytest, FastAPI TestClient and temporary SQLite databases to exercise HTTP and WebSocket flows in isolation. | [Tests](tests/) |

## How one message travels

1. **Sign in.** The browser calls `POST /auth/login` and keeps the JWT in memory. In Swagger UI, I manually paste the token value into **Authorize** to test protected HTTP routes. The chat page handles this step automatically.
2. **Join the room.** The creator becomes the first member. A second user can discover the room through `GET /rooms` and join through `POST /rooms/{room_id}/join`.
3. **Open the socket.** The client connects to `/ws/rooms/{room_id}` and sends an authentication frame within five seconds. It waits for `auth_success` before sending chat messages.
4. **Validate the message.** The server accepts 1–2,000 characters after trimming whitespace. It derives the sender from the authenticated account and the room from the URL. A recoverable validation error goes only to the sender.
5. **Save and broadcast.** The server checks membership, writes the message and commits the transaction. It then broadcasts the saved record, including its ID and timestamp, to eligible connections in the room.
6. **Recover missed messages.** A returning user fetches history over HTTP. The browser merges history and live events by message ID.

### Example client frames

First, authenticate with a token obtained at login.

```json
{"type":"auth","token":"<access_token>"}
```

After authentication succeeds, send a message.

```json
{"type":"message","content":"Can we review the API together?"}
```

Keeping the sender ID out of this message prevents a client from selecting another user's identity. The server rejects unexpected fields.

## Design decisions I can explain

### Why use both HTTP and WebSockets?

Login, room management and history each have a clear request and response. A persistent WebSocket lets the server push a message or presence notification as soon as another user acts. An idle client can wait for updates without repeatedly requesting the latest messages.

### What survives a disconnect?

| Action | Live connections | Database state |
| --- | --- | --- |
| Close one tab | That socket is removed. Other tabs can stay connected. | Membership and messages remain. |
| Leave a room as a regular member | The user's sockets for that room close. | Membership is removed. Messages remain, and the user must rejoin to read history. |
| Restart the server | Clients must reconnect. | SQLite retains accounts, rooms, memberships and messages. |

A composite key on the user and room IDs prevents duplicate memberships. The connection manager tracks each socket separately so one user can have multiple tabs open.

### How does pagination work?

I used page numbers for the room list and an exclusive ID cursor for message history. For example, if the latest page displays IDs 14, 17 and 19, the next request can use `GET /rooms/1/messages?before_id=14&limit=3`. It retrieves older messages without repeating ID 14. A new message with ID 20 does not shift that boundary.

The index on `messages(room_id, id)` supports filtering by room and looking up older IDs. The client uses `has_more` and `next_before_id` to decide when and how to load another page.

### What does a saved message prove?

The saved ID confirms the database commit. A recipient could disconnect before receiving the broadcast. A read receipt would require a separate signal from the recipient.

I also learned that two kinds of duplicates need different solutions. If history and a live event contain the same ID, the browser can merge them. If a client retries a submission after losing the confirmation, the database may create a second ID. A future improvement would be to give each submission a stable request ID and enforce uniqueness on the server.

## How I checked the application

The integration suite at [commit 7f4a91e](https://github.com/RariRaj/ChatApplication_with_WebSockets_FASTAPI/commit/7f4a91e) covers authentication, rooms, WebSockets and message history. Temporary databases keep test records separate from local chat data.

From the repository root with the virtual environment active, run the integration suite and the separate validation, model and persistence checks.

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -v
python -m unittest -v test_websocket_validation
python test_models.py
python test_message_persistence.py
```

### Two-user review exercise

| Try this | Expected result |
| --- | --- |
| Alice creates a room. Bob tries to open its socket before joining. | Access is denied with close code 4403 for a valid, active non-member. |
| Bob joins and connects. Alice sends a message. | Alice sees Bob's presence event. Both users see the saved message once. |
| Bob sends whitespace-only content through a test client. | Bob gets a private error. Alice receives no invalid message. Bob can still send a valid message. |
| Bob disconnects. Alice sends another message. Bob reopens the room. | Bob can retrieve the missed message from history without joining again. |
| Bob leaves the room. | His room connections close and he loses history access until he rejoins. |

## Current limits and next steps

I built this version for **one Uvicorn worker**. Each process has its own connection manager. If Alice and Bob connect to different workers, Alice's worker can save a message while Bob's worker remains unaware of the live event. Sharing the database alone leaves that gap.

For a future multi-worker version, I would keep sockets local to each worker, distribute message and membership changes through a broker such as Redis, and use shared persistent storage for recovery. I would test two clients on separate workers, including what happens when one loses room access or the broker goes offline.
