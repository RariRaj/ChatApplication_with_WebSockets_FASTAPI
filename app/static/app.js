// Application state
let accessToken = null;
let currentUser = null;
let currentRoom = null;
let socket = null;
let authenticated = false;
let expiryTimer = null;
let sessionVersion = 0;
// Message history state

let nextBeforeId = null;

let hasMoreHistory = false;

let loadingHistory = false;

let historyVersion = 0;

const historyLimit = 2;

const displayedMessageIds = new Set();
const loadOlderBtn = document.getElementById("loadOlderBtn");

loadOlderBtn.addEventListener("click", async function () {
    await loadMessageHistory(true);
});
let currentPage = 1;
const pageSize = 10;


// Shortcut for accessing HTML elements
function getElement(id) {
    return document.getElementById(id);
}


// Display authentication messages
function showAuthMessage(message, type = "error") {

    const element = getElement("authMessage");

    element.textContent = message;
    element.className = type;
}


// Display application notifications
function showNotice(message, type = "error") {

    const element = getElement("notice");

    element.textContent = message;
    element.className = type;
}


// Update WebSocket connection status
function updateStatus(text, className) {

    const element = getElement("connectionStatus");

    element.textContent = "● " + text;
    element.className = className;
}


// Enable or disable message sending
function enableMessaging(enabled) {

    getElement("messageInput").disabled = !enabled;
    getElement("sendBtn").disabled = !enabled;
}

function resetMessageHistory() {

    historyVersion++;

    nextBeforeId = null;

    hasMoreHistory = false;

    loadingHistory = false;

    displayedMessageIds.clear();

    getElement("historyControls").hidden = true;

    getElement("loadOlderBtn").disabled = false;

    getElement("loadOlderBtn").textContent =
        "Load older messages";
}

// Reusable function for backend HTTP requests
async function apiRequest(
    url,
    method = "GET",
    body = null,
    requiresAuth = true
) {

    const headers = {};

    const requestToken = accessToken;

    if (body !== null) {

        headers["Content-Type"] = "application/json";
    }

    if (requiresAuth) {

        if (!requestToken) {
            throw new Error("Please login first.");
        }

        headers["Authorization"] = `Bearer ${requestToken}`;
    }

    const response = await fetch(url, {

        method: method,

        headers: headers,

        body: body !== null
            ? JSON.stringify(body)
            : undefined
    });

    let data = null;

    if (response.status !== 204) {

        data = await response.json();
    }

    if (!response.ok) {

        if (
            response.status === 401 &&
            requiresAuth &&
            requestToken === accessToken
        ) {

            logout("Your session expired. Please login again.");
        }

        let errorMessage = "Request failed.";

        if (typeof data?.detail === "string") {

            errorMessage = data.detail;

        } else if (Array.isArray(data?.detail)) {

            errorMessage = data.detail
                .map(item => item.msg)
                .join(", ");
        }

        throw new Error(errorMessage);
    }

    return data;
}

// Switch between login and registration forms
function showAuthForm(mode) {

    const loginMode = mode === "login";

    getElement("loginForm").hidden = !loginMode;

    getElement("registerForm").hidden = loginMode;

    getElement("showLogin").classList.toggle(
        "active",
        loginMode
    );

    getElement("showRegister").classList.toggle(
        "active",
        !loginMode
    );

    showAuthMessage("");
}


getElement("showLogin").addEventListener("click", () => {

    showAuthForm("login");
});


getElement("showRegister").addEventListener("click", () => {

    showAuthForm("register");
});


// Register a new user
getElement("registerForm").addEventListener(
    "submit",
    async function(event) {

        event.preventDefault();

        const username = getElement("registerUsername").value.trim();

        const email = getElement("registerEmail").value.trim();

        const password = getElement("registerPassword").value;

        try {

            await apiRequest(
                "/auth/register",
                "POST",
                {
                    username: username,
                    email: email,
                    password: password
                },
                false
            );

            getElement("registerForm").reset();

            showAuthForm("login");

            getElement("loginEmail").value = email;

            showAuthMessage(
                "Registration successful. Please login.",
                "success"
            );

        } catch (error) {

            showAuthMessage(error.message);
        }
    }
);


// Login an existing user
getElement("loginForm").addEventListener(
    "submit",
    async function(event) {

        event.preventDefault();

        const email = getElement("loginEmail").value.trim();

        const password = getElement("loginPassword").value;

        const version = ++sessionVersion;

        try {

            const data = await apiRequest(
                "/auth/login",
                "POST",
                {
                    email: email,
                    password: password
                },
                false
            );

            if (version !== sessionVersion) return;

            accessToken = data.access_token;

            const profile = await apiRequest("/auth/me");

            if (version !== sessionVersion) return;

            currentUser = profile;

            getElement("currentUsername").textContent =
                currentUser.username;

            getElement("authSection").hidden = true;

            getElement("chatSection").hidden = false;

            getElement("loginForm").reset();

            showNotice("");

            currentPage = 1;

            clearTimeout(expiryTimer);

            expiryTimer = setTimeout(() => {

                logout(
                    "Your access token expired. Please login again."
                );

            }, data.expires_in * 1000);

            await loadRooms();

        } catch (error) {

            if (version !== sessionVersion) return;

            if (!currentUser) {

                accessToken = null;

                showAuthMessage(error.message);

            } else {

                showNotice(error.message);
            }
        }
    }
);

// Disconnect from current live chat
function disconnectSocket() {

    const oldSocket = socket;

    socket = null;

    authenticated = false;

    if (oldSocket) {

        if (
            oldSocket.readyState === WebSocket.OPEN ||
            oldSocket.readyState === WebSocket.CONNECTING
        ) {

            oldSocket.close();
        }
    }

    enableMessaging(false);

    getElement("disconnectBtn").disabled = true;

    updateStatus("Disconnected", "disconnected");

    getElement("historyControls").hidden = true;
}


// Logout and clear application state
function logout(message = "Logged out successfully.") {

    sessionVersion++;

    disconnectSocket();

    resetMessageHistory();

    clearTimeout(expiryTimer);

    accessToken = null;

    currentUser = null;

    currentRoom = null;

    getElement("messages").replaceChildren();

    getElement("roomsList").replaceChildren();

    getElement("membersPanel").replaceChildren();

    getElement("membersPanel").hidden = true;

    getElement("currentRoom").textContent = "Select a room";

    getElement("currentUsername").textContent = "";

    getElement("messageInput").value = "";

    getElement("membersBtn").disabled = true;

    getElement("leaveBtn").disabled = true;

    getElement("chatSection").hidden = true;

    getElement("authSection").hidden = false;

    getElement("createRoomForm").reset();

    showAuthForm("login");

    showAuthMessage(message);
}


getElement("logoutBtn").addEventListener(
    "click",
    () => logout()
);


getElement("disconnectBtn").addEventListener(
    "click",
    () => {

        disconnectSocket();

        showNotice(
            "Disconnected. Click Open to reconnect.",
            "success"
        );
    }
);

// Load rooms from the backend
async function loadRooms() {

    const version = sessionVersion;

    const requestedPage = currentPage;

    const data = await apiRequest(
        `/rooms?page=${currentPage}&page_size=${pageSize}`
    );

    if (
        version !== sessionVersion ||
        requestedPage !== currentPage
    ) {
        return;
    }

    const roomsList = getElement("roomsList");

    roomsList.replaceChildren();

    getElement("pageNumber").textContent =
        `Page ${data.page}`;

    getElement("previousPage").disabled =
        data.page <= 1;

    getElement("nextPage").disabled =
        data.page * data.page_size >= data.total;

    if (data.rooms.length === 0) {

        const message = document.createElement("p");

        message.textContent = "No rooms available.";

        roomsList.appendChild(message);

        return;
    }

    for (const room of data.rooms) {

        const card = document.createElement("div");

        card.className = "room-card";

        card.dataset.roomId = room.id;

        if (currentRoom?.id === room.id) {

            card.classList.add("selected");
        }

        const name = document.createElement("strong");

        name.textContent = room.name;

        const description = document.createElement("p");

        description.textContent =
            room.description || "No description";

        const buttons = document.createElement("div");

        buttons.className = "room-buttons";

        const openBtn = document.createElement("button");

        openBtn.textContent = "Open";

        openBtn.className = "primary";

        openBtn.addEventListener(
            "click",
            () => openRoom(room)
        );

        const joinBtn = document.createElement("button");

        joinBtn.textContent = "Join";

        joinBtn.addEventListener(
            "click",
            () => joinRoom(room)
        );

        buttons.append(openBtn, joinBtn);

        card.append(name, description, buttons);

        roomsList.appendChild(card);
    }
}


// Refresh available rooms
getElement("refreshRooms").addEventListener(
    "click",
    () => {

        loadRooms().catch(error => {

            showNotice(error.message);
        });
    }
);


// Previous page
getElement("previousPage").addEventListener(
    "click",
    () => {

        if (currentPage > 1) {

            currentPage--;

            loadRooms().catch(error => {

                showNotice(error.message);
            });
        }
    }
);


// Next page
getElement("nextPage").addEventListener(
    "click",
    () => {

        currentPage++;

        loadRooms().catch(error => {

            showNotice(error.message);
        });
    }
);

// Create a new room
getElement("createRoomForm").addEventListener(
    "submit",
    async function(event) {

        event.preventDefault();

        const name = getElement("roomName").value.trim();

        const description =
            getElement("roomDescription").value.trim();

        const version = sessionVersion;

        try {

            const room = await apiRequest(
                "/rooms",
                "POST",
                {
                    name: name,
                    description: description || null
                }
            );

            if (version !== sessionVersion) return;

            getElement("createRoomForm").reset();

            currentPage = 1;

            await loadRooms();

            if (version !== sessionVersion) return;

            openRoom(room);

        } catch (error) {

            showNotice(error.message);
        }
    }
);


// Join an existing room
async function joinRoom(room) {

    const version = sessionVersion;

    try {

        await apiRequest(
            `/rooms/${room.id}/join`,
            "POST"
        );

        if (version !== sessionVersion) return;

        openRoom(room);

    } catch (error) {

        showNotice(error.message);
    }
}

// Display a message safely inside the chat window
function addMessage(
    text,
    type,
    username = ""
) {

    const messages = getElement("messages");

    const message = document.createElement("div");

    message.classList.add("message", type);

    if (username) {

        const sender = document.createElement("span");

        sender.className = "sender";

        sender.textContent = username;

        message.appendChild(sender);
    }

    const content = document.createElement("span");

    content.textContent = text;

    message.appendChild(content);

    if (type !== "system") {

        const timestamp = document.createElement("span");

        timestamp.className = "timestamp";

        timestamp.textContent =
            new Date().toLocaleTimeString();

        message.appendChild(timestamp);
    }

    messages.appendChild(message);

    messages.scrollTop = messages.scrollHeight;
}

function createSavedMessageElement(data) {

    const isOwnMessage =
        data.user_id === currentUser.id;

    const message = document.createElement("div");

    message.classList.add(
        "message",
        isOwnMessage ? "sent" : "received"
    );

    message.dataset.messageId = data.id;

    const sender = document.createElement("span");

    sender.className = "sender";

    sender.textContent = isOwnMessage
        ? "You"
        : data.username;

    const content = document.createElement("span");

    content.textContent = data.content;

    const timestamp = document.createElement("span");

    timestamp.className = "message-time";

    const date = new Date(data.created_at);

    timestamp.textContent = date.toLocaleString();

    message.append(
        sender,
        content,
        timestamp
    );

    return message;
}

function displaySavedMessage(data) {

    if (!currentUser || !currentRoom) {

        return;
    }

    if (data.room_id !== currentRoom.id) {

        return;
    }

    if (displayedMessageIds.has(data.id)) {

        return;
    }

    const messages = getElement("messages");

    const element = createSavedMessageElement(data);

    const existingMessages =
        messages.querySelectorAll("[data-message-id]");

    let inserted = false;

    for (const existing of existingMessages) {

        const existingId = Number(
            existing.dataset.messageId
        );

        if (existingId > data.id) {

            messages.insertBefore(
                element,
                existing
            );

            inserted = true;

            break;
        }
    }

    if (!inserted) {

        messages.appendChild(element);
    }

    displayedMessageIds.add(data.id);
}

// Open an authenticated room connection
function openRoom(room) {

    if (!accessToken || !currentUser) {

        logout("Please login again.");

        return;
    }

    // Close the previous connection
    disconnectSocket();

    resetMessageHistory();

    currentRoom = room;

    getElement("currentRoom").textContent = room.name;

    getElement("messages").replaceChildren();

    getElement("membersPanel").hidden = true;

    getElement("membersPanel").replaceChildren();

    getElement("membersBtn").disabled = true;

    getElement("leaveBtn").disabled = true;

    getElement("messageInput").value = "";

    showNotice("");

    document.querySelectorAll(".room-card").forEach(card => {

        card.classList.toggle(
            "selected",
            Number(card.dataset.roomId) === room.id
        );
    });

    updateStatus("Connecting...", "connecting");

    enableMessaging(false);

    const protocol =
        window.location.protocol === "https:"
            ? "wss"
            : "ws";

    const url =
        `${protocol}://${window.location.host}/ws/rooms/${room.id}`;

    const connection = new WebSocket(url);

    socket = connection;

    getElement("disconnectBtn").disabled = false;


    // WebSocket transport established
    connection.onopen = function() {

        if (connection !== socket) return;

        updateStatus("Authenticating...", "connecting");

        // Send JWT as the first WebSocket message
        connection.send(

            JSON.stringify({

                type: "auth",

                token: accessToken
            })
        );
    };


    // Receive server events
    connection.onmessage = function(event) {

        if (connection !== socket) return;

        let data;

        try {

            data = JSON.parse(event.data);

        } catch {

            showNotice("Invalid server response.");

            return;
        }

        if (
            data.room_id !== undefined &&
            data.room_id !== room.id
        ) {
            return;
        }

        switch (data.type) {

            case "auth_success":

                authenticated = true;

                updateStatus("Connected", "connected");

                enableMessaging(true);

                getElement("membersBtn").disabled = false;

                getElement("leaveBtn").disabled =
                    currentUser.id === room.created_by;

                addMessage(
                    data.message,
                    "system"
                );

                // Load existing conversation history
                loadMessageHistory();

                getElement("messageInput").focus();

                break;


            case "message": {

                if (!authenticated) return;

                const messages = getElement("messages");

                const nearBottom =
                    messages.scrollHeight -
                    messages.scrollTop -
                    messages.clientHeight < 100;

                displaySavedMessage(data);

                if (
                    nearBottom ||
                    data.user_id === currentUser.id
                ) {

                    messages.scrollTop = messages.scrollHeight;
                }

                break;
            }


            case "system":

                addMessage(
                    data.message,
                    "system"
                );

                break;


            case "error":

                showNotice(
                    data.message || "Message validation failed."
                );

                console.warn(
                    "WebSocket error code:",
                    data.code
                );

                break;


            default:

                showNotice("Unknown server event.");
        }
    };


    // Handle disconnection
    connection.onclose = function(event) {

        if (connection !== socket) return;

        socket = null;

        authenticated = false;

        enableMessaging(false);

        getElement("disconnectBtn").disabled = true;

        getElement("membersBtn").disabled = true;

        getElement("leaveBtn").disabled = true;

        getElement("membersPanel").hidden = true;

        updateStatus("Disconnected", "disconnected");

        if (event.code === 4401) {

            logout("Invalid or expired token. Please login again.");

            return;
        }

        if (event.code === 4403) {

            showNotice(
                event.reason || "Room access denied."
            );

        } else if (event.code === 4404) {

            showNotice("Room not found.");

        } else if (event.code === 4408) {

            showNotice("Authentication timed out.");

        } else if (event.code === 4400) {

            showNotice("Invalid authentication message.");

        } else {

            showNotice(
                event.reason ||
                `Connection closed. Code: ${event.code}`
            );
        }
    };


    // Handle connection errors
    connection.onerror = function() {

        if (connection !== socket) return;

        showNotice("Unable to establish the WebSocket connection.");
    };
}

// Send a structured JSON chat message
getElement("messageForm").addEventListener(
    "submit",
    function(event) {

        event.preventDefault();

        const input = getElement("messageInput");

        const message = input.value.trim();

        if (!message) {

            showNotice("Message cannot be empty.");

            return;
        }

        if (Array.from(message).length > 2000) {

            showNotice(
                "Message exceeds 2000 characters."
            );

            return;
        }

        if (
            !socket ||
            socket.readyState !== WebSocket.OPEN ||
            !authenticated
        ) {

            showNotice(
                "You are not connected to a room."
            );

            return;
        }

        // Construct the outgoing event
        const payload = {

            type: "message",

            content: message
        };

        socket.send(
            JSON.stringify(payload)
        );

        // Wait for database-confirmed message from the server
        input.value = "";

        input.focus();

        showNotice("");
    }
);

async function loadMessageHistory(
    loadOlder = false
) {

    if (!currentRoom || !authenticated) {

        return;
    }

    if (loadingHistory) {

        return;
    }

    if (loadOlder && !hasMoreHistory) {

        return;
    }

    const roomId = currentRoom.id;

    const version = historyVersion;

    const activeSocket = socket;

    const messages = getElement("messages");

    const button = getElement("loadOlderBtn");

    loadingHistory = true;

    button.disabled = true;

    button.textContent = "Loading...";

    try {

        let url =
            `/rooms/${roomId}/messages?limit=${historyLimit}`;

        if (loadOlder && nextBeforeId !== null) {

            url += `&before_id=${nextBeforeId}`;
        }

        const data = await apiRequest(url);

        // Ignore outdated room responses
        if (
            version !== historyVersion ||
            activeSocket !== socket ||
            currentRoom?.id !== roomId ||
            !authenticated
        ) {
            return;
        }

        // Capture scroll state immediately before insertion
        const previousHeight = messages.scrollHeight;

        const previousScroll = messages.scrollTop;

        for (const message of data.messages) {

            displaySavedMessage(message);
        }

        hasMoreHistory = data.has_more;

        nextBeforeId = data.next_before_id;

        getElement("historyControls").hidden =
            !hasMoreHistory;

        if (loadOlder) {

            // Preserve the user's current reading position
            const addedHeight =
                messages.scrollHeight - previousHeight;

            messages.scrollTop =
                previousScroll + addedHeight;

        } else {

            // Start at the latest message
            messages.scrollTop = messages.scrollHeight;
        }

    } catch (error) {

        if (
            version === historyVersion &&
            activeSocket === socket
        ) {

            showNotice(
                `Unable to load history: ${error.message}`
            );

            if (!loadOlder) {

                showNotice(
                    "Unable to load history. Reopen the room to retry."
                );
            }
        }

    } finally {

        if (version === historyVersion) {

            loadingHistory = false;

            button.disabled = false;

            button.textContent = "Load older messages";
        }
    }
}

// Display room members
getElement("membersBtn").addEventListener(
    "click",
    async function() {

        if (!currentRoom) return;

        const panel = getElement("membersPanel");

        if (!panel.hidden) {

            panel.hidden = true;

            return;
        }

        const roomId = currentRoom.id;

        const version = sessionVersion;

        try {

            const members = await apiRequest(
                `/rooms/${roomId}/members`
            );

            if (
                version !== sessionVersion ||
                currentRoom?.id !== roomId ||
                !authenticated
            ) {
                return;
            }

            panel.replaceChildren();

            const heading = document.createElement("strong");

            heading.textContent =
                `Room members (${members.length})`;

            panel.appendChild(heading);

            const list = document.createElement("ul");

            for (const member of members) {

                const item = document.createElement("li");

                item.textContent = member.username;

                list.appendChild(item);
            }

            panel.appendChild(list);

            panel.hidden = false;

        } catch (error) {

            showNotice(error.message);
        }
    }
);

// Leave the selected room permanently
getElement("leaveBtn").addEventListener(
    "click",
    async function() {

        if (!currentRoom) return;

        const room = currentRoom;

        const version = sessionVersion;

        const confirmed = window.confirm(
            `Do you want to leave ${room.name}?`
        );

        if (!confirmed) return;

        try {

            const result = await apiRequest(
                `/rooms/${room.id}/leave`,
                "DELETE"
            );

            if (
                version !== sessionVersion ||
                currentRoom?.id !== room.id
            ) {
                return;
            }

            disconnectSocket();

            resetMessageHistory();

            currentRoom = null;

            getElement("currentRoom").textContent =
                "Select a room";

            getElement("messages").replaceChildren();

            getElement("membersPanel").hidden = true;

            getElement("membersBtn").disabled = true;

            getElement("leaveBtn").disabled = true;

            showNotice(result.message, "success");

            await loadRooms();

        } catch (error) {

            showNotice(error.message);
        }
    }
);

