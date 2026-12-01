import argparse
import json
import socket
import struct
import sys
import threading

# Grace period (seconds) to hold game state when a player drops mid-game
RECONNECT_GRACE_SECONDS = 60

# Sprint 2 & Sprint 5 Concurrency & Shared FSM State
game_lock = threading.Lock()
game_started = False
game_over = False

# Maps player_id -> {"role": "P1"|"P2", "sock": socket|None,
#                    "hole_cards": [...], "status": "CONNECTED"|"TEMPORARILY_DISCONNECTED",
#                    "timer": threading.Timer|None}
sessions = {}
sock_to_player = {}  # Maps active client_sock -> player_id

game_state = {
    "msg_type": "STATE_UPDATE",
    "phase": "PRE_FLOP",
    "pot_size": 0,
    "community_cards": [],
    "p1_chips": 1000,
    "p2_chips": 1000,
    "p1_bet": 0,
    "p2_bet": 0,
    "current_bet": 0,
    "actions_this_round": 0,
    "active_turn": "P1",
}


def send_message(sock, message_dict):
    """Sprint 1 Protocol: Serialize JSON and prepend 4-byte length header."""
    payload_bytes = json.dumps(message_dict).encode("utf-8")
    header = struct.pack("!I", len(payload_bytes))
    sock.sendall(header + payload_bytes)


def recv_exact(sock, n_bytes):
    """Sprint 1 Protocol: Receive exactly n_bytes from the TCP stream."""
    buf = bytearray()
    while len(buf) < n_bytes:
        chunk = sock.recv(n_bytes - len(buf))
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


def broadcast_connected(message_dict):
    """Send a message to all currently connected client sockets. Caller holds game_lock."""
    for session in sessions.values():
        sock = session["sock"]
        if sock is not None and session["status"] == "CONNECTED":
            try:
                send_message(sock, message_dict)
            except (ConnectionResetError, BrokenPipeError, OSError):
                pass


def handle_grace_timeout(player_id):
    """Called if a disconnected player fails to reconnect within the grace period."""
    global game_over
    with game_lock:
        session = sessions.get(player_id)
        if not session or session["status"] != "TEMPORARILY_DISCONNECTED" or game_over:
            return

        game_over = True
        disconnected_role = session["role"]
        winner = "P2" if disconnected_role == "P1" else "P1"
        print(
            f"[FSM] Grace period ({RECONNECT_GRACE_SECONDS}s) expired for "
            f"{player_id} ({disconnected_role}). Declaring {winner} winner by forfeit."
        )
        broadcast_connected(
            {
                "msg_type": "GAME_OVER",
                "winner": winner,
                "reason": (
                    f"{disconnected_role} ({player_id}) failed to reconnect within "
                    f"{RECONNECT_GRACE_SECONDS}s (DISCONNECT_FORFEIT)."
                ),
            }
        )


def handle_client(client_sock, addr):
    """Sprint 2 Option A: Dedicated worker thread per client with Sprint 5 stateful recovery."""
    global game_started, game_over

    try:
        while True:
            # 1. Read the 4-byte Big-Endian length prefix
            header = recv_exact(client_sock, 4)
            if not header:
                break  # Clean TCP FIN / EOF

            payload_len = struct.unpack("!I", header)[0]

            # 2. Read exact JSON payload
            payload_bytes = recv_exact(client_sock, payload_len)
            if not payload_bytes:
                break
            message = json.loads(payload_bytes.decode("utf-8"))

            # 3. Enter Critical Section for FSM transitions
            with game_lock:
                msg_type = message.get("msg_type")

                if msg_type == "CONNECT":
                    player_id = str(message.get("player_id", "")).strip()
                    if not player_id:
                        send_message(
                            client_sock,
                            {"msg_type": "ERROR", "reason": "player_id is required."},
                        )
                        break

                    # --- CASE A: Returning Player (Stateful Reconnection Handshake) ---
                    if player_id in sessions:
                        session = sessions[player_id]
                        if session["status"] == "TEMPORARILY_DISCONNECTED":
                            # Cancel pending forfeit timer
                            if session["timer"] is not None:
                                session["timer"].cancel()
                                session["timer"] = None

                            session["sock"] = client_sock
                            session["status"] = "CONNECTED"
                            sock_to_player[client_sock] = player_id

                            role = session["role"]
                            print(
                                f"[RECONNECT] Player '{player_id}' ({role}) reconnected from {addr}. "
                                f"Re-attaching socket and sending STATE_RESUME."
                            )

                            # Send STATE_RESUME to the returning player
                            resume_payload = dict(game_state)
                            resume_payload["msg_type"] = "STATE_RESUME"
                            resume_payload["role"] = role
                            resume_payload["hole_cards"] = session["hole_cards"]
                            resume_payload["reconnected_player"] = player_id
                            send_message(client_sock, resume_payload)

                            # Notify opponent and sync their view with STATE_RESUME
                            for other_id, other_sess in sessions.items():
                                if (
                                    other_id != player_id
                                    and other_sess["sock"] is not None
                                    and other_sess["status"] == "CONNECTED"
                                ):
                                    opp_resume = dict(game_state)
                                    opp_resume["msg_type"] = "STATE_RESUME"
                                    opp_resume["role"] = other_sess["role"]
                                    opp_resume["hole_cards"] = other_sess["hole_cards"]
                                    opp_resume["reconnected_player"] = player_id
                                    try:
                                        send_message(other_sess["sock"], opp_resume)
                                    except (ConnectionResetError, BrokenPipeError, OSError):
                                        pass
                            continue
                        else:
                            send_message(
                                client_sock,
                                {
                                    "msg_type": "ERROR",
                                    "reason": f"Player ID '{player_id}' is already connected.",
                                },
                            )
                            break

                    # --- CASE B: New Player Joining ---
                    if len(sessions) == 0:
                        sessions[player_id] = {
                            "role": "P1",
                            "sock": client_sock,
                            "hole_cards": ["As", "Kh"],
                            "status": "CONNECTED",
                            "timer": None,
                        }
                        sock_to_player[client_sock] = player_id
                        send_message(client_sock, {"msg_type": "LOBBY_WAIT"})
                        print(f"[FSM] P1 ('{player_id}') connected. Waiting for opponent...")

                    elif len(sessions) == 1:
                        sessions[player_id] = {
                            "role": "P2",
                            "sock": client_sock,
                            "hole_cards": ["Qc", "Qd"],
                            "status": "CONNECTED",
                            "timer": None,
                        }
                        sock_to_player[client_sock] = player_id
                        game_started = True
                        print(f"[FSM] P2 ('{player_id}') connected. Starting game...")

                        # Send GAME_START with roles and hole cards
                        for sess in sessions.values():
                            send_message(
                                sess["sock"],
                                {
                                    "msg_type": "GAME_START",
                                    "role": sess["role"],
                                    "hole_cards": sess["hole_cards"],
                                },
                            )

                        # Broadcast initial global board state
                        broadcast_connected(game_state)
                    else:
                        send_message(
                            client_sock,
                            {
                                "msg_type": "ERROR",
                                "reason": "Table is full (2 players max).",
                            },
                        )
                        break

                elif msg_type == "MOVE":
                    player_id = sock_to_player.get(client_sock)
                    if not player_id or player_id not in sessions:
                        continue
                    sender_role = sessions[player_id]["role"]

                    # Out-of-turn protection
                    if sender_role != game_state["active_turn"]:
                        send_message(
                            client_sock,
                            {"msg_type": "ERROR", "reason": "Not your turn."},
                        )
                        continue

                    payload = message.get("payload", {})
                    action = payload.get("action", "FOLD").upper()
                    amount = int(payload.get("amount", 0))

                    print(f"[FSM] Received {action} {amount} from {sender_role} ('{player_id}')")

                    # 1. Handle FOLD (Terminal State)
                    if action == "FOLD":
                        winner = "P2" if sender_role == "P1" else "P1"
                        win_chip_key = "p2_chips" if sender_role == "P1" else "p1_chips"
                        final_pot = game_state["pot_size"]
                        game_state[win_chip_key] += final_pot
                        game_state["pot_size"] = 0
                        game_over = True

                        broadcast_connected(
                            {
                                "msg_type": "GAME_OVER",
                                "winner": winner,
                                "reason": f"{sender_role} folded. {winner} wins the pot of {final_pot} chips!",
                            }
                        )
                        continue

                    # 2. Extract player-specific state keys
                    my_bet_key = "p1_bet" if sender_role == "P1" else "p2_bet"
                    my_chip_key = "p1_chips" if sender_role == "P1" else "p2_chips"

                    # 3. Validate and Apply Bets
                    if action == "CHECK":
                        if game_state[my_bet_key] < game_state["current_bet"]:
                            send_message(
                                client_sock,
                                {
                                    "msg_type": "ERROR",
                                    "reason": "Cannot check. You must call the raise.",
                                },
                            )
                            send_message(client_sock, game_state)
                            continue

                    elif action == "CALL":
                        call_amount = game_state["current_bet"] - game_state[my_bet_key]
                        if call_amount > game_state[my_chip_key]:
                            call_amount = game_state[my_chip_key]
                        game_state[my_chip_key] -= call_amount
                        game_state[my_bet_key] += call_amount
                        game_state["pot_size"] += call_amount

                    elif action == "RAISE":
                        if amount <= 0:
                            send_message(
                                client_sock,
                                {
                                    "msg_type": "ERROR",
                                    "reason": "Raise amount must be greater than 0.",
                                },
                            )
                            send_message(client_sock, game_state)
                            continue

                        new_total_bet = game_state["current_bet"] + amount
                        cost = new_total_bet - game_state[my_bet_key]

                        if cost > game_state[my_chip_key]:
                            send_message(
                                client_sock,
                                {
                                    "msg_type": "ERROR",
                                    "reason": f"Insufficient chips! You only have {game_state[my_chip_key]} chips left.",
                                },
                            )
                            send_message(client_sock, game_state)
                            continue

                        game_state[my_chip_key] -= cost
                        game_state[my_bet_key] = new_total_bet
                        game_state["current_bet"] = new_total_bet
                        game_state["pot_size"] += cost
                    else:
                        send_message(
                            client_sock,
                            {
                                "msg_type": "ERROR",
                                "reason": "Invalid action. Choose FOLD, CHECK, CALL, or RAISE.",
                            },
                        )
                        send_message(client_sock, game_state)
                        continue

                    game_state["actions_this_round"] += 1

                    # 4. Check for Phase Advancement & Showdown
                    if (
                        game_state["actions_this_round"] >= 2
                        and game_state["p1_bet"] == game_state["p2_bet"]
                    ):
                        if game_state["phase"] == "PRE_FLOP":
                            game_state["phase"] = "FLOP"
                            game_state["community_cards"] = ["Ah", "Kd", "7c"]
                        elif game_state["phase"] == "FLOP":
                            game_state["phase"] = "TURN"
                            game_state["community_cards"].append("2s")
                        elif game_state["phase"] == "TURN":
                            game_state["phase"] = "RIVER"
                            game_state["community_cards"].append("9h")
                        elif game_state["phase"] == "RIVER":
                            game_state["phase"] = "SHOWDOWN"
                            winner = "P1"
                            final_pot = game_state["pot_size"]
                            game_state["p1_chips"] += final_pot
                            game_state["pot_size"] = 0
                            game_over = True

                            broadcast_connected(
                                {
                                    "msg_type": "GAME_OVER",
                                    "winner": winner,
                                    "reason": (
                                        f"SHOWDOWN! P1 (As, Kh - Two Pair Aces & Kings) defeats "
                                        f"P2 (Qc, Qd - Pair of Queens) and wins {final_pot} chips!"
                                    ),
                                }
                            )
                            continue

                        # Reset street variables for next betting round
                        game_state["actions_this_round"] = 0
                        game_state["p1_bet"] = 0
                        game_state["p2_bet"] = 0
                        game_state["current_bet"] = 0

                    # 5. Toggle active turn
                    game_state["active_turn"] = "P2" if sender_role == "P1" else "P1"

                    # 6. Broadcast updated state
                    broadcast_connected(game_state)

    except (ConnectionResetError, BrokenPipeError, OSError) as exc:
        print(f"[!] Abrupt disconnect from {addr}: {type(exc).__name__}")
    finally:
        with game_lock:
            player_id = sock_to_player.pop(client_sock, None)
            if player_id and player_id in sessions:
                session = sessions[player_id]
                # Only update if this socket is still the active socket for that session
                if session["sock"] is client_sock:
                    session["sock"] = None

                    if game_started and not game_over:
                        # Sprint 5: Preserve state in memory and start grace period
                        session["status"] = "TEMPORARILY_DISCONNECTED"
                        role = session["role"]
                        print(
                            f"[STATEFUL RECOVERY] {role} ('{player_id}') marked TEMPORARILY_DISCONNECTED. "
                            f"Preserving game state (Phase={game_state['phase']}, Pot={game_state['pot_size']}, "
                            f"Turn={game_state['active_turn']}) for {RECONNECT_GRACE_SECONDS}s..."
                        )

                        timer = threading.Timer(
                            RECONNECT_GRACE_SECONDS, handle_grace_timeout, args=(player_id,)
                        )
                        timer.daemon = True
                        session["timer"] = timer
                        timer.start()

                        broadcast_connected(
                            {
                                "msg_type": "PLAYER_DISCONNECTED",
                                "player_id": player_id,
                                "role": role,
                                "grace_period": RECONNECT_GRACE_SECONDS,
                            }
                        )
                    else:
                        print(f"[FSM] {session['role']} ('{player_id}') disconnected.")
            client_sock.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Texas Hold'em Authoritative Server")
    parser.add_argument(
        "-p", "--port", type=int, required=True, help="Listening port (1024-65535)"
    )
    args = parser.parse_args()

    if not (1024 <= args.port <= 65535):
        parser.error("Port must be an integer between 1024 and 65535.")

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind(("0.0.0.0", args.port))
    server_sock.listen(5)

    print(f"[*] Server listening on 0.0.0.0:{args.port}...")

    while True:
        client_sock, addr = server_sock.accept()
        print(f"[*] Accepted connection from {addr}")
        threading.Thread(
            target=handle_client, args=(client_sock, addr), daemon=True
        ).start()