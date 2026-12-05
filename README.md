# CS 457 — Heads-Up Texas Hold'em Showdown

**Author:** Peter Kenoian  
**Course:** CS 457 – Computer Networks (Colorado State University)  
**Repository:** https://github.com/pken891/CS457---Texas-Holdem-Showdown  
**Video Walkthrough:** https://youtu.be/zxcYVAyUeos

## Overview

**Heads-Up Texas Hold'em Showdown** is a 1v1 command-line multiplayer poker application built in Python using raw TCP stream sockets (`AF_INET`, `SOCK_STREAM`) and a custom **4-byte Big-Endian length-prefixed JSON protocol**[cite: 19, 22]. An authoritative multi-threaded server (`server.py`) enforces game state transitions, validates betting actions, masks private hole cards, and preserves active match state across abrupt mid-game client disconnects using a 60-second grace period and `STATE_RESUME` recovery[cite: 19, 22, 23].

The application is deployed and verified inside **Cisco Modeling Labs (CML)** across a 1-router, 3-subnet network (`PK-R1`, `Game-Server`, `PK-Client1`, `PK-Client2`) with DHCP, local DNS (`server.kenoian.edu`), NAT, and active WAN link impairments (75 ms one-way latency / ~150 ms RTT, 20 ms jitter, 10% packet loss).

---

## Video Walkthrough

* **Sprint 5 Video Walkthrough (1080p MP4):** `[INSERT STREAMABLE LINK OR ./sprint_5/sprint_5_video_walkthrough.mp4 HERE]`

---

## Requirements

* **Python 3.x** (standard library only — zero third-party packages required):
  * `socket`, `threading`, `struct`, `json`, `argparse`, `sys`, `time`
* **Network Environment (Optional for Local Testing):**
  * Local testing works on `localhost` (`127.0.0.1`).
  * Full routed deployment uses Cisco Modeling Labs (CML) with `sprint_4_topology.yaml` (3x Alpine Linux hosts + 1x Cisco IOSv router `PK-R1`).

---

## Network Topology (CML)

| Node | Role | Interface | IP Address / Subnet |
| :--- | :--- | :--- | :--- |
| **`PK-R1`** | Gateway, DHCP Server, DNS Server (`server.kenoian.edu`), NAT | `Gi0/1`, `Gi0/2`, `Gi0/3`, `Gi0/0` | `192.168.10.1/24`, `192.168.11.1/24`, `192.168.20.1/24`, External NAT |
| **`Game-Server`** | Authoritative Poker Server (`server.kenoian.edu`) | `eth0` | `192.168.20.100/24` (Static) |
| **`PK-Client1`** | Player Client Subnet A | `eth0` | `192.168.10.2/24` (DHCP) |
| **`PK-Client2`** | Player Client Subnet B | `eth0` | `192.168.11.2/24` (DHCP) |

---

## Setup & Execution Instructions

### 1. Start the Server (`Game-Server` or Local Terminal 1)
Bind the authoritative server to all interfaces (`0.0.0.0`) on port `8080`:

```bash
python3 code/server.py -p 8080
```

### 2. Connect Client 1 (`PK-Client1` or Local Terminal 2)
Connect using the DNS hostname configured on `PK-R1` (or `localhost` when testing locally):

```bash
# In CML:
python3 code/client.py -i server.kenoian.edu -p 8080 -u pk_1

# Locally:
python3 code/client.py -i localhost -p 8080 -u pk_1
```

### 3. Connect Client 2 (`PK-Client2` or Local Terminal 3)

```bash
# In CML:
python3 code/client.py -i server.kenoian.edu -p 8080 -u pk_2

# Locally:
python3 code/client.py -i localhost -p 8080 -u pk_2
```

### 4. Gameplay & Stateful Reconnect
* Valid betting commands during your turn: `fold`, `check`, `call`, `raise <amount>`
* **Stateful Disconnect Recovery:** If a client disconnects abruptly (e.g., `Ctrl+C` or network drop), the server holds the match state (`phase`, `pot_size`, `community_cards`, chip stacks, and `active_turn`) in memory for **60 seconds**. Relaunching `client.py` with the same `-u <username>` within the grace period re-attaches the socket and restores the match via `STATE_RESUME`.

---

## CLI Flags Reference

### Server (`code/server.py`)

| Flag | Required | Description |
| :--- | :---: | :--- |
| `-h`, `--help` | No | Displays usage instructions and exits. |
| `-p`, `--port` | **Yes** | TCP listening port (`1024–65535`). Server binds to `0.0.0.0`. |

### Client (`code/client.py`)

| Flag | Required | Description |
| :--- | :---: | :--- |
| `-h`, `--help` | No | Displays usage instructions and exits. |
| `-i`, `--hostname` | **Yes** | Server DNS hostname (e.g., `server.kenoian.edu` or `localhost`), resolved dynamically via `socket.gethostbyname()`. Exits gracefully on `socket.gaierror`. |
| `-p`, `--port` | **Yes** | Server TCP port (`1024–65535`). |
| `-u`, `--username` | No | Player alias/ID used for session identification and stateful reconnection (`STATE_RESUME`). |

---

## Repository Layout

```text
CS457---Texas-Holdem-Showdown/
├── .gitignore                         # Git ignore rules
├── README.md                          # Project overview, setup, CLI flags, and layout
├── sow_template.md                    # Sprint 0: Statement of Work & project scope
├── code/
│   ├── client.py                      # CLI poker client with DNS resolution & STATE_RESUME handling
│   └── server.py                      # Multi-threaded authoritative TCP server with stateful recovery
├── docs/
│   ├── ai_prompts.md                  # Sprint 1: Constrained AI prompting strategy documentation
│   ├── concurrency_design.md          # Sprint 2: Multi-threading, lock isolation & socket lifecycle
│   ├── fsm_specification.md           # Sprint 1: Mermaid Finite State Machine (FSM) specification
│   ├── protocol_blueprint.md          # Sprint 1: 4-byte length-prefixed JSON protocol blueprint
│   └── sequence_diagram.md            # Sprint 2: Mermaid sequence diagram for turns & broadcasts
├── Sprint 3 Execution Log/
│   └── Screenshot 2026-11-13 184052.png # Sprint 3: Local multi-turn gameplay execution log
├── Sprint 4/
│   ├── sprin_4_network_report.pdf     # Sprint 4: CML network verification report
│   ├── sprint_4_dns_lookup.pcap       # Sprint 4: Wireshark DNS resolution capture (UDP port 53)
│   └── sprint_4_topology.yaml         # Sprint 4: Exported CML 1-router, 3-subnet topology
└── Sprint 5/
    ├── sprint_5_degraded_network.pcap # Sprint 5: Wireshark capture under 75ms latency, 20ms jitter, 10% loss
    ├── sprint_5_report.pdf            # Sprint 5: Combined Impairment/Reconnect (Part A) & Architecture/Retrospective (Part B)
    └── sprint_5_topology.yaml         # Sprint 5: Updated CML topology export
```
