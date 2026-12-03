# Sprint 0: Statement of Work (SOW) — Heads-Up Texas Hold'em Showdown

**Project Title:** Heads-Up Texas Hold'em Showdown (1v1 CLI Network Game)  
**Author:** Peter Kenoian  
**Course:** CS 457 – Computer Networks (Colorado State University)  
**Repository:** https://github.com/pken891/CS457---Texas-Holdem-Showdown  

---

## 1. Project Overview & Objective

The objective of this project is to design, implement, deploy, and stress-test a two-player (1v1) networked **Texas Hold'em Poker** command-line game built from scratch using Python 3 standard-library TCP sockets. The system follows an **authoritative client-server architecture** where a central game server manages deck/card state, enforces betting rules and turn order, masks private player hole cards, and synchronizes game state in real time across a routed enterprise-style network simulated in **Cisco Modeling Labs (CML)**.

---

## 2. Scope & Core Gameplay Mechanics

* **Game Format:** 1v1 Heads-Up Texas Hold'em played interactively in a terminal CLI.
* **Betting Rounds:** Full progression across `PRE_FLOP`, `FLOP` (3 community cards), `TURN` (4th card), `RIVER` (5th card), and `SHOWDOWN`.
* **Player Actions:** `FOLD`, `CHECK`, `CALL`, and `RAISE <amount>`.
* **Authoritative Enforcement:** The server maintains starting chip stacks, current round bets, total pot size, and active turn order. Out-of-turn moves, illegal checks when facing a raise, and bets exceeding a player's chip stack are rejected with structured `ERROR` responses without corrupting game state.
* **Resilience & Stateful Recovery:** Abrupt client disconnections (`ConnectionResetError`, `BrokenPipeError`, or TCP EOF) are caught without crashing the server, preserving active match state for a 60-second grace period so reconnecting clients resume seamlessly via `STATE_RESUME`.

---

## 3. Technical Architecture & Network Requirements

* **Language & Dependencies:** Python 3.x standard library only (`socket`, `threading`, `struct`, `json`, `argparse`, `sys`, `time`) for zero-dependency execution on minimal Alpine Linux hosts.
* **Transport & Framing:** Reliable TCP stream sockets (`AF_INET`, `SOCK_STREAM`) paired with a deterministic **4-byte unsigned Big-Endian (`!I`) length-prefixed UTF-8 JSON protocol** to eliminate TCP stream fragmentation and coalescing bugs.
* **Concurrency Model:** Multi-threaded server (`threading.Thread` per client socket) synchronized with a shared `threading.Lock` protecting all state mutations and synchronous client broadcasts.
* **Target CML Infrastructure:**
  * **Router (`PK-R1`):** Cisco IOSv router providing inter-subnet routing, DHCP pools for client subnets, NAT overload, and local DNS resolution mapping **`server.kenoian.edu` → `192.168.20.100`**.
  * **Server (`Game-Server`):** Alpine Linux node (`192.168.20.100/24`) listening on `0.0.0.0:8080`.
  * **Clients (`PK-Client1`, `PK-Client2`):** Two Alpine Linux nodes on separate routed subnets (`192.168.10.0/24` and `192.168.11.0/24`) connecting strictly via DNS hostname without hardcoded server IPs.

---

## 4. Sprint Milestones & Deliverables

| Sprint | Milestone | Key Deliverables |
| :---: | :--- | :--- |
| **Sprint 0** | Project Proposal & Scope | `sprint_0_sow.md` |
| **Sprint 1** | Application Protocol & FSM Design | `sprint_1_protocol.md`, `sprint_1_fsm.md`, `ai_prompts.md` |
| **Sprint 2** | Concurrency & Synchronization Design | `sprint_2_concurrency.md`, `sequence_diagram.md` |
| **Sprint 3** | Socket Coding & Local Implementation | `code/server.py`, `code/client.py`, local execution log |
| **Sprint 4** | CML Network Deployment & DNS Verification | `sprint_4_topology.yaml`, DNS/gameplay Wireshark traces |
| **Sprint 5** | Impairment Testing, Reconnect & Final Package | `sprint_5_report.pdf`, `sprint_5_degraded_network.pcap`, `sprint_5_video_walkthrough.mp4`, finalized `README.md` |

---

## 5. Out of Scope (Future Enhancements)

* Graphical User Interface (GUI) or web frontend (strictly CLI).
* Persistent SQL/NoSQL database storage across server restarts (state is held in memory).
* Multi-table matchmaking beyond a single 1v1 Heads-Up table.
