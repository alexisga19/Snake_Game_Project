"""Pruebas unitarias de las reglas y posiciones mantenidas por el servidor."""

import unittest

import serverV2 as server


class ServerRulesTests(unittest.TestCase):
    def setUp(self):
        with server.lock:
            server.game_state.update({
                "status": "waiting",
                "players": {},
                "fruits": [],
                "winner": None,
                "num_players": 0,
            })

    def test_spawn_player_body_stays_on_board_and_avoids_other_players(self):
        first_body = server.spawn_player_body()
        server.game_state["players"][1] = {"body": first_body, "alive": True}

        second_body = server.spawn_player_body()
        occupied = {tuple(segment) for segment in first_body}
        self.assertEqual(len(second_body), server.INITIAL_SNAKE_LENGTH)
        self.assertTrue(all(0 <= x < server.WIDTH and 0 <= y < server.HEIGHT
                            for x, y in second_body))
        self.assertTrue(occupied.isdisjoint(tuple(segment) for segment in second_body))

    def test_spawn_fruit_avoids_snakes_and_existing_fruit(self):
        body = [[0, 0], [server.GRID_SIZE, 0]]
        existing_fruit = {"x": 40, "y": 0}
        server.game_state["players"][1] = {"body": body, "alive": True}
        server.game_state["fruits"].append(existing_fruit)

        fruit = server.spawn_fruit()
        self.assertIsNotNone(fruit)
        self.assertNotIn((fruit["x"], fruit["y"]), {tuple(segment) for segment in body})
        self.assertNotEqual((fruit["x"], fruit["y"]),
                            (existing_fruit["x"], existing_fruit["y"]))

    def test_start_requires_two_living_players_in_waiting_room(self):
        server.game_state["players"][1] = {"alive": True, "body": []}
        self.assertFalse(server.can_start_game())

        server.game_state["players"][2] = {"alive": True, "body": []}
        self.assertTrue(server.can_start_game())

        server.game_state["status"] = "finished"
        self.assertFalse(server.can_start_game())


if __name__ == "__main__":
    unittest.main()
