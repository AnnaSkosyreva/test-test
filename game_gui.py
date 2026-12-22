"""Графический интерфейс игры про шарики на основе logic.py.

Модуль только рисует состояние BallGame и передаёт ему действия мыши:
вся физика, всасывание, смешивание цветов и зона удаления остаются в logic.py.

Запуск (из папки test-test):
    python game_gui.py
"""

from __future__ import annotations

import math
import random
import time
import tkinter as tk

from logic import (
    BallAbsorbed,
    BallDeleted,
    BallGame,
    BallSpit,
    BallsMixed,
    Color,
)

# ---------------------------------------------------------------------------
# Настройки игры (меняются в начале кода)
# ---------------------------------------------------------------------------

START_BALL_COUNT = 24        # стартовое количество шариков на поле
FIELD_WIDTH = 1100           # ширина игрового поля, px
FIELD_HEIGHT = 680           # высота игрового поля, px

BALL_RADIUS_RANGE = (14.0, 24.0)   # разброс радиусов шариков
BALL_SPEED_RANGE = (70.0, 170.0)   # разброс начальных скоростей, px/с
SPIT_REPEAT_INTERVAL = 0.18        # автоповтор выплёвывания при удержании ПКМ, с
MAX_DT = 0.05                      # ограничение шага симуляции после подвисаний, с
FRAME_DELAY_MS = 15                # пауза между кадрами, мс (~60 кадров/с)

START_COLORS = [
    Color.RED,
    Color.GREEN,
    Color.BLUE,
    Color.YELLOW,
    Color.ORANGE,
    Color.PURPLE,
    Color.PINK,
    Color.CYAN,
]

# ---------------------------------------------------------------------------
# Оформление
# ---------------------------------------------------------------------------

FONT_MAIN = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI", 10, "bold")
FONT_SMALL = ("Segoe UI", 9)
FONT_LARGE = ("Segoe UI", 26, "bold")
FONT_HINT = ("Segoe UI", 10)

PANEL_X = 14
PANEL_Y = 12
PANEL_W = 560
PANEL_H = 86

FX_TAG = "fx"
OVERLAY_TAG = "overlay"


def darker_outline(color: Color) -> str:
    """Цвет обводки: заметно темнее заливки, чтобы шарик читался на белом."""
    r, g, b = color.rgb
    if min(r, g, b) >= 200:  # почти белый шарик
        return "#8a8f98"
    return f"#{int(r * 0.55):02x}{int(g * 0.55):02x}{int(b * 0.55):02x}"


def stroke_color(color: Color) -> Color:
    """Цвет для эффектов: белый на белом фоне заменяем серым."""
    if min(color.rgb) >= 215:
        return Color(107, 114, 128)
    return color


def lighten(color: Color, t: float) -> str:
    """Осветляет цвет к белому на долю t (0..1) — имитация затухания."""
    t = min(1.0, max(0.0, t))
    r = int(color.r + (255 - color.r) * t)
    g = int(color.g + (255 - color.g) * t)
    b = int(color.b + (255 - color.b) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


class GameWindow:
    """Окно игры: холст, обработка мыши и отрисовка кадров."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Шарики — смешивание цветов")
        self.root.resizable(False, False)

        self.canvas = tk.Canvas(
            root,
            width=FIELD_WIDTH,
            height=FIELD_HEIGHT,
            bg="#ffffff",
            highlightthickness=0,
        )
        self.canvas.pack()

        self.game = BallGame(FIELD_WIDTH, FIELD_HEIGHT)
        self.aim = (0.0, -1.0)  # направление выплёвывания
        self.left_down = False
        self.right_down = False
        self.paused = False

        self.last_raw_x = FIELD_WIDTH / 2.0
        self.last_raw_y = FIELD_HEIGHT / 2.0
        self.pointer_known = False

        self.sprites: dict[int, dict] = {}
        self.effects: list[dict] = []
        self.stats = {"mixed": 0, "absorbed": 0, "deleted": 0, "spit": 0}
        self.inventory_signature: tuple | None = None
        self.next_spit_time = 0.0

        self._draw_trash_zone()
        self._build_overlay()
        self._spawn_initial_balls()
        self._bind_events()

        self.last_tick = time.perf_counter()
        self.root.after(FRAME_DELAY_MS, self._tick)

    # ------------------------------------------------------------------
    # Старт и перезапуск
    # ------------------------------------------------------------------

    def _spawn_initial_balls(self) -> None:
        """Раскладывает стартовые шарики без наложений, чтобы цвета не
        смешались сразу в первом же кадре."""
        rng = random.Random()
        placed: list[tuple[float, float, float]] = []
        attempts = 0
        limit = 6000

        while len(placed) < START_BALL_COUNT and attempts < limit:
            attempts += 1
            radius = rng.uniform(*BALL_RADIUS_RANGE)
            x = rng.uniform(radius + 12, FIELD_WIDTH - radius - 12)
            y = rng.uniform(radius + 12, FIELD_HEIGHT - radius - 12)

            if self.game.trash_zone.contains(x, y):
                continue
            too_close = False
            for other_x, other_y, other_r in placed:
                if math.hypot(x - other_x, y - other_y) < radius + other_r + 18:
                    too_close = True
                    break
            if too_close:
                continue

            angle = rng.uniform(0.0, math.tau)
            speed = rng.uniform(*BALL_SPEED_RANGE)
            self.game.spawn_ball(
                x,
                y,
                rng.choice(START_COLORS),
                radius=radius,
                velocity=(math.cos(angle) * speed, math.sin(angle) * speed),
            )
            placed.append((x, y, radius))

        # Если места для всех не хватило — досыпаем без проверки наложений.
        while len(placed) < START_BALL_COUNT:
            radius = rng.uniform(*BALL_RADIUS_RANGE)
            x = rng.uniform(radius + 12, FIELD_WIDTH - radius - 12)
            y = rng.uniform(radius + 12, FIELD_HEIGHT - radius - 12)
            if self.game.trash_zone.contains(x, y):
                continue
            angle = rng.uniform(0.0, math.tau)
            speed = rng.uniform(*BALL_SPEED_RANGE)
            self.game.spawn_ball(
                x,
                y,
                rng.choice(START_COLORS),
                radius=radius,
                velocity=(math.cos(angle) * speed, math.sin(angle) * speed),
            )
            placed.append((x, y, radius))

    def _restart(self) -> None:
        """Сбрасывает игру к начальному состоянию."""
        self.game = BallGame(FIELD_WIDTH, FIELD_HEIGHT)
        if self.pointer_known:
            self.game.set_pointer(self.last_raw_x, self.last_raw_y)

        for sprite in self.sprites.values():
            self.canvas.delete(sprite["body"])
            self.canvas.delete(sprite["highlight"])
        self.sprites.clear()
        self.effects.clear()
        self.canvas.delete(FX_TAG)
        self.canvas.delete("chips")

        self.aim = (0.0, -1.0)
        self.left_down = False
        self.right_down = False
        self.paused = False
        self.stats = {"mixed": 0, "absorbed": 0, "deleted": 0, "spit": 0}
        self.inventory_signature = None
        self._set_pause_label(False)
        self._spawn_initial_balls()

    # ------------------------------------------------------------------
    # Постоянные элементы интерфейса
    # ------------------------------------------------------------------

    def _draw_trash_zone(self) -> None:
        """Рисует зону удаления ровно по координатам из BallGame."""
        zone = self.game.trash_zone
        self.canvas.create_rectangle(
            zone.left, zone.top, zone.right, zone.bottom,
            fill="#fff1f2", outline="#ef4444", width=2, dash=(7, 4),
            tags=("zone",),
        )
        self.canvas.create_rectangle(
            zone.left + 5, zone.top + 5, zone.right - 5, zone.bottom - 5,
            outline="#fca5a5", width=1, dash=(2, 3),
            tags=("zone",),
        )
        self.canvas.create_text(
            (zone.left + zone.right) / 2, (zone.top + zone.bottom) / 2,
            text="УДАЛИТЬ", fill="#dc2626", font=("Segoe UI", 9, "bold"),
            tags=("zone",),
        )

    def _build_overlay(self) -> None:
        """Панель статистики, подсказки, курсор, эффект всасывания, пауза."""
        c = self.canvas

        # Панель статистики в левом верхнем углу.
        c.create_rectangle(
            PANEL_X, PANEL_Y, PANEL_X + PANEL_W, PANEL_Y + PANEL_H,
            fill="#ffffff", outline="#e5e7eb", width=1, tags=(OVERLAY_TAG,),
        )
        self.stats_text = c.create_text(
            PANEL_X + 12, PANEL_Y + 18,
            anchor="w", text="", fill="#111827", font=FONT_BOLD,
            tags=(OVERLAY_TAG,),
        )
        c.create_text(
            PANEL_X + 12, PANEL_Y + 50,
            anchor="w", text="В инвентаре:", fill="#4b5563", font=FONT_SMALL,
            tags=(OVERLAY_TAG,),
        )

        # Подсказка внизу слева.
        c.create_text(
            16, FIELD_HEIGHT - 12,
            anchor="sw", fill="#6b7280", font=FONT_HINT,
            text="ЛКМ удерживать — всасывать  ·  ПКМ — выпустить шарик  ·  "
                 "Пробел — пауза  ·  R — заново",
            tags=(OVERLAY_TAG,),
        )

        # Большая надпись «ПАУЗА».
        self.pause_box = c.create_rectangle(
            0, 0, 0, 0, fill="#ffffff", outline="#e5e7eb", width=1,
            state="hidden", tags=(OVERLAY_TAG,),
        )
        self.pause_text = c.create_text(
            FIELD_WIDTH / 2, FIELD_HEIGHT / 2,
            text="ПАУЗА\nПробел — продолжить",
            fill="#111827", font=FONT_LARGE, justify="center",
            state="hidden", tags=(OVERLAY_TAG,),
        )

        # Радиус всасывания вокруг курсора.
        self.suction_ring = c.create_oval(
            0, 0, 0, 0, outline="#3b82f6", width=2, dash=(6, 5),
            state="hidden", tags=(OVERLAY_TAG,),
        )
        self.capture_ring = c.create_oval(
            0, 0, 0, 0, outline="#93c5fd", width=1,
            state="hidden", tags=(OVERLAY_TAG,),
        )

        # Указатель направления выплёвывания.
        self.aim_line = c.create_line(
            0, 0, 0, 0, fill="#374151", width=2,
            state="hidden", tags=(OVERLAY_TAG,),
        )
        self.aim_head = c.create_polygon(
            0, 0, 0, 0, 0, 0, fill="#374151",
            state="hidden", tags=(OVERLAY_TAG,),
        )

        # Точка курсора.
        self.pointer_dot = c.create_oval(
            0, 0, 0, 0, fill="#9ca3af", outline="", tags=(OVERLAY_TAG,),
        )

        # Счётчик шариков в инвентаре рядом с курсором.
        self.badge_oval = c.create_oval(
            0, 0, 0, 0, fill="#111827", outline="#ffffff", width=2,
            state="hidden", tags=(OVERLAY_TAG,),
        )
        self.badge_text = c.create_text(
            0, 0, text="", fill="#ffffff", font=("Segoe UI", 9, "bold"),
            state="hidden", tags=(OVERLAY_TAG,),
        )

    def _set_pause_label(self, visible: bool) -> None:
        state = "normal" if visible else "hidden"
        if visible:
            cx, cy = FIELD_WIDTH / 2, FIELD_HEIGHT / 2
            self.canvas.coords(self.pause_box, cx - 170, cy - 62, cx + 170, cy + 62)
        self.canvas.itemconfigure(self.pause_box, state=state)
        self.canvas.itemconfigure(self.pause_text, state=state)

    # ------------------------------------------------------------------
    # Ввод
    # ------------------------------------------------------------------

    def _bind_events(self) -> None:
        c = self.canvas
        c.bind("<Motion>", self._on_motion)
        c.bind("<B1-Motion>", self._on_motion)
        c.bind("<B3-Motion>", self._on_motion)
        c.bind("<ButtonPress-1>", self._on_left_press)
        c.bind("<ButtonRelease-1>", self._on_left_release)
        c.bind("<ButtonPress-3>", self._on_right_press)
        c.bind("<ButtonRelease-3>", self._on_right_release)
        self.root.bind("<space>", self._on_space)
        self.root.bind("<r>", self._on_restart_key)
        self.root.bind("<R>", self._on_restart_key)

    def _update_pointer(self, x: float, y: float) -> None:
        """Передаёт курсор в логику и запоминает направление движения."""
        if self.pointer_known:
            dx = x - self.last_raw_x
            dy = y - self.last_raw_y
            length = math.hypot(dx, dy)
            if length > 0.5:
                self.aim = (dx / length, dy / length)
        self.last_raw_x, self.last_raw_y = x, y
        self.pointer_known = True
        self.game.set_pointer(x, y)

    def _on_motion(self, event: tk.Event) -> None:
        self._update_pointer(event.x, event.y)

    def _on_left_press(self, event: tk.Event) -> None:
        self._update_pointer(event.x, event.y)
        self.left_down = True
        self.game.start_suction()

    def _on_left_release(self, _event: tk.Event) -> None:
        self.left_down = False
        self.game.stop_suction()

    def _on_right_press(self, event: tk.Event) -> None:
        self._update_pointer(event.x, event.y)
        # По договорённости из logic.py: ПКМ отпускает всасывание и выплёвывает
        # последний шарик из инвентаря в направлении движения курсора.
        self.game.stop_suction()
        self.left_down = False
        self.right_down = True
        self._try_spit()
        self.next_spit_time = time.perf_counter() + SPIT_REPEAT_INTERVAL

    def _on_right_release(self, _event: tk.Event) -> None:
        self.right_down = False

    def _on_space(self, _event: tk.Event) -> None:
        self.paused = not self.paused
        if self.paused:
            self.game.stop_suction()
            self.left_down = False
            self.right_down = False
        self._set_pause_label(self.paused)

    def _on_restart_key(self, _event: tk.Event) -> None:
        self._restart()

    def _try_spit(self) -> None:
        """Выплёвывает последний шарик из инвентаря, если он не пуст."""
        if self.game.inventory:
            self.game.spit(self.aim)

    # ------------------------------------------------------------------
    # События логики -> визуальные эффекты и счётчики
    # ------------------------------------------------------------------

    def _handle_events(self, snapshot: dict[int, tuple[float, float, float, Color]]) -> None:
        for event in self.game.drain_events():
            if isinstance(event, BallsMixed):
                self.stats["mixed"] += 1
                points = [
                    snapshot[ball_id]
                    for ball_id in event.ball_ids
                    if ball_id in snapshot
                ]
                if not points:
                    continue
                cx = sum(p[0] for p in points) / len(points)
                cy = sum(p[1] for p in points) / len(points)
                reach = max(
                    math.hypot(p[0] - cx, p[1] - cy) + p[2] for p in points
                )
                self.effects.append({
                    "kind": "mix",
                    "x": cx,
                    "y": cy,
                    "r": reach,
                    "color": event.color,
                    "age": 0.0,
                    "life": 0.5,
                })
            elif isinstance(event, BallAbsorbed):
                self.stats["absorbed"] += 1
                radius = snapshot.get(event.ball_id, (0, 0, 18.0, event.color))[2]
                self.effects.append({
                    "kind": "absorb",
                    "x": self.game.pointer_x,
                    "y": self.game.pointer_y,
                    "r": radius,
                    "color": event.color,
                    "age": 0.0,
                    "life": 0.3,
                })
            elif isinstance(event, BallDeleted):
                self.stats["deleted"] += 1
                if event.ball_id in snapshot:
                    bx, by, br, _ = snapshot[event.ball_id]
                else:
                    bx, by, br = self.game.pointer_x, self.game.pointer_y, 18.0
                self.effects.append({
                    "kind": "delete",
                    "x": bx,
                    "y": by,
                    "r": br,
                    "color": event.color,
                    "age": 0.0,
                    "life": 0.45,
                })
            elif isinstance(event, BallSpit):
                self.stats["spit"] += 1
                ball = next(
                    (b for b in self.game.balls if b.id == event.ball_id), None
                )
                if ball is not None:
                    self.effects.append({
                        "kind": "spit",
                        "x": ball.x,
                        "y": ball.y,
                        "r": ball.radius,
                        "color": event.color,
                        "age": 0.0,
                        "life": 0.3,
                    })

    # ------------------------------------------------------------------
    # Главный цикл кадра
    # ------------------------------------------------------------------

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(MAX_DT, max(0.0, now - self.last_tick))
        self.last_tick = now

        if not self.paused:
            snapshot = {
                ball.id: (ball.x, ball.y, ball.radius, ball.color)
                for ball in self.game.balls
            }
            if (
                self.right_down
                and self.game.inventory
                and now >= self.next_spit_time
            ):
                self._try_spit()
                self.next_spit_time = now + SPIT_REPEAT_INTERVAL
            self.game.update(dt)
            self._handle_events(snapshot)

        for effect in self.effects:
            effect["age"] += dt
        self.effects = [e for e in self.effects if e["age"] < e["life"]]

        self._render()
        self.root.after(FRAME_DELAY_MS, self._tick)

    # ------------------------------------------------------------------
    # Отрисовка
    # ------------------------------------------------------------------

    def _sync_ball_sprites(self) -> None:
        """Обновляет кружки шариков, переиспользуя элементы холста."""
        c = self.canvas
        alive: set[int] = set()

        for ball in self.game.balls:
            alive.add(ball.id)
            sprite = self.sprites.get(ball.id)
            if sprite is None:
                body = c.create_oval(0, 0, 0, 0, tags=("ball",))
                highlight = c.create_oval(
                    0, 0, 0, 0, fill="#ffffff", outline="",
                    stipple="gray50", tags=("ball",),
                )
                sprite = {
                    "body": body,
                    "highlight": highlight,
                    "color": ball.color,
                }
                self.sprites[ball.id] = sprite
            elif sprite["color"] != ball.color:
                sprite["color"] = ball.color
                c.itemconfigure(
                    sprite["body"],
                    fill=ball.color.hex,
                    outline=darker_outline(ball.color),
                )

            x, y, r = ball.x, ball.y, ball.radius
            c.coords(sprite["body"], x - r, y - r, x + r, y + r)
            c.itemconfigure(
                sprite["body"],
                fill=ball.color.hex,
                outline=darker_outline(ball.color),
                width=2,
            )
            hr = r * 0.36
            hx = x - r * 0.33
            hy = y - r * 0.33
            c.coords(sprite["highlight"], hx - hr, hy - hr, hx + hr, hy + hr)

        for ball_id in list(self.sprites):
            if ball_id not in alive:
                sprite = self.sprites.pop(ball_id)
                c.delete(sprite["body"])
                c.delete(sprite["highlight"])

    def _draw_effects(self) -> None:
        c = self.canvas
        c.delete(FX_TAG)

        for fx in self.effects:
            progress = fx["age"] / fx["life"]
            eased = 1.0 - (1.0 - progress) ** 2
            x, y, r0 = fx["x"], fx["y"], fx["r"]
            color = stroke_color(fx["color"])

            if fx["kind"] == "mix":
                radius = r0 + 30.0 * eased
                stroke = lighten(color, progress * 0.35)
                width = max(1.0, 4.0 * (1.0 - progress))
                c.create_oval(
                    x - radius, y - radius, x + radius, y + radius,
                    outline=stroke, width=width, tags=(FX_TAG,),
                )
            elif fx["kind"] == "absorb":
                radius = r0 * (1.0 - eased) + 3.0
                stroke = lighten(color, progress * 0.4)
                width = max(1.0, 3.0 * (1.0 - progress) + 1.0)
                c.create_oval(
                    x - radius, y - radius, x + radius, y + radius,
                    outline=stroke, width=width, tags=(FX_TAG,),
                )
            elif fx["kind"] == "spit":
                radius = r0 + 22.0 * eased
                stroke = lighten(color, progress * 0.4)
                width = max(1.0, 3.0 * (1.0 - progress) + 1.0)
                c.create_oval(
                    x - radius, y - radius, x + radius, y + radius,
                    outline=stroke, width=width, tags=(FX_TAG,),
                )
            elif fx["kind"] == "delete":
                radius = r0 + 18.0 * eased
                width = max(1.0, 3.0 * (1.0 - progress) + 1.0)
                c.create_oval(
                    x - radius, y - radius, x + radius, y + radius,
                    outline="#ef4444", width=width, tags=(FX_TAG,),
                )
                c.create_text(
                    x, y, text="×", fill="#ef4444",
                    font=("Segoe UI", 14, "bold"), tags=(FX_TAG,),
                )

    def _draw_inventory_chips(self) -> None:
        inventory = self.game.inventory
        signature = (len(inventory), tuple(ball.color.hex for ball in inventory))
        if signature == self.inventory_signature:
            return
        self.inventory_signature = signature

        c = self.canvas
        c.delete("chips")
        x0 = PANEL_X + 108
        y0 = PANEL_Y + 50
        step = 19
        limit = 20

        if not inventory:
            c.create_text(
                x0, y0, anchor="w", text="пусто", fill="#9ca3af",
                font=FONT_SMALL, tags=(OVERLAY_TAG, "chips"),
            )
            return

        for index, ball in enumerate(inventory[:limit]):
            cx = x0 + index * step
            r = 7
            c.create_oval(
                cx - r, y0 - r, cx + r, y0 + r,
                fill=ball.color.hex, outline=darker_outline(ball.color),
                width=1, tags=(OVERLAY_TAG, "chips"),
            )
        if len(inventory) > limit:
            c.create_text(
                x0 + limit * step, y0, anchor="w",
                text=f"+{len(inventory) - limit}",
                fill="#4b5563", font=FONT_SMALL, tags=(OVERLAY_TAG, "chips"),
            )

    def _update_overlay(self) -> None:
        c = self.canvas

        # Статистика.
        c.itemconfigure(
            self.stats_text,
            text=(
                f"На поле: {len(self.game.balls)}    "
                f"В инвентаре: {len(self.game.inventory)}    "
                f"Смешиваний: {self.stats['mixed']}    "
                f"Удалено: {self.stats['deleted']}"
            ),
        )
        self._draw_inventory_chips()

        px, py = self.game.pointer_x, self.game.pointer_y

        # Радиус всасывания.
        if self.game.suction_active:
            r = self.game.suction_radius
            c.coords(self.suction_ring, px - r, py - r, px + r, py + r)
            c.itemconfigure(self.suction_ring, state="normal")
            cr = self.game.capture_distance
            c.coords(self.capture_ring, px - cr, py - cr, px + cr, py + cr)
            c.itemconfigure(self.capture_ring, state="normal")
            c.coords(self.pointer_dot, px - 5, py - 5, px + 5, py + 5)
            c.itemconfigure(self.pointer_dot, fill="#2563eb")
        else:
            c.itemconfigure(self.suction_ring, state="hidden")
            c.itemconfigure(self.capture_ring, state="hidden")
            c.coords(self.pointer_dot, px - 3, py - 3, px + 3, py + 3)
            c.itemconfigure(self.pointer_dot, fill="#9ca3af")

        # Стрелка направления выплёвывания.
        if self.game.inventory:
            ax, ay = self.aim
            start_x = px + ax * 14
            start_y = py + ay * 14
            end_x = px + ax * 68
            end_y = py + ay * 68
            tip_x = px + ax * 80
            tip_y = py + ay * 80
            perp_x, perp_y = -ay * 6, ax * 6
            c.coords(self.aim_line, start_x, start_y, end_x, end_y)
            c.coords(
                self.aim_head,
                tip_x, tip_y,
                end_x + perp_x, end_y + perp_y,
                end_x - perp_x, end_y - perp_y,
            )
            c.itemconfigure(self.aim_line, state="normal")
            c.itemconfigure(self.aim_head, state="normal")

            # Счётчик возле курсора.
            bx, by = px + 20, py - 20
            c.coords(self.badge_oval, bx - 11, by - 11, bx + 11, by + 11)
            c.coords(self.badge_text, bx, by)
            c.itemconfigure(self.badge_text, text=str(len(self.game.inventory)))
            c.itemconfigure(self.badge_oval, state="normal")
            c.itemconfigure(self.badge_text, state="normal")
        else:
            c.itemconfigure(self.aim_line, state="hidden")
            c.itemconfigure(self.aim_head, state="hidden")
            c.itemconfigure(self.badge_oval, state="hidden")
            c.itemconfigure(self.badge_text, state="hidden")

    def _render(self) -> None:
        self._sync_ball_sprites()
        self._draw_effects()
        self._update_overlay()
        # Эффекты и интерфейс всегда поверх шариков.
        self.canvas.tag_raise(FX_TAG)
        self.canvas.tag_raise(OVERLAY_TAG)


def main() -> None:
    root = tk.Tk()
    # Ставим окно по центру экрана с запасом на заголовок и панель задач.
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    pos_x = max(0, (screen_w - FIELD_WIDTH) // 2)
    pos_y = max(0, (screen_h - FIELD_HEIGHT - 80) // 2)
    root.geometry(f"{FIELD_WIDTH}x{FIELD_HEIGHT}+{pos_x}+{pos_y}")
    GameWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
