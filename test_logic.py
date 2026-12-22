"""Тесты игровой логики из logic.py. Запуск: python -m unittest -v."""

from __future__ import annotations

import math
import unittest

from logic import (
    BallAbsorbed,
    BallDeleted,
    BallGame,
    BallSpit,
    BallsMixed,
    Color,
    Rect,
)


class ColorTests(unittest.TestCase):
    def test_primary_colors_give_secondary_colors(self) -> None:
        self.assertEqual(Color.RED.mix(Color.GREEN), Color.YELLOW)
        self.assertEqual(Color.GREEN.mix(Color.BLUE), Color.CYAN)
        self.assertEqual(Color.RED.mix(Color.BLUE), Color.MAGENTA)

    def test_mixing_is_symmetric(self) -> None:
        first = Color(200, 40, 10)
        second = Color(30, 180, 90)
        self.assertEqual(first.mix(second), second.mix(first))

    def test_white_is_bad_result_and_absorbs_other_colors(self) -> None:
        self.assertEqual(Color.RED.mix(Color.CYAN), Color.WHITE)
        self.assertEqual(Color.YELLOW.mix(Color.BLUE), Color.WHITE)
        for color in (Color.RED, Color.BLACK, Color.ORANGE, Color(12, 34, 56)):
            self.assertEqual(Color.WHITE.mix(color), Color.WHITE)
            self.assertEqual(color.mix(Color.WHITE), Color.WHITE)
        self.assertTrue(Color.WHITE.is_white)
        self.assertTrue(Color(245, 250, 240).is_white)
        self.assertFalse(Color.YELLOW.is_white)
        self.assertFalse(Color(239, 255, 255).is_white)

    def test_equal_colors_do_not_change(self) -> None:
        # Без отдельного правила оранжевый + оранжевый стал бы жёлтым.
        self.assertEqual(Color.ORANGE.mix(Color.ORANGE), Color.ORANGE)
        self.assertEqual(Color(255, 100, 50).mix(Color(255, 100, 50)), Color(255, 100, 50))
        self.assertEqual(Color.BLACK.mix(Color.BLACK), Color.BLACK)

    def test_black_is_neutral(self) -> None:
        self.assertEqual(Color.BLACK.mix(Color.RED), Color.RED)
        self.assertEqual(Color.ORANGE.mix(Color.BLACK), Color.ORANGE)

    def test_channels_are_clipped_to_255(self) -> None:
        self.assertEqual(Color(200, 100, 50).mix(Color(100, 200, 50)), Color(255, 255, 100))

    def test_hex_round_trip(self) -> None:
        color = Color.from_hex("#1a2B3c")
        self.assertEqual(color, Color(26, 43, 60))
        self.assertEqual(color.hex, "#1a2b3c")
        self.assertEqual(Color.from_hex("ff0080"), Color(255, 0, 128))
        with self.assertRaises(ValueError):
            Color.from_hex("#fff")
        with self.assertRaises(ValueError):
            Color.from_hex("#gggggg")

    def test_invalid_channels(self) -> None:
        with self.assertRaises(ValueError):
            Color(256, 0, 0)
        with self.assertRaises(ValueError):
            Color(0, -1, 0)
        with self.assertRaises(TypeError):
            Color(1.5, 0, 0)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            Color(True, 0, 0)  # type: ignore[arg-type]


class RectTests(unittest.TestCase):
    def test_contains_includes_borders(self) -> None:
        rect = Rect(10, 20, 30, 40)
        for point in ((10, 20), (40, 20), (10, 60), (40, 60), (25, 40)):
            self.assertTrue(rect.contains(*point), point)
        for point in ((9.99, 40), (40.01, 40), (25, 19.99), (25, 60.01)):
            self.assertFalse(rect.contains(*point), point)

    def test_invalid_rect(self) -> None:
        with self.assertRaises(ValueError):
            Rect(0, 0, 0, 10)
        with self.assertRaises(ValueError):
            Rect(0, 0, math.nan, 10)


class MovementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.game = BallGame(400, 300)

    def test_ball_moves_linearly(self) -> None:
        ball = self.game.spawn_ball(50, 100, Color.RED, radius=10, velocity=(60, -20))
        self.game.update(1.0)
        self.assertAlmostEqual(ball.x, 110.0)
        self.assertAlmostEqual(ball.y, 80.0)
        self.assertEqual((ball.vx, ball.vy), (60.0, -20.0))
        self.assertAlmostEqual(self.game.time, 1.0)

    def test_ball_bounces_from_right_wall(self) -> None:
        ball = self.game.spawn_ball(390, 100, Color.RED, radius=10, velocity=(100, 0))
        self.game.update(0.5)
        # Старт у самой стены с направлением наружу — эквивалент отскока в t=0.
        self.assertAlmostEqual(ball.x, 340.0)
        self.assertEqual(ball.vx, -100.0)
        self.assertEqual(ball.vy, 0.0)

    def test_ball_bounces_from_all_walls_and_keeps_speed(self) -> None:
        ball = self.game.spawn_ball(
            30, 30, Color.BLUE, radius=5, velocity=(-120, -90)
        )
        for _ in range(300):
            self.game.update(1 / 60)
            self.assertGreaterEqual(ball.x, ball.radius - 1e-9)
            self.assertLessEqual(ball.x, self.game.width - ball.radius + 1e-9)
            self.assertGreaterEqual(ball.y, ball.radius - 1e-9)
            self.assertLessEqual(ball.y, self.game.height - ball.radius + 1e-9)
        self.assertAlmostEqual(math.hypot(ball.vx, ball.vy), 150.0, places=6)

    def test_zero_dt_changes_nothing(self) -> None:
        ball = self.game.spawn_ball(50, 100, Color.RED, velocity=(60, 0))
        self.game.update(0.0)
        self.assertEqual((ball.x, ball.y), (50.0, 100.0))
        self.assertEqual(self.game.time, 0.0)

    def test_invalid_dt(self) -> None:
        for value in (-0.1, math.nan, math.inf):
            with self.assertRaises(ValueError):
                self.game.update(value)
        with self.assertRaises(TypeError):
            self.game.update("0.1")  # type: ignore[arg-type]

    def test_spawn_fits_ball_into_field(self) -> None:
        ball = self.game.spawn_ball(-50, 1000, Color.RED, radius=10)
        self.assertEqual((ball.x, ball.y), (10.0, 290.0))
        with self.assertRaises(ValueError):
            self.game.spawn_ball(100, 100, Color.RED, radius=151)

    def test_spawn_assigns_unique_ids(self) -> None:
        first = self.game.spawn_ball(50, 50, Color.RED, radius=5)
        second = self.game.spawn_ball(100, 50, Color.RED, radius=5)
        self.assertEqual((first.id, second.id), (1, 2))

    def test_default_trash_zone_does_not_touch_wall_paths(self) -> None:
        ball = self.game.spawn_ball(390, 290, Color.RED, radius=10, velocity=(0, -30))
        self.game.update(1.0)
        self.assertIn(ball, self.game.balls)
        self.assertNotIn(ball, self.game.inventory)


class MixingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.game = BallGame(500, 300)

    def test_touching_balls_mix_and_do_not_repel(self) -> None:
        first = self.game.spawn_ball(100, 100, Color.RED, radius=10, velocity=(40, 0))
        second = self.game.spawn_ball(130, 100, Color.GREEN, radius=10, velocity=(-40, 0))

        self.game.update(0.5)

        # Шарики прошли сквозь друг друга, скорости не изменились.
        self.assertGreater(first.x, second.x)
        self.assertEqual((first.vx, first.vy), (40.0, 0.0))
        self.assertEqual((second.vx, second.vy), (-40.0, 0.0))
        self.assertEqual(first.color, Color.YELLOW)
        self.assertEqual(second.color, Color.YELLOW)

        events = self.game.drain_events()
        mixed = [event for event in events if isinstance(event, BallsMixed)]
        self.assertEqual(len(mixed), 1)
        self.assertEqual(mixed[0].ball_ids, (first.id, second.id))
        self.assertEqual(mixed[0].color, Color.YELLOW)

    def test_repeated_touching_does_not_remix_or_spam_events(self) -> None:
        first = self.game.spawn_ball(100, 100, Color.RED, radius=10)
        second = self.game.spawn_ball(110, 100, Color.GREEN, radius=10)
        for _ in range(10):
            self.game.update(1 / 60)
        self.assertEqual(first.color, Color.YELLOW)
        self.assertEqual(second.color, Color.YELLOW)
        events = self.game.drain_events()
        self.assertEqual(sum(isinstance(event, BallsMixed) for event in events), 1)
        self.assertIsInstance(events[0], BallsMixed)

    def test_touching_chain_mixes_as_one_group(self) -> None:
        first = self.game.spawn_ball(100, 100, Color.RED, radius=10)
        second = self.game.spawn_ball(119, 100, Color.GREEN, radius=10)
        third = self.game.spawn_ball(138, 100, Color.BLUE, radius=10)

        self.game.update(1 / 60)

        for ball in (first, second, third):
            self.assertEqual(ball.color, Color.WHITE)
            self.assertTrue(ball.color.is_white)
        mixed_events = [e for e in self.game.drain_events() if isinstance(e, BallsMixed)]
        self.assertEqual(len(mixed_events), 1)
        self.assertEqual(mixed_events[0].ball_ids, (1, 2, 3))
        self.assertEqual(mixed_events[0].color, Color.WHITE)

    def test_only_touching_balls_are_affected(self) -> None:
        first = self.game.spawn_ball(100, 100, Color.RED, radius=10)
        second = self.game.spawn_ball(119, 100, Color.GREEN, radius=10)
        far = self.game.spawn_ball(250, 100, Color.BLUE, radius=10)

        self.game.update(1 / 60)

        self.assertEqual(first.color, Color.YELLOW)
        self.assertEqual(second.color, Color.YELLOW)
        self.assertEqual(far.color, Color.BLUE)

    def test_exact_tangency_counts_as_touch(self) -> None:
        first = self.game.spawn_ball(100, 100, Color.RED, radius=10)
        second = self.game.spawn_ball(120, 100, Color.GREEN, radius=10)
        self.game.update(1 / 60)
        self.assertEqual(first.color, Color.YELLOW)
        self.assertEqual(second.color, Color.YELLOW)

    def test_new_touch_after_separation_mixes_again(self) -> None:
        first = self.game.spawn_ball(100, 100, Color.RED, radius=10)
        second = self.game.spawn_ball(119, 100, Color.GREEN, radius=10)
        self.game.update(1 / 60)
        self.assertEqual(first.color, Color.YELLOW)
        self.game.drain_events()

        # Развели шарики, затем покрасили в новые цвета и свели снова.
        second.x = 160
        self.game.update(1 / 60)
        self.assertEqual(self.game.drain_events(), [])
        first.color = Color.CYAN
        second.color = Color.RED
        second.x = 119
        self.game.update(1 / 60)

        self.assertEqual(first.color, Color.WHITE)
        self.assertEqual(second.color, Color.WHITE)
        mixed = [e for e in self.game.drain_events() if isinstance(e, BallsMixed)]
        self.assertEqual(len(mixed), 1)
        self.assertEqual(mixed[0].color, Color.WHITE)

    def test_fast_ball_does_not_tunnel_through_another_ball(self) -> None:
        fast = self.game.spawn_ball(20, 100, Color.RED, radius=1, velocity=(10000, 0))
        slow = self.game.spawn_ball(100, 100, Color.GREEN, radius=1)
        self.game.update(0.03)
        self.assertGreater(fast.x, slow.x)
        self.assertEqual(fast.color, Color.YELLOW)
        self.assertEqual(slow.color, Color.YELLOW)


class SuctionTests(unittest.TestCase):
    def make_game(self, **kwargs: object) -> BallGame:
        return BallGame(1000, 700, **kwargs)  # type: ignore[arg-type]

    def test_ball_within_radius_is_absorbed(self) -> None:
        game = self.make_game()
        ball = game.spawn_ball(450, 500, Color.RED, radius=10)
        game.set_pointer(500, 500)
        game.start_suction()

        for _ in range(120):
            game.update(1 / 60)

        self.assertEqual(game.balls, [])
        self.assertEqual(game.inventory, [ball])
        self.assertEqual((ball.x, ball.y), (500.0, 500.0))
        self.assertEqual((ball.vx, ball.vy), (0.0, 0.0))
        events = game.drain_events()
        absorbed = [e for e in events if isinstance(e, BallAbsorbed)]
        self.assertEqual(absorbed, [BallAbsorbed(ball_id=ball.id, color=Color.RED)])

    def test_ball_outside_radius_is_not_affected(self) -> None:
        game = self.make_game(suction_radius=50)
        ball = game.spawn_ball(100, 100, Color.RED, radius=10)
        game.set_pointer(500, 500)
        game.start_suction()
        game.update(1.0)
        self.assertEqual(game.balls, [ball])
        self.assertEqual(game.inventory, [])
        self.assertEqual((ball.x, ball.y, ball.vx, ball.vy), (100.0, 100.0, 0.0, 0.0))

    def test_suction_pulls_towards_pointer(self) -> None:
        game = self.make_game()
        ball = game.spawn_ball(430, 500, Color.RED, radius=10)
        game.set_pointer(500, 500)
        game.start_suction()
        game.update(0.05)
        self.assertGreater(ball.vx, 0.0)
        self.assertGreater(ball.x, 430.0)

    def test_stop_suction_stops_capturing(self) -> None:
        game = self.make_game()
        ball = game.spawn_ball(470, 500, Color.RED, radius=10)
        game.set_pointer(500, 500)
        game.start_suction()
        game.stop_suction()
        game.update(1.0)
        self.assertEqual(game.balls, [ball])
        self.assertEqual(game.inventory, [])
        self.assertEqual((ball.vx, ball.vy), (0.0, 0.0))

    def test_inventory_capacity_limits_absorption(self) -> None:
        game = self.make_game(inventory_capacity=1)
        first = game.spawn_ball(495, 500, Color.RED, radius=10)
        second = game.spawn_ball(496, 500, Color.GREEN, radius=10)
        game.set_pointer(500, 500)
        game.start_suction()

        game.update(0.1)
        self.assertEqual(game.inventory, [first])
        self.assertIn(second, game.balls)

        # В инвентаре нет места: второй шарик больше не притягивается.
        game.update(0.5)
        self.assertEqual(game.inventory, [first])
        self.assertEqual(len(game.balls), 1)
        self.assertIn(second, game.balls)

        # Освободили место выплёвыванием — всасывание снова работает и
        # забирает второй шарик. Первый к этому моменту уже вне радиуса.
        popped = game.spit((1, 0))
        self.assertIs(popped, first)
        game.update(1.0)
        self.assertEqual(game.inventory, [second])
        self.assertEqual(game.balls, [first])

    def test_suction_steers_ball_against_its_velocity(self) -> None:
        game = self.make_game()
        ball = game.spawn_ball(480, 500, Color.RED, radius=10, velocity=(300, 0))
        game.set_pointer(500, 500)
        game.start_suction()
        for _ in range(180):
            game.update(1 / 60)
            if ball in game.inventory:
                break
        self.assertIn(ball, game.inventory)

    def test_fast_ball_cannot_jump_over_pointer(self) -> None:
        game = self.make_game(capture_distance=10, suction_radius=140)
        ball = game.spawn_ball(100, 500, Color.RED, radius=1, velocity=(10000, 0))
        game.set_pointer(200, 500)
        game.start_suction()
        game.update(0.02)
        self.assertIn(ball, game.inventory)


class SpitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.game = BallGame(1000, 700)
        self.game.set_pointer(500, 500)
        self.ball = self.game.spawn_ball(500, 500, Color.ORANGE, radius=10)
        self.game.start_suction()
        self.game.update(1 / 60)
        self.game.stop_suction()
        self.game.drain_events()
        self.assertIn(self.ball, self.game.inventory)

    def test_spit_returns_last_inventory_ball(self) -> None:
        first = self.ball
        second = self.game.spawn_ball(500, 500, Color.CYAN, radius=12)
        # Отдельно кладём второй шарик в инвентарь тем же способом.
        self.game.start_suction()
        self.game.update(1 / 60)
        self.game.stop_suction()
        self.assertIn(second, self.game.inventory)
        self.game.drain_events()

        popped = self.game.spit((0, -1))

        self.assertIs(popped, second)
        self.assertEqual(self.game.inventory, [first])
        self.assertIn(second, self.game.balls)
        self.assertEqual((second.x, second.y), (500.0, 500.0))
        self.assertAlmostEqual(second.vx, 0.0)
        self.assertAlmostEqual(second.vy, -480.0)
        events = self.game.drain_events()
        self.assertEqual(events, [BallSpit(ball_id=second.id, color=Color.CYAN)])

    def test_spit_into_empty_inventory_returns_none(self) -> None:
        self.assertIsNotNone(self.game.spit((0, -1)))
        self.assertIsNone(self.game.spit((0, -1)))

    def test_spit_direction_is_normalized(self) -> None:
        ball = self.game.spit((3, 4))
        assert ball is not None
        self.assertAlmostEqual(ball.vx, 480.0 * 0.6)
        self.assertAlmostEqual(ball.vy, 480.0 * 0.8)

    def test_spit_without_direction_uses_pointer_movement(self) -> None:
        game = BallGame(1000, 700)
        game.set_pointer(500, 500)
        game.set_pointer(500, 550)  # движение вниз
        ball = game.spawn_ball(500, 550, Color.RED, radius=10)
        game.start_suction()
        game.update(1 / 60)
        game.stop_suction()
        self.assertIn(ball, game.inventory)

        popped = game.spit()
        assert popped is not None
        self.assertAlmostEqual(popped.vx, 0.0)
        self.assertAlmostEqual(popped.vy, 480.0)

    def test_spit_default_direction_is_up(self) -> None:
        game = BallGame(1000, 700)
        ball = game.spawn_ball(500, 350, Color.RED, radius=10)
        game.start_suction()
        game.update(1 / 60)
        game.stop_suction()
        self.assertEqual(game.inventory, [ball])
        popped = game.spit()
        assert popped is not None
        self.assertAlmostEqual(popped.vx, 0.0)
        self.assertAlmostEqual(popped.vy, -480.0)

    def test_spit_with_zero_direction_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.game.spit((0, 0))
        self.assertEqual(len(self.game.inventory), 1)

    def test_spit_at_edge_is_clamped_into_field(self) -> None:
        self.game.set_pointer(0, 0)
        ball = self.game.spit((1, 0))
        assert ball is not None
        self.assertEqual((ball.x, ball.y), (ball.radius, ball.radius))
        self.game.update(0.1)
        self.assertGreaterEqual(ball.x, ball.radius)
        self.assertGreaterEqual(ball.y, ball.radius)

    def test_spat_ball_is_temporarily_immune_to_suction(self) -> None:
        game = BallGame(1000, 700, spit_speed=200.0, spit_suction_delay=0.35)
        game.set_pointer(500, 500)
        ball = game.spawn_ball(500, 500, Color.RED, radius=10)
        game.start_suction()
        game.update(1 / 60)
        self.assertEqual(game.inventory, [ball])

        # Всасывание не отпущено: сразу после выплёвывания шарик не вернётся.
        popped = game.spit((0, -1))
        self.assertIs(popped, ball)
        game.update(0.2)
        self.assertEqual(game.inventory, [])
        self.assertIn(ball, game.balls)
        self.assertAlmostEqual(ball.y, 460.0)

        # Защита закончилась, шарик всё ещё в радиусе — его снова всасывает.
        for _ in range(30):
            game.update(1 / 60)
            if ball in game.inventory:
                break
        self.assertIn(ball, game.inventory)
        self.assertEqual(game.balls, [])

    def test_spit_immunity_works_with_large_update_step(self) -> None:
        game = BallGame(1000, 700, inventory_capacity=1)
        first = game.spawn_ball(495, 500, Color.RED, radius=10)
        second = game.spawn_ball(496, 500, Color.GREEN, radius=10)
        game.set_pointer(500, 500)
        game.start_suction()
        game.update(0.1)
        self.assertEqual(game.inventory, [first])

        popped = game.spit((1, 0))
        self.assertIs(popped, first)
        # Всасывание не отпущено, но за один большой шаг шарик не должен
        # вернуться в инвентарь мгновенно: сначала всасывается второй шарик.
        game.update(1.0)
        self.assertEqual(game.inventory, [second])
        self.assertEqual(game.balls, [first])

    def test_spit_without_suction_flies_freely(self) -> None:
        ball = self.game.spit((1, 0))
        assert ball is not None
        self.game.update(0.5)
        self.assertAlmostEqual(ball.x, 740.0)
        self.assertAlmostEqual(ball.y, 500.0)
        self.assertEqual(self.game.inventory, [])


class TrashZoneTests(unittest.TestCase):
    def test_ball_is_deleted_when_center_enters_zone(self) -> None:
        game = BallGame(400, 300)
        game.set_trash_zone(Rect(300, 200, 80, 80))
        ball = game.spawn_ball(290, 240, Color.PURPLE, radius=5, velocity=(100, 0))

        game.update(0.05)
        self.assertIn(ball, game.balls)
        self.assertEqual(game.drain_events(), [])

        game.update(0.1)
        self.assertEqual(game.balls, [])
        self.assertEqual(game.drain_events(), [BallDeleted(ball_id=ball.id, color=Color.PURPLE)])

    def test_ball_whose_edge_only_touches_zone_is_kept(self) -> None:
        game = BallGame(400, 300)
        game.set_trash_zone(Rect(300, 200, 50, 50))
        # Центр в (290, 225): левый край шарика касается зоны, но центр — нет.
        ball = game.spawn_ball(290, 225, Color.RED, radius=10)
        game.update(1 / 60)
        self.assertIn(ball, game.balls)
        self.assertEqual(game.balls[0].color, Color.RED)

    def test_ball_spawned_in_zone_is_deleted_on_next_update(self) -> None:
        game = BallGame(400, 300)
        game.set_trash_zone(Rect(300, 200, 80, 80))
        ball = game.spawn_ball(340, 240, Color.RED, radius=5)
        game.update(1 / 60)
        self.assertNotIn(ball, game.balls)
        self.assertEqual(game.balls, [])

    def test_trash_zone_can_be_reset_to_default(self) -> None:
        game = BallGame(400, 300)
        default_zone = game.trash_zone
        game.set_trash_zone(Rect(10, 10, 50, 50))
        self.assertEqual(game.trash_zone, Rect(10, 10, 50, 50))
        self.assertEqual(game.set_trash_zone(None), default_zone)
        self.assertEqual(game.trash_zone, default_zone)

    def test_invalid_trash_zone_is_rejected(self) -> None:
        game = BallGame(400, 300)
        with self.assertRaises(ValueError):
            game.set_trash_zone(Rect(350, 250, 60, 60))
        with self.assertRaises(ValueError):
            game.set_trash_zone(Rect(-1, 0, 50, 50))
        with self.assertRaises(TypeError):
            BallGame(400, 300, trash_zone=(0, 0, 10, 10))  # type: ignore[arg-type]

    def test_spit_into_trash_zone_deletes_ball(self) -> None:
        game = BallGame(1000, 700, spit_speed=500.0, spit_suction_delay=0.0)
        zone = Rect(800, 500, 100, 100)
        game.set_trash_zone(zone)
        game.set_pointer(500, 550)
        ball = game.spawn_ball(500, 550, Color.BLUE, radius=10)
        game.start_suction()
        game.update(1 / 60)
        game.stop_suction()
        self.assertEqual(game.inventory, [ball])

        # Целимся вправо-вниз, чтобы шарик попал в зону.
        game.set_pointer(900, 550)
        popped = game.spit((1, 0))
        self.assertIs(popped, ball)
        game.update(1.0)
        self.assertEqual(game.balls, [])
        self.assertEqual(game.inventory, [])
        deleted = [e for e in game.drain_events() if isinstance(e, BallDeleted)]
        self.assertEqual(deleted, [BallDeleted(ball_id=ball.id, color=Color.BLUE)])

    def test_sucked_ball_does_not_create_deletion_event(self) -> None:
        game = BallGame(400, 300, suction_speed=600.0)
        game.set_trash_zone(Rect(300, 200, 80, 80))
        # Курсор внутри зоны удаления, шарик стартует снаружи. Всасывание
        # срабатывает раньше, чем центр шарика успевает войти в зону.
        game.set_pointer(301, 250)
        ball = game.spawn_ball(285, 250, Color.RED, radius=5, velocity=(100, 0))
        game.start_suction()
        for _ in range(120):
            game.update(1 / 60)
            if ball in game.inventory:
                break
        self.assertIn(ball, game.inventory)
        deleted = [e for e in game.drain_events() if isinstance(e, BallDeleted)]
        self.assertEqual(deleted, [])


class EventAndStateTests(unittest.TestCase):
    def test_drain_events_returns_and_clears_queue(self) -> None:
        game = BallGame(500, 300)
        first = game.spawn_ball(100, 100, Color.RED, radius=10)
        second = game.spawn_ball(110, 100, Color.GREEN, radius=10)
        game.update(1 / 60)
        events = game.drain_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].ball_ids, (first.id, second.id))
        self.assertEqual(game.drain_events(), [])

    def test_set_pointer_clamps_to_screen(self) -> None:
        game = BallGame(500, 300)
        game.set_pointer(-100, 1000)
        self.assertEqual((game.pointer_x, game.pointer_y), (0.0, 300.0))

    def test_constructor_validates_settings(self) -> None:
        with self.assertRaises(ValueError):
            BallGame(0, 300)
        with self.assertRaises(ValueError):
            BallGame(500, -1)
        with self.assertRaises(ValueError):
            BallGame(500, 300, inventory_capacity=0)
        with self.assertRaises(TypeError):
            BallGame(500, 300, inventory_capacity=1.5)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            BallGame(500, 300, suction_radius=0)
        with self.assertRaises(ValueError):
            BallGame(500, 300, capture_distance=-1)
        with self.assertRaises(ValueError):
            BallGame(500, 300, spit_suction_delay=-0.1)
        with self.assertRaises(ValueError):
            BallGame(500, 300, spit_speed=math.inf)

    def test_deleted_and_stored_ids_are_not_reused(self) -> None:
        game = BallGame(400, 300)
        game.set_trash_zone(Rect(300, 200, 80, 80))
        first = game.spawn_ball(340, 240, Color.RED, radius=5)
        game.update(1 / 60)
        self.assertNotIn(first, game.balls)
        second = game.spawn_ball(50, 50, Color.GREEN, radius=5)
        self.assertEqual(second.id, first.id + 1)


if __name__ == "__main__":
    unittest.main()
