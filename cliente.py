"""Cliente para el juego Snake Battle Royale.

Este módulo se conecta a un servidor de juego, renderiza el estado del juego
recibido utilizando Pygame, y envía las acciones del usuario (movimiento,
inicio de partida) al servidor. La comunicación se realiza a través de
sockets TCP, intercambiando mensajes en formato JSON.
"""

import socket
import threading
import json
import pygame
import sys

# -- CONFIGURACIÓN DE PANTALLA Y JUEGO --
WIDTH, HEIGHT = 600, 400
GRID_SIZE = 20
FPS = 20

# -- ESTADO LOCAL DEL JUEGO --
# Copia del estado del juego del servidor, actualizado por el hilo de escucha.
game_state = {
    "status": "waiting", "players": {}, "num_players": 0,
    "fruits": [], "winner": None
}
my_player_id = None  # ID asignado por el servidor.
my_color = (0, 200, 0)  # Color por defecto hasta recibir el asignado.
connected = True  # Flag para controlar el bucle principal si se pierde la conexión.


def connect_to_server(host, port):
    """Establece la conexión con el servidor del juego.

    Args:
        host (str): La dirección IP del servidor.
        port (int): El puerto del servidor.

    Returns:
        socket.socket: El objeto socket conectado.
    
    Raises:
        SystemExit: Si la conexión falla.
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((host, port))
        print(f"[CLIENT] Conectado a {host}:{port}")
        return sock
    except ConnectionRefusedError as e:
        print(f"[CLIENT] Error al conectar: {e}. ¿Está el servidor en línea?")
        sys.exit(1)


def listen_to_server(sock):
    """Escucha continuamente los mensajes del servidor en un hilo dedicado.

    Actualiza el `game_state` local con la información recibida.

    Args:
        sock (socket.socket): El socket conectado al servidor.
    """
    global game_state, my_player_id, my_color, connected
    try:
        sock_file = sock.makefile(mode="r")
        for line in sock_file:
            data = json.loads(line.strip())
            msg_type = data.get("type")

            if msg_type == "welcome":
                my_player_id = data.get("player_id")
                my_color = tuple(data.get("color", my_color))
                print(f"[CLIENT] Bienvenido. Eres Player {my_player_id}")
            elif msg_type == "state":
                game_state.clear()
                game_state.update(data.get("state", {}))
    except (json.JSONDecodeError, ConnectionAbortedError) as e:
        print(f"[CLIENT] Conexión perdida con el servidor: {e}")
    finally:
        connected = False


def send_json(sock, obj):
    """Codifica un diccionario a JSON y lo envía al servidor.

    Args:
        sock (socket.socket): El socket conectado al servidor.
        obj (dict): El objeto (diccionario) a enviar.
    """
    try:
        message = (json.dumps(obj) + "\n").encode("utf-8")
        sock.sendall(message)
    except (ConnectionResetError, BrokenPipeError):
        global connected
        connected = False
        print("[CLIENT] No se pudo enviar el mensaje, conexión perdida.")


def draw_background(screen):
    """Dibuja un fondo de cuadrícula con colores alternos.

    Args:
        screen (pygame.Surface): La superficie de Pygame donde dibujar.
    """
    for r in range(HEIGHT // GRID_SIZE):
        for c in range(WIDTH // GRID_SIZE):
            shade = 120 + ((r + c) % 3) * 20
            color = (0, shade + 40, 0)
            rect = (c * GRID_SIZE, r * GRID_SIZE, GRID_SIZE, GRID_SIZE)
            pygame.draw.rect(screen, color, rect)


def draw_state(screen):
    """Dibuja los elementos del juego (serpientes y frutas) en la pantalla.

    Args:
        screen (pygame.Surface): La superficie de Pygame donde dibujar.
    """
    # Dibujar frutas.
    for fruit in game_state.get("fruits", []):
        color = tuple(fruit["color"])
        rect = (fruit["x"], fruit["y"], GRID_SIZE, GRID_SIZE)
        pygame.draw.rect(screen, color, rect)

    # Dibujar jugadores (serpientes).
    for pdata in game_state.get("players", {}).values():
        color = tuple(pdata.get("color", (0, 200, 0)))
        if not pdata.get("alive", True):
            color = (80, 80, 80)  # Color gris para serpientes muertas.

        for i, seg in enumerate(pdata.get("body", [])):
            rect = pygame.Rect(seg[0], seg[1], GRID_SIZE, GRID_SIZE)
            pygame.draw.rect(screen, color, rect)
            if i == 0 and pdata.get("alive", True):
                pygame.draw.rect(screen, (255, 255, 255), rect, 1)


def draw_hud(screen, font):
    """Dibuja la información de estado (HUD) en la pantalla.

    Args:
        screen (pygame.Surface): La superficie de Pygame donde dibujar.
        font (pygame.font.Font): La fuente a usar para el texto.
    """
    status = game_state.get("status", "waiting")
    if status == "waiting":
        msg = "Esperando jugadores... Presiona ESPACIO para iniciar"
    elif status == "running":
        msg = "¡En partida! Usa las flechas para moverte"
    elif status == "finished":
        winner = game_state.get("winner")
        msg = f"Ganador: Jugador {winner}!" if winner else "Empate"
    
    text_surface = font.render(msg, True, (255, 255, 255))
    screen.blit(text_surface, (10, 10))

    if my_player_id is not None:
        id_text = font.render(f"Tú: Jugador {my_player_id}", True, (255, 255, 255))
        screen.blit(id_text, (WIDTH - id_text.get_width() - 10, 10))


def main():
    """Función principal que inicializa Pygame, conecta y ejecuta el bucle del juego."""
    global connected
    
    host = input("Introduce la IP del servidor (default: 127.0.0.1): ").strip() or "127.0.0.1"
    port = 5555
    sock = connect_to_server(host, port)

    # Iniciar el hilo de escucha.
    threading.Thread(target=listen_to_server, args=(sock,), daemon=True).start()

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Snake Battle Royale")
    font = pygame.font.SysFont("Arial", 22)
    clock = pygame.time.Clock()

    running = True
    while running and connected:
        # Manejo de eventos de Pygame.
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            if event.type == pygame.KEYDOWN:
                status = game_state.get("status")
                if event.key == pygame.K_SPACE and status == "waiting":
                    send_json(sock, {"action": "start"})
                elif status == "running":
                    if event.key == pygame.K_UP: send_json(sock, {"action": "move", "dir": "UP"})
                    elif event.key == pygame.K_DOWN: send_json(sock, {"action": "move", "dir": "DOWN"})
                    elif event.key == pygame.K_LEFT: send_json(sock, {"action": "move", "dir": "LEFT"})
                    elif event.key == pygame.K_RIGHT: send_json(sock, {"action": "move", "dir": "RIGHT"})

        # Bucle de renderizado.
        screen.fill((0, 0, 0))
        draw_background(screen)
        draw_state(screen)
        draw_hud(screen, font)
        pygame.display.flip()

        clock.tick(FPS)

    sock.close()
    pygame.quit()
    print("[CLIENT] Juego terminado.")


if __name__ == "__main__":
    main()