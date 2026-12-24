"""Cliente gráfico para Snake Arena.

Pygame se encarga de la presentación y la entrada; el servidor conserva la
autoridad sobre las reglas y el estado compartido de la partida. Los mensajes
TCP usan JSON delimitado por saltos de línea.
"""

import argparse
import copy
import json
import socket
import sys
import threading

import pygame

# El tablero mantiene las mismas dimensiones que utiliza el servidor.
BOARD_WIDTH, BOARD_HEIGHT = 600, 400
GRID_SIZE = 20
BOARD_X, BOARD_Y = 28, 140
WIDTH, HEIGHT = 1040, 640
FPS = 30

BACKGROUND = (11, 17, 29)
PANEL = (20, 29, 45)
PANEL_LIGHT = (27, 39, 58)
BOARD_COLOR = (13, 24, 34)
GRID_COLOR = (24, 42, 51)
TEXT = (235, 242, 248)
MUTED = (140, 157, 174)
ACCENT = (92, 225, 166)

# El hilo de red actualiza esta copia; Pygame toma instantáneas para dibujarla.
game_state = {
    "status": "waiting",
    "players": {},
    "num_players": 0,
    "fruits": [],
    "winner": None,
}
state_lock = threading.Lock()
my_player_id = None
connected = True


def connect_to_server(host, port):
    """Conecta el cliente al servidor y muestra un error útil si no responde."""
    try:
        sock = socket.create_connection((host, port), timeout=5)
        sock.settimeout(None)
        print(f"[CLIENT] Conectado a {host}:{port}")
        return sock
    except OSError as error:
        print(f"[CLIENT] No se pudo conectar a {host}:{port}: {error}")
        sys.exit(1)


def listen_to_server(sock):
    """Lee mensajes del servidor sin bloquear el bucle de dibujo."""
    global game_state, my_player_id, connected
    try:
        with sock.makefile(mode="r", encoding="utf-8") as sock_file:
            for line in sock_file:
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    print("[CLIENT] Se recibió un mensaje JSON inválido.")
                    continue

                if not isinstance(data, dict):
                    continue

                with state_lock:
                    if data.get("type") == "welcome":
                        my_player_id = data.get("player_id")
                        print(f"[CLIENT] Bienvenido. Eres Player {my_player_id}")
                    elif data.get("type") == "error":
                        print(f"[SERVER] {data.get('message', 'Error de conexión')}")
                    elif data.get("type") == "state":
                        next_state = data.get("state")
                        if isinstance(next_state, dict):
                            game_state = next_state
    except OSError as error:
        print(f"[CLIENT] Conexión perdida con el servidor: {error}")
    finally:
        connected = False


def send_json(sock, message):
    """Envía una acción como una línea JSON, el formato del protocolo TCP."""
    global connected
    try:
        payload = (json.dumps(message) + "\n").encode("utf-8")
        sock.sendall(payload)
    except OSError as error:
        connected = False
        print(f"[CLIENT] No se pudo enviar el mensaje: {error}")


def draw_text(surface, font, text, color, position):
    """Renderiza texto alineado a la izquierda y devuelve el rectángulo usado."""
    rendered = font.render(str(text), True, color)
    rect = rendered.get_rect(topleft=position)
    surface.blit(rendered, rect)
    return rect


def draw_background(screen):
    """Pinta el fondo oscuro y un patrón de puntos discreto."""
    screen.fill(BACKGROUND)
    for y in range(14, HEIGHT, 28):
        for x in range(14, WIDTH, 28):
            pygame.draw.circle(screen, (19, 28, 42), (x, y), 1)


def draw_board(screen, state):
    """Dibuja la cuadrícula y traslada las coordenadas del servidor al panel."""
    board_rect = pygame.Rect(BOARD_X, BOARD_Y, BOARD_WIDTH, BOARD_HEIGHT)
    pygame.draw.rect(screen, BOARD_COLOR, board_rect, border_radius=12)
    pygame.draw.rect(screen, (38, 56, 68), board_rect, width=1, border_radius=12)

    for x in range(BOARD_X + GRID_SIZE, BOARD_X + BOARD_WIDTH, GRID_SIZE):
        pygame.draw.line(screen, GRID_COLOR, (x, BOARD_Y), (x, BOARD_Y + BOARD_HEIGHT))
    for y in range(BOARD_Y + GRID_SIZE, BOARD_Y + BOARD_HEIGHT, GRID_SIZE):
        pygame.draw.line(screen, GRID_COLOR, (BOARD_X, y), (BOARD_X + BOARD_WIDTH, y))

    # El protocolo envía posiciones relativas al tablero; solo la vista aplica el origen.
    for fruit in state.get("fruits", []):
        color = tuple(fruit.get("color", (235, 90, 90)))
        center = (BOARD_X + fruit["x"] + GRID_SIZE // 2,
                  BOARD_Y + fruit["y"] + GRID_SIZE // 2)
        pygame.draw.circle(screen, (color[0] // 3, color[1] // 3, color[2] // 3),
                           center, GRID_SIZE // 2)
        pygame.draw.circle(screen, color, center, GRID_SIZE // 3)
        pygame.draw.circle(screen, (255, 255, 255), (center[0] - 2, center[1] - 3), 2)

    for player in state.get("players", {}).values():
        color = tuple(player.get("color", (0, 200, 0)))
        alive = player.get("alive", True)
        segment_color = color if alive else (87, 99, 111)
        body = player.get("body", [])
        for index, segment in enumerate(body):
            rect = pygame.Rect(
                BOARD_X + segment[0] + 2,
                BOARD_Y + segment[1] + 2,
                GRID_SIZE - 4,
                GRID_SIZE - 4,
            )
            pygame.draw.rect(screen, segment_color, rect, border_radius=5)
            if index == 0 and alive:
                pygame.draw.rect(screen, (240, 255, 248), rect, width=1, border_radius=5)


def draw_card(screen, rect, title, small_font):
    """Dibuja el contenedor común de las tarjetas del panel lateral."""
    pygame.draw.rect(screen, PANEL, rect, border_radius=14)
    draw_text(screen, small_font, title.upper(), MUTED, (rect.x + 16, rect.y + 12))


def draw_sidebar(screen, state, fonts, player_id):
    """Muestra estado, jugadores, frutas y controles sin modificar el estado remoto."""
    _, body_font, small_font = fonts
    x, width = 656, 356

    status_rect = pygame.Rect(x, 126, width, 86)
    draw_card(screen, status_rect, "Estado de la sala", small_font)
    status = state.get("status", "waiting")
    waiting_message = (
        "Pulsa ESPACIO para comenzar"
        if state.get("num_players", 0) >= 2
        else "Se requieren al menos 2 jugadores"
    )
    winner = state.get("winner")
    finished_message = f"Ganador: Jugador {winner}" if winner else "La partida terminó en empate"
    status_copy = {
        "waiting": ("ESPERANDO JUGADORES", waiting_message, (246, 190, 92)),
        "running": ("PARTIDA EN CURSO", "Usa las flechas para moverte", ACCENT),
        "finished": ("PARTIDA FINALIZADA", finished_message, (244, 119, 119)),
    }
    label, description, color = status_copy.get(
        status, ("CONECTANDO", "Recibiendo estado del servidor", MUTED)
    )
    pygame.draw.circle(screen, color, (status_rect.x + 24, status_rect.y + 52), 5)
    draw_text(screen, body_font, label, color, (status_rect.x + 38, status_rect.y + 40))
    draw_text(screen, small_font, description, MUTED, (status_rect.x + 16, status_rect.y + 65))

    roster_rect = pygame.Rect(x, 224, width, 164)
    draw_card(screen, roster_rect, f"Jugadores · {state.get('num_players', 0)}", small_font)
    players = state.get("players", {})
    if not players:
        draw_text(screen, body_font, "Aún no hay jugadores", MUTED,
                  (roster_rect.x + 16, roster_rect.y + 54))
    else:
        ordered_players = sorted(
            players.values(), key=lambda player: int(player.get("id", 0))
        )
        for index, player in enumerate(ordered_players[:4]):
            row_y = roster_rect.y + 43 + index * 27
            color = tuple(player.get("color", MUTED))
            pygame.draw.circle(screen, color, (roster_rect.x + 23, row_y + 8), 6)
            player_id_value = player.get("id", "?")
            you = " (TÚ)" if player_id_value == player_id else ""
            label = f"Jugador {player_id_value}{you}"
            segments = len(player.get("body", []))
            draw_text(screen, small_font, label, TEXT, (roster_rect.x + 38, row_y))
            state_label = f"{segments} seg." if player.get("alive", True) else "KO"
            draw_text(screen, small_font, state_label, ACCENT if player.get("alive", True)
                      else MUTED, (roster_rect.right - 66, row_y))

    fruit_rect = pygame.Rect(x, 400, width, 100)
    draw_card(screen, fruit_rect, "Frutas y crecimiento", small_font)
    fruit_items = [
        ((232, 83, 83), "Roja", "+2 segmentos"),
        ((81, 132, 240), "Azul", "+3 segmentos"),
        ((245, 204, 83), "Amarilla", "+1 segmento"),
    ]
    for index, (color, name, value) in enumerate(fruit_items):
        item_x = fruit_rect.x + 16 + index * 112
        pygame.draw.circle(screen, color, (item_x + 6, fruit_rect.y + 57), 5)
        draw_text(screen, small_font, name, TEXT, (item_x + 18, fruit_rect.y + 47))
        draw_text(screen, small_font, value, MUTED, (item_x, fruit_rect.y + 68))

    controls_rect = pygame.Rect(x, 512, width, 104)
    draw_card(screen, controls_rect, "Controles", small_font)
    draw_text(screen, body_font, "↑  ↓  ←  →", ACCENT, (controls_rect.x + 16, controls_rect.y + 45))
    draw_text(screen, small_font, "Mover serpiente", MUTED, (controls_rect.x + 150,
              controls_rect.y + 50))
    draw_text(screen, small_font, "ESPACIO  ·  Iniciar partida     ESC  ·  Salir",
              MUTED, (controls_rect.x + 16, controls_rect.y + 76))


def draw_interface(screen, state, fonts, player_id, is_connected):
    """Compone cabecera, tablero y paneles en una sola vista."""
    title_font, _, small_font = fonts
    draw_background(screen)

    draw_text(screen, title_font, "SNAKE", TEXT, (28, 30))
    title_width = title_font.size("SNAKE")[0]
    draw_text(screen, title_font, "ARENA", ACCENT, (34 + title_width, 30))
    draw_text(screen, small_font, "MULTIJUGADOR  /  PARTIDA EN TIEMPO REAL",
              MUTED, (30, 83))

    connection_label = "SERVIDOR CONECTADO" if is_connected else "SIN CONEXIÓN"
    connection_color = ACCENT if is_connected else (244, 119, 119)
    pill = pygame.Rect(WIDTH - 222, 42, 194, 34)
    pygame.draw.rect(screen, PANEL_LIGHT, pill, border_radius=17)
    pygame.draw.circle(screen, connection_color, (pill.x + 17, pill.centery), 4)
    draw_text(screen, small_font, connection_label, TEXT, (pill.x + 30, pill.y + 9))

    draw_board(screen, state)
    draw_sidebar(screen, state, fonts, player_id)

    footer = pygame.Rect(28, 558, 600, 58)
    pygame.draw.rect(screen, PANEL, footer, border_radius=12)
    draw_text(screen, small_font, "OBJETIVO", ACCENT, (footer.x + 16, footer.y + 10))
    draw_text(screen, small_font,
              "Sobrevive, evita las colisiones y recoge frutas para crecer.",
              TEXT, (footer.x + 16, footer.y + 31))


def main():
    """Conecta, procesa entradas y dibuja la interfaz a una frecuencia fija."""
    global connected
    parser = argparse.ArgumentParser(description="Cliente gráfico de Snake Arena")
    parser.add_argument("--host", default="127.0.0.1", help="IP o nombre del servidor")
    parser.add_argument("--port", type=int, default=5555, help="Puerto del servidor")
    args = parser.parse_args()

    sock = connect_to_server(args.host, args.port)
    threading.Thread(target=listen_to_server, args=(sock,), daemon=True).start()

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Snake Arena · Multijugador")
    fonts = (
        pygame.font.SysFont("Arial", 30, bold=True),
        pygame.font.SysFont("Arial", 16, bold=True),
        pygame.font.SysFont("Arial", 13),
    )
    clock = pygame.time.Clock()
    directions = {
        pygame.K_UP: "UP",
        pygame.K_DOWN: "DOWN",
        pygame.K_LEFT: "LEFT",
        pygame.K_RIGHT: "RIGHT",
    }

    running = True
    try:
        while running and connected:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    with state_lock:
                        status = game_state.get("status")
                    if event.key == pygame.K_SPACE and status == "waiting":
                        send_json(sock, {"action": "start"})
                    elif status == "running" and event.key in directions:
                        send_json(sock, {"action": "move", "dir": directions[event.key]})

            with state_lock:
                state_snapshot = copy.deepcopy(game_state)
                player_id = my_player_id
            draw_interface(screen, state_snapshot, fonts, player_id, connected)
            pygame.display.flip()
            clock.tick(FPS)
    finally:
        connected = False
        sock.close()
        pygame.quit()
        print("[CLIENT] Juego terminado.")


if __name__ == "__main__":
    main()
