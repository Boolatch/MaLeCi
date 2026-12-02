# Secure Instant Messaging Application
## Project Status and Development Handover

**Current Stage:** Week 2 – Networking and Communication Handling  
**Project Status:** In Development  
**Reference Document:** Secure IM App Development Roadmap

## 1. Project Overview

The Secure Instant Messaging (Secure IM) application is a Python-based messaging application designed to establish secure peer-to-peer communication between authenticated users.

The Server will be responsible for authentication, user discovery, and conversation coordination, while Clients will establish direct, secure connections with one another for exchanging messages.

The project is currently in its foundational development stage, focusing on establishing reliable network communication before implementing authentication and cryptographic mechanisms.

## 2. Current Project Structure

```text
secure_im/
├── client/
│   ├── __init__.py
│   └── client.py
├── server/
│   ├── __init__.py
│   └── server.py
├── common/
│   ├── __init__.py
│   └── protocol.py
└── README.md
```

| File | Description |
|---|---|
| `client.py` | Handles Client connections, user input, and incoming messages. |
| `server.py` | Manages Client connections and processes incoming requests. |
| `protocol.py` | Provides shared functions for sending and receiving structured messages. |
| `README.md` | Contains project setup and execution instructions. |

## 3. Implemented Features

### Week 1 – Project Foundation

- Established the initial project structure.
- Implemented basic TCP socket communication between the Server and Client.
- Implemented multi-client support through Server-side threading.
- Established a shared JSON-based communication protocol.
- Implemented length-prefixed message framing to ensure complete messages are received over TCP.
- Implemented basic request and response handling using ping, pong, and echo messages.

### Week 2 – Networking and Communication Handling

- Implemented a dedicated Client-side receiving thread.
- Enabled independent sending and receiving of messages.
- Improved Server-side management of active Client connections.
- Implemented thread synchronization using `threading.Lock()`.
- Implemented shared shutdown signals using `threading.Event()`.
- Introduced explicit disconnect requests and goodbye responses.
- Improved socket cleanup and connection termination.
- Improved handling of connection failures and unexpected disconnections.
- Implemented Server shutdown logic that attempts to close all active Client connections.

## 4. Current Application Capabilities

The current build allows multiple Clients to connect to a central Server simultaneously. Each Client can send messages to the Server and receive responses independently of user input.

The Server maintains a collection of active Client sockets and assigns individual handler threads to process their requests.

### Supported Message Types

| Message Type | Direction | Purpose |
|---|---|---|
| `welcome` | Server → Client | Confirms an established connection. |
| `ping` | Client → Server | Tests communication. |
| `pong` | Server → Client | Responds to a ping request. |
| `echo` | Server → Client | Returns an unrecognized message. |
| `disconnect` | Client → Server | Requests connection termination. |
| `goodbye` | Server → Client | Acknowledges a disconnect request. |

These message types are primarily intended for testing the networking foundation and will be expanded as development progresses.

## 5. Features Yet to Be Implemented

The following development stages correspond to the Secure IM App Development Roadmap.

| Week | Development Stage | Status |
|---|---|---|
| 1 | Project foundation and architecture | Implemented |
| 2 | Networking and communication handling | Implemented |
| 3 | Authentication and control channel | Next |
| 4 | User discovery and conversation coordination | Pending |
| 5 | Direct Client-to-Client communication | Pending |
| 6 | Cryptographic session establishment | Pending |
| 7 | Secure message exchange | Pending |
| 8 | Session termination and endpoint migration | Pending |
| 9 | Integration, security testing, and demonstration | Pending |

## 6. Next Development Stage – Week 3

The next development stage will focus on implementing user authentication and establishing the Server's role as the central authentication authority.

### Planned Tasks

- Establish a user identity and credential management mechanism.
- Implement Client authentication requests.
- Implement Server-side credential verification.
- Introduce authentication-related message types.
- Maintain authenticated Client session states.
- Restrict protected Server operations to authenticated Clients.
- Establish the secure control channel according to the project requirements.
- Test successful and unsuccessful authentication attempts.
- Ensure authenticated session information is cleaned up upon disconnection.

The existing networking architecture should be retained and extended to support these functionalities.

## 7. Running the Current Build

Ensure Python is installed and open a terminal in the project's root directory.

**Start the Server:**

```bash
python -m server.server
```

**Start a Client in a separate terminal:**

```bash
python -m client.client
```

Additional Clients can be launched by executing the same Client command in separate terminals.

The current configuration uses:

- Host: `127.0.0.1`
- Port: `65432`
- Transport protocol: TCP
- Message format: Length-prefixed JSON

No external Python libraries are required for the current build.

## 8. Testing and Verification

The following tests should be performed before introducing Week 3 functionality.

- [ ] Server starts successfully.
- [ ] Client connects successfully.
- [ ] Multiple Clients connect simultaneously.
- [ ] Clients receive responses independently of user input.
- [ ] Ping and pong messages are exchanged correctly.
- [ ] Client disconnect requests are processed.
- [ ] Unexpected Client disconnections are handled.
- [ ] Server shutdown closes active connections.
- [ ] Connection errors do not crash the entire Server.

## 9. Current Limitations and Known Issues

- User authentication has not yet been implemented.
- Network communication is not yet encrypted.
- Clients cannot communicate directly with one another.
- User discovery and conversation requests are not yet supported.
- Cryptographic key exchange and session management are not yet implemented.
- The application currently operates through a command-line interface.
- The default network configuration only supports local-machine testing.
- The Client does not guarantee receipt of the goodbye response before closing its socket.
- The Client's blocking keyboard input may delay program termination after detecting a Server disconnection.

The current build should be considered a networking prototype rather than a fully functional secure messaging application.

## 10. Development Handover Notes

Future development should build upon the existing Server, Client, and shared protocol modules rather than replacing the established networking architecture unnecessarily.

New functionality should be implemented incrementally, tested independently, and integrated with the existing codebase.

Team members should refer to the **Secure IM App Development Roadmap** for the overall development timeline, architectural direction, and subsequent implementation stages.

This document should be updated at the completion of each development week to reflect newly implemented features, outstanding tasks, and known issues.
