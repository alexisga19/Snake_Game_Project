"""Servidor autoritativo para Snake Arena en una red local (LAN).

Este módulo gestiona el estado global del juego, incluyendo la posición de los
jugadores, las frutas y el estado general de la partida. La comunicación
con los clientes se realiza a través de sockets TCP, intercambiando mensajes
en formato JSON delimitados por un salto de línea ('\\n').
"""

import socket
import threading
import json
import random
import time

# -- CONFIGURACIÓN DEL SERVIDOR --
HOST = "0.0.0.0"          # Escucha en todas las interfaces para aceptar clientes de la LAN.
PORT = 5555               # El puerto de conexión para los clientes.

# -- CONFIGURACIÓN DEL JUEGO --
WIDTH, HEIGHT = 600, 400
GRID_SIZE = 20
INITIAL_SNAKE_LENGTH = 9  # Longitud inicial de las serpientes.
MIN_PLAYERS = 2

FRUIT_TYPES = [
    {"type": "red", "color": (220, 50, 50), "grow": 2},
    {"type": "blue", "color": (50, 50, 220), "grow": 3},
    {"type": "yellow", "color": (220, 220, 50), "grow": 1},
]

# -- ESTADO GLOBAL DEL JUEGO --
# Diccionario central que contiene toda la información del estado del juego.
game_state = {
    "status": "waiting",  # Posibles estados: 'waiting', 'running', 'finished'.
    "players": {},
    "fruits": [],
    "winner": None,
    "num_players": 0,
}

# -- HERRAMIENTAS PARA CONCURRENCIA --
lock = threading.Lock()  # Lock para evitar condiciones de carrera al modificar game_state.
clients = []             # Lista de sockets de clientes conectados.
player_count = 0         # Contador para asignar IDs únicos a los jugadores.


def broadcast_state():
    """Serializa el estado actual del juego y lo envía a todos los clientes.

    Prepara un mensaje JSON con el `game_state` y lo transmite a cada cliente
    en la lista `clients`. Gestiona la desconexión de clientes si el envío falla.
    """
    with lock:
        # Serializar dentro del lock evita copiar el estado mientras otro hilo lo modifica.
        message = (json.dumps({"type": "state", "state": game_state}) + "\n").encode("utf-8")
        clients_snapshot = clients[:]

    # No mantener el lock del juego durante I/O: un cliente lento no pausa la partida.
    disconnected_clients = []
    for client_socket in clients_snapshot:
        try:
            client_socket.sendall(message)
        except OSError:
            disconnected_clients.append(client_socket)

    if disconnected_clients:
        with lock:
            for client_socket in disconnected_clients:
                if client_socket in clients:
                    clients.remove(client_socket)


def spawn_player_body():
    """Busca una posición inicial válida y libre para toda la serpiente."""
    occupied = {
        tuple(segment)
        for player in game_state["players"].values()
        for segment in player["body"]
    }
    candidates = []
    x_cells = WIDTH // GRID_SIZE
    y_cells = HEIGHT // GRID_SIZE
    # La cabeza se coloca a la derecha para que los segmentos iniciales no salgan del tablero.
    for y in range(y_cells):
        for head_x in range(INITIAL_SNAKE_LENGTH - 1, x_cells):
            body = [
                [(head_x - offset) * GRID_SIZE, y * GRID_SIZE]
                for offset in range(INITIAL_SNAKE_LENGTH)
            ]
            if not any(tuple(segment) in occupied for segment in body):
                candidates.append(body)
    return random.choice(candidates) if candidates else None


def spawn_fruit():
    """Genera una fruta en una celda libre, evitando serpientes y otras frutas."""
    occupied = {
        tuple(segment)
        for player in game_state["players"].values()
        for segment in player["body"]
    }
    occupied.update((fruit["x"], fruit["y"]) for fruit in game_state["fruits"])
    free_cells = [
        (x, y)
        for x in range(0, WIDTH, GRID_SIZE)
        for y in range(0, HEIGHT, GRID_SIZE)
        if (x, y) not in occupied
    ]
    if not free_cells:
        return None

    fx, fy = random.choice(free_cells)
    fruit_type = random.choice(FRUIT_TYPES)
    return {
        "x": fx, "y": fy, "type": fruit_type["type"],
        "color": fruit_type["color"], "grow": fruit_type["grow"]
    }


def can_start_game():
    """Indica si la sala está esperando y reúne el mínimo de jugadores vivos."""
    return (
        game_state["status"] == "waiting"
        and sum(1 for player in game_state["players"].values() if player["alive"]) >= MIN_PLAYERS
    )


def handle_client(conn, addr):
    """Gestiona la conexión de un único cliente en un hilo dedicado.

    Args:
        conn (socket.socket): El objeto socket para la conexión del cliente.
        addr (tuple): La dirección (IP, puerto) del cliente.
    """
    global player_count
    player_id = -1  # Inicializar con un valor inválido

    try:
        with lock:
            body = spawn_player_body()
            if body is not None:
                player_count += 1
                player_id = player_count
                color = (random.randint(50, 255), random.randint(50, 255), random.randint(50, 255))
                game_state["players"][player_id] = {
                    "id": player_id,
                    "body": body,
                    "dir": "RIGHT",
                    "color": color,
                    "alive": True,
                }
                game_state["num_players"] = len(game_state["players"])

        if body is None:
            conn.sendall((json.dumps({
                "type": "error",
                "message": "No hay espacio disponible para otro jugador."
            }) + "\n").encode("utf-8"))
            return

        print(f"[SERVER] Conexión desde {addr}, asignada a player {player_id}")

        # Enviar mensaje de bienvenida al nuevo cliente.
        welcome_message = {"type": "welcome", "player_id": player_id, "color": color}
        conn.sendall((json.dumps(welcome_message) + "\n").encode("utf-8"))
        broadcast_state()

        # Bucle para procesar los mensajes entrantes del cliente.
        conn_file = conn.makefile(mode="r")
        for line in conn_file:
            try:
                msg = json.loads(line.strip())
                if not isinstance(msg, dict):
                    continue
                action = msg.get("action")
                with lock:
                    pdata = game_state["players"].get(player_id)
                    if not pdata or not pdata["alive"]:
                        continue

                    if action == "start" and can_start_game():
                        # Evita terminar una partida inmediatamente con un único jugador.
                        game_state["status"] = "running"
                        game_state["winner"] = None
                    elif action == "move":
                        newdir = msg.get("dir")
                        opposite_dirs = {
                            "UP": "DOWN", "DOWN": "UP",
                            "LEFT": "RIGHT", "RIGHT": "LEFT"
                        }
                        if (isinstance(newdir, str) and newdir in opposite_dirs
                                and newdir != opposite_dirs.get(pdata["dir"])):
                            pdata["dir"] = newdir
            except json.JSONDecodeError:
                print(f"[SERVER] Error decodificando JSON de {addr}")
                continue

    except OSError as e:
        print(f"[SERVER] Conexión perdida con {addr}: {e}")
    finally:
        # Limpieza después de que el cliente se desconecta.
        with lock:
            if player_id in game_state["players"]:
                del game_state["players"][player_id]
                game_state["num_players"] = len(game_state["players"])
            if conn in clients:
                clients.remove(conn)
        conn.close()
        print(f"[SERVER] Cliente {addr} (Player {player_id}) desconectado.")
        broadcast_state()


def game_loop():
    """Bucle principal que actualiza la lógica del juego a intervalos regulares.

    Se ejecuta en un hilo separado. Mueve las serpientes, comprueba colisiones
    con bordes, frutas y otros jugadores, y actualiza el estado del juego.
    """
    while True:
        time.sleep(0.2)
        with lock:
            if game_state["status"] != "running":
                continue

            # Mover cada serpiente viva.
            for pid, pdata in list(game_state["players"].items()):
                if not pdata["alive"]:
                    continue

                head = pdata["body"][0][:]
                if pdata["dir"] == "UP": head[1] -= GRID_SIZE
                elif pdata["dir"] == "DOWN": head[1] += GRID_SIZE
                elif pdata["dir"] == "LEFT": head[0] -= GRID_SIZE
                elif pdata["dir"] == "RIGHT": head[0] += GRID_SIZE

                # Comprobar colisión con bordes y consigo misma.
                if (head in pdata["body"] or
                        head[0] < 0 or head[0] >= WIDTH or
                        head[1] < 0 or head[1] >= HEIGHT):
                    pdata["alive"] = False
                    continue

                # Comprobar si ha comido una fruta.
                ate_fruit = None
                for fruit in game_state["fruits"]:
                    if head[0] == fruit["x"] and head[1] == fruit["y"]:
                        ate_fruit = fruit
                        break

                pdata["body"].insert(0, head)
                if ate_fruit:
                    for _ in range(ate_fruit["grow"] - 1):
                        pdata["body"].insert(0, head[:])
                    game_state["fruits"].remove(ate_fruit)
                    new_fruit = spawn_fruit()
                    if new_fruit:
                        game_state["fruits"].append(new_fruit)
                else:
                    pdata["body"].pop()

            # Comprobar colisiones entre jugadores.
            for pid_a, a_data in list(game_state["players"].items()):
                if not a_data["alive"]: continue
                head_a = a_data["body"][0]
                for pid_b, b_data in list(game_state["players"].items()):
                    if pid_a == pid_b: continue
                    if head_a in b_data["body"]:
                        a_data["alive"] = False

            # Comprobar condición de fin de juego.
            alive_players = [p["id"] for p in game_state["players"].values() if p["alive"]]
            if len(alive_players) <= 1:
                game_state["status"] = "finished"
                game_state["winner"] = alive_players[0] if alive_players else None

        broadcast_state()


def start_server():
    """Inicializa y ejecuta el servidor de juegos."""
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((HOST, PORT))
    server_socket.listen()
    print(f"[SERVER] Escuchando en todas las interfaces, puerto {PORT}.")

    # Generar frutas iniciales.
    with lock:
        for _ in range(5):
            fruit = spawn_fruit()
            if fruit:
                game_state["fruits"].append(fruit)

    # Iniciar el bucle de juego en un hilo demonio.
    threading.Thread(target=game_loop, daemon=True).start()

    # Bucle principal para aceptar nuevas conexiones de clientes.
    while True:
        conn, addr = server_socket.accept()
        with lock:
            clients.append(conn)
        threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()


if __name__ == "__main__":
    start_server()