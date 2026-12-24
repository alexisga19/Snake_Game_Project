# Snake Arena

Juego multijugador de serpientes para una red local (LAN), construido como un
ejemplo pequeño de sistema distribuido cliente-servidor. Cada participante
ejecuta un cliente gráfico independiente; un servidor central coordina la
partida y distribuye el estado común.

## Características

- Interfaz en Pygame con tablero, cuadrícula, estado de conexión, sala de
  jugadores, controles y leyenda de frutas.
- Partidas compartidas entre varios clientes por sockets TCP.
- El servidor es la autoridad: valida acciones, mueve las serpientes,
  administra frutas y determina colisiones, supervivientes y ganador.
- Mensajes JSON separados por salto de línea, para delimitar cada mensaje sobre
  el flujo continuo de TCP.
- Hilos independientes para aceptar conexiones, atender cada cliente, ejecutar
  el ciclo de juego y dibujar cada cliente sin bloquear su interfaz.
- Posiciones iniciales seguras y frutas generadas en celdas libres.
- Inicio habilitado por el servidor cuando hay al menos dos jugadores.
- El servidor escucha en todas las interfaces de red (`0.0.0.0`), para que otros
  equipos de la LAN puedan conectarse.

## Requisitos

- Python 3.9 o posterior.
- Pygame 2.x para ejecutar la interfaz del cliente.
- Dos o más clientes para jugar una partida multijugador.

Instala Pygame en el entorno de Python que se utilizará para ejecutar el cliente:

```powershell
python -m pip install pygame
```

## Ejecución

Abre dos terminales en la carpeta `Snake_Game_Project`.

1. Inicia el servidor:

   ```powershell
   python serverV2.py
   ```

2. Inicia un cliente local. Repite este comando en otra terminal para agregar
   más jugadores:

   ```powershell
   python cliente.py
   ```

   El cliente local utiliza `127.0.0.1` y el puerto `5555` por omisión.

3. Para conectarte desde otro equipo, inicia el cliente con la dirección LAN
   del equipo que ejecuta el servidor:

   ```powershell
   python cliente.py --host 192.168.1.25 --port 5555
   ```

   Reemplaza `192.168.1.25` por la IP real del servidor. Si hay un firewall,
   permite conexiones entrantes TCP en el puerto `5555`.

4. Cuando aparezcan al menos dos jugadores, pulsa **ESPACIO** para iniciar.
   Usa las flechas para dirigir la serpiente y **ESC** para cerrar el cliente.

## Pruebas

Desde la carpeta del proyecto, ejecuta las pruebas de reglas del servidor:

```powershell
python -m unittest test_server.py
```

## Dinámica del juego

- Cada serpiente comienza con nueve segmentos y se mueve en una cuadrícula de
  20 píxeles por celda.
- El servidor actualiza la partida cada 0.2 segundos y envía el estado actual a
  los clientes.
- Las frutas aumentan el largo de la serpiente: roja, +2; azul, +3; amarilla,
  +1 segmento.
- Chocar con un borde, con el propio cuerpo o con el cuerpo de otro jugador
  elimina a esa serpiente.
- La partida termina cuando queda como máximo una serpiente viva. El servidor
  comunica al ganador o el empate a todos los clientes.

## Arquitectura e implementación

### Responsabilidades

| Componente | Responsabilidad |
| --- | --- |
| `serverV2.py` | Mantiene el estado autoritativo, acepta clientes, recibe acciones, ejecuta reglas y difunde actualizaciones. |
| `cliente.py` | Presenta el tablero y la información de la sala; envía las entradas del jugador y representa el estado recibido. |
| TCP + JSON | Protocolo de transporte para intercambiar eventos y estado con mensajes terminados en `\n`. |

El servidor centraliza las reglas para que todos los clientes observen una misma
partida y no calculen estados divergentes. Un candado protege las secciones que
leen o modifican el estado compartido; las escrituras a sockets se realizan sin
mantener ese candado durante la espera de red. Cada cliente tiene un hilo de
lectura separado del bucle gráfico.

### Flujo de una sesión

1. El servidor abre un socket TCP en el puerto `5555` y prepara las frutas.
2. Al conectarse, cada cliente recibe un mensaje `welcome` con su identificador
   y color. El servidor agrega su serpiente al estado global y difunde el nuevo
   estado.
3. El cliente renderiza el estado recibido y convierte las teclas en acciones
   `start` o `move`.
4. El hilo del cliente envía cada acción como un objeto JSON terminado por un
   salto de línea. El servidor procesa la acción bajo el candado compartido.
5. Durante la partida, el ciclo del servidor mueve las serpientes, aplica
   crecimiento por frutas, detecta colisiones y actualiza ganador/estado.
6. El servidor serializa una instantánea y la envía a todos los clientes; cada
   interfaz dibuja la actualización más reciente.
7. Al desconectarse un cliente, el servidor lo retira de la lista de jugadores y
   notifica el estado restante.

### Formato del protocolo

Cada mensaje ocupa una línea JSON. Ejemplos simplificados:

```json
{"type": "welcome", "player_id": 1, "color": [80, 200, 120]}
{"action": "move", "dir": "UP"}
{"type": "state", "state": {"status": "running", "players": {}, "fruits": []}}
```

`welcome` y `state` viajan del servidor al cliente; `start` y `move` viajan del
cliente al servidor. La separación por líneas permite detectar mensajes
completos aunque TCP entregue los datos en varios fragmentos.

## Alcance del sistema distribuido

El proyecto muestra distribución de responsabilidades, comunicación por red,
concurrencia y sincronización en un entorno controlado. No implementa cuentas,
autenticación, cifrado, recuperación de partidas ni reconexión automática; está
pensado como demostración académica en una LAN y no como servicio público.

## Material de arquitectura

En la carpeta también se incluyen `Arquitectura.pdf`,
`DiagramasClaseSecuencia.pdf` y `Presentación_Arquitectura.pdf` como material de
apoyo del diseño.
