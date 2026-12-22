"""Игровая логика игры про шарики.

Модуль не рисует интерфейс и не читает ввод: он хранит состояние игры и
предоставляет методы, которые будущий интерфейс будет вызывать при отрисовке
кадра и действиях пользователя.

Система координат
-----------------
Начало координат ``(0, 0)`` — левый верхний угол экрана. Ось ``X`` направлена
вправо, ось ``Y`` — вниз. Единицы измерения — условные пиксели.

Что умеет модуль
----------------
* Шарики летят с заданной скоростью и упруго отражаются от границ экрана.
* Шарики не отталкиваются друг от друга: при встрече они проходят сквозь друг
  друга, но смешивают цвета.
* Пока включено всасывание (``start_suction`` / ``stop_suction``), шарики
  в радиусе курсора притягиваются к нему. Достигнув курсора, шарик исчезает с
  экрана и попадает в инвентарь.
* Метод ``spit`` выбрасывает последний шарик из инвентаря обратно на экран.
* Шарики, коснувшиеся друг друга, получают общий смешанный цвет. Если касания
  образуют цепочку, смешивается вся группа.
* Шарик, центр которого оказался в зоне удаления, исчезает с экрана.

Правила смешивания цветов
-------------------------
Цвета складываются как свет (аддитивное смешивание RGB) с ограничением каналов
до 255. Поэтому красный + зелёный дают жёлтый, зелёный + синий — голубой,
красный + синий — пурпурный. Сочетание взаимодополняющих цветов или перебор
каналов дают белый цвет — плохой результат. Белый шарик при смешивании с любым
другим остаётся белым.

Одинаковые цвета не меняются при смешивании: два красных шарика остаются
красными. Если в одной группе касаний больше двух шариков, цвета смешиваются
по возрастанию их идентификаторов; результат детерминирован.

Пример использования
--------------------
.. code-block:: python

    from logic import BallGame, Color

    game = BallGame(960, 640)
    game.spawn_ball(200, 300, Color.RED, velocity=(90, 0))
    game.spawn_ball(320, 300, Color.GREEN, velocity=(-90, 0))

    # Левую кнопку мыши удерживают — включаем всасывание.
    game.set_pointer(480, 320)
    game.start_suction()
    game.update(1 / 60)

    # Правую кнопку мыши нажали — отпускаем всасывание и вылёвываем шарик.
    game.stop_suction()
    if game.inventory:
        game.spit((0, -1))

    # События этого кадра: что всосали, смешали или удалили.
    for event in game.drain_events():
        print(event)
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import ClassVar, TypeAlias

__all__ = [
    "Ball",
    "BallAbsorbed",
    "BallDeleted",
    "BallGame",
    "BallSpit",
    "BallsMixed",
    "Color",
    "GameEvent",
    "Rect",
]


# ---------------------------------------------------------------------------
# Вспомогательные функции проверки значений
# ---------------------------------------------------------------------------


def _finite_float(value: float, name: str) -> float:
    """Преобразует число в float и проверяет, что оно конечное."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} должно быть числом")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} должно быть конечным числом")
    return result


def _positive_float(value: float, name: str) -> float:
    """Проверяет, что значение — конечное положительное число."""
    result = _finite_float(value, name)
    if result <= 0.0:
        raise ValueError(f"{name} должно быть больше нуля")
    return result


def _non_negative_float(value: float, name: str) -> float:
    """Проверяет, что значение — конечное неотрицательное число."""
    result = _finite_float(value, name)
    if result < 0.0:
        raise ValueError(f"{name} не может быть отрицательным")
    return result


def _vector(value: tuple[float, float], name: str) -> tuple[float, float]:
    """Проверяет, что значение — пара конечных чисел."""
    if isinstance(value, (str, bytes)):
        raise TypeError(f"{name} должно быть парой чисел (x, y)")
    try:
        raw_x, raw_y = value
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} должно быть парой чисел (x, y)") from exc
    return _finite_float(raw_x, f"{name}[0]"), _finite_float(raw_y, f"{name}[1]")


def _unit_vector(value: tuple[float, float], name: str) -> tuple[float, float]:
    """Проверяет пару чисел и приводит её к единичной длине."""
    x, y = _vector(value, name)
    length = math.hypot(x, y)
    if length == 0.0:
        raise ValueError(f"{name} не может быть нулевым вектором")
    return x / length, y / length


# ---------------------------------------------------------------------------
# Цвет
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Color:
    """Цвет в модели RGB.

    Каналы ``r``, ``g``, ``b`` — целые числа от 0 до 255. Цвета неизменяемы,
    поэтому их безопасно передавать между шариками и событиями.
    """

    r: int
    g: int
    b: int

    WHITE_MIN_CHANNEL: ClassVar[int] = 240

    RED: ClassVar["Color"]
    GREEN: ClassVar["Color"]
    BLUE: ClassVar["Color"]
    YELLOW: ClassVar["Color"]
    CYAN: ClassVar["Color"]
    MAGENTA: ClassVar["Color"]
    ORANGE: ClassVar["Color"]
    PURPLE: ClassVar["Color"]
    PINK: ClassVar["Color"]
    WHITE: ClassVar["Color"]
    BLACK: ClassVar["Color"]

    def __post_init__(self) -> None:
        for name in ("r", "g", "b"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"Канал {name} должен быть целым числом")
            if not 0 <= value <= 255:
                raise ValueError(f"Канал {name} должен быть в диапазоне 0..255")

    @property
    def rgb(self) -> tuple[int, int, int]:
        """Цвет в виде кортежа ``(r, g, b)``."""
        return self.r, self.g, self.b

    @property
    def hex(self) -> str:
        """Цвет в формате ``#rrggbb``."""
        return f"#{self.r:02x}{self.g:02x}{self.b:02x}"

    @property
    def is_white(self) -> bool:
        """Почти белый цвет — плохой результат смешивания."""
        return min(self.r, self.g, self.b) >= self.WHITE_MIN_CHANNEL

    @classmethod
    def from_hex(cls, value: str) -> "Color":
        """Создаёт цвет из строки ``#rrggbb`` или ``rrggbb``."""
        if not isinstance(value, str):
            raise TypeError("HEX-цвет должен быть строкой")
        raw = value.strip()
        if raw.startswith("#"):
            raw = raw[1:]
        digits = "0123456789abcdefABCDEF"
        if len(raw) != 6 or any(char not in digits for char in raw):
            raise ValueError("HEX-цвет должен иметь вид #rrggbb")
        return cls(int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))

    def mix(self, other: "Color") -> "Color":
        """Смешивает два цвета как два источника света.

        Каналы складываются и ограничиваются значением 255. Одинаковые цвета
        возвращаются без изменений, поэтому повторное касание уже смешанных
        шариков не меняет результат.
        """
        if not isinstance(other, Color):
            raise TypeError("Смешивать можно только с другим Color")
        if self == other:
            return self
        return Color(
            min(255, self.r + other.r),
            min(255, self.g + other.g),
            min(255, self.b + other.b),
        )


Color.RED = Color(255, 0, 0)
Color.GREEN = Color(0, 255, 0)
Color.BLUE = Color(0, 0, 255)
Color.YELLOW = Color(255, 255, 0)
Color.CYAN = Color(0, 255, 255)
Color.MAGENTA = Color(255, 0, 255)
Color.ORANGE = Color(255, 128, 0)
Color.PURPLE = Color(160, 0, 255)
Color.PINK = Color(255, 105, 180)
Color.WHITE = Color(255, 255, 255)
Color.BLACK = Color(0, 0, 0)


# ---------------------------------------------------------------------------
# Геометрия и шарик
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Rect:
    """Прямоугольная область экрана.

    ``x`` и ``y`` — координаты левого верхнего угла, ``width`` и ``height`` —
    ширина и высота. Область включает свои границы.
    """

    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        x = _finite_float(self.x, "x")
        y = _finite_float(self.y, "y")
        width = _positive_float(self.width, "width")
        height = _positive_float(self.height, "height")
        object.__setattr__(self, "x", x)
        object.__setattr__(self, "y", y)
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "height", height)

    @property
    def left(self) -> float:
        """Левая граница."""
        return self.x

    @property
    def top(self) -> float:
        """Верхняя граница."""
        return self.y

    @property
    def right(self) -> float:
        """Правая граница."""
        return self.x + self.width

    @property
    def bottom(self) -> float:
        """Нижняя граница."""
        return self.y + self.height

    def contains(self, x: float, y: float) -> bool:
        """Проверяет, находится ли точка внутри прямоугольника или на границе."""
        point_x = _finite_float(x, "x")
        point_y = _finite_float(y, "y")
        return self.left <= point_x <= self.right and self.top <= point_y <= self.bottom


@dataclass(slots=True)
class Ball:
    """Шарик на экране или в инвентаре.

    Атрибуты:
        id: уникальный номер шарика. Не меняется при попадании в инвентарь и
            никогда не выдаётся повторно.
        x, y: координаты центра.
        radius: радиус шарика.
        color: текущий цвет.
        vx, vy: скорость в пикселях в секунду. У шарика в инвентаре скорость
            равна нулю.
    """

    id: int
    x: float
    y: float
    radius: float
    color: Color
    vx: float = 0.0
    vy: float = 0.0


# ---------------------------------------------------------------------------
# События
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BallAbsorbed:
    """Шарик всосан курсором и добавлен в инвентарь."""

    ball_id: int
    color: Color


@dataclass(frozen=True, slots=True)
class BallSpit:
    """Шарик выплюнут из инвентаря обратно на экран."""

    ball_id: int
    color: Color


@dataclass(frozen=True, slots=True)
class BallDeleted:
    """Шарик удалён, потому что его центр оказался в зоне удаления."""

    ball_id: int
    color: Color


@dataclass(frozen=True, slots=True)
class BallsMixed:
    """Группа касающихся шариков получила общий смешанный цвет."""

    ball_ids: tuple[int, ...]
    color: Color


GameEvent: TypeAlias = BallAbsorbed | BallSpit | BallDeleted | BallsMixed


# ---------------------------------------------------------------------------
# Игра
# ---------------------------------------------------------------------------


class BallGame:
    """Состояние и правила игры про шарики.

    Параметры конструктора:
        width, height: размеры игрового поля.
        trash_zone: прямоугольник зоны удаления. Должен целиком помещаться в
            поле. Если не задан, создаётся в правом нижнем углу.
        inventory_capacity: максимальное количество шариков в инвентаре.
            ``None`` — без ограничения.
        suction_radius: радиус действия всасывания вокруг курсора.
        suction_speed: максимальная скорость притяжения шарика у курсора.
        suction_response: отзывчивость всасывания (1/с). Чем больше значение,
            тем быстрее шарик меняет скорость в сторону курсора.
        capture_distance: расстояние от курсора, на котором шарик всасывается.
        spit_speed: начальная скорость шарика после выплёвывания.
        spit_suction_delay: время в секундах, в течение которого только что
            выплюнутый шарик нельзя сразу всосать обратно. Защищает от
            мгновенного возврата, если всасывание не отпустили перед выстрелом.
    """

    _MAX_SUBSTEPS: ClassVar[int] = 512
    _SUCTION_EDGE_FACTOR: ClassVar[float] = 0.35
    _CONTACT_EPSILON: ClassVar[float] = 1e-9

    def __init__(
        self,
        width: float,
        height: float,
        *,
        trash_zone: Rect | None = None,
        inventory_capacity: int | None = None,
        suction_radius: float = 140.0,
        suction_speed: float = 520.0,
        suction_response: float = 12.0,
        capture_distance: float = 10.0,
        spit_speed: float = 480.0,
        spit_suction_delay: float = 0.35,
    ) -> None:
        self._width = _positive_float(width, "width")
        self._height = _positive_float(height, "height")

        if inventory_capacity is not None:
            if isinstance(inventory_capacity, bool) or not isinstance(inventory_capacity, int):
                raise TypeError("inventory_capacity должно быть целым числом или None")
            if inventory_capacity < 1:
                raise ValueError("inventory_capacity должно быть не меньше 1")
        self.inventory_capacity = inventory_capacity

        self.suction_radius = _positive_float(suction_radius, "suction_radius")
        self.suction_speed = _positive_float(suction_speed, "suction_speed")
        self.suction_response = _positive_float(suction_response, "suction_response")
        self.capture_distance = _positive_float(capture_distance, "capture_distance")
        self.spit_speed = _positive_float(spit_speed, "spit_speed")
        self.spit_suction_delay = _non_negative_float(spit_suction_delay, "spit_suction_delay")

        if trash_zone is None:
            self._trash_zone = self._default_trash_zone()
        else:
            self._trash_zone = self._check_trash_zone(trash_zone)

        self.balls: list[Ball] = []
        self.inventory: list[Ball] = []
        self.suction_active = False
        self.time = 0.0

        self.pointer_x = self._width / 2.0
        self.pointer_y = self._height / 2.0
        self._aim_x = 0.0
        self._aim_y = -1.0

        self._next_ball_id = 1
        self._events: list[GameEvent] = []
        self._suction_delays: dict[int, float] = {}

    # ------------------------------------------------------------------
    # Свойства и настройки
    # ------------------------------------------------------------------

    @property
    def width(self) -> float:
        """Ширина игрового поля."""
        return self._width

    @property
    def height(self) -> float:
        """Высота игрового поля."""
        return self._height

    @property
    def trash_zone(self) -> Rect:
        """Текущая зона удаления шариков."""
        return self._trash_zone

    def set_trash_zone(self, zone: Rect | None = None) -> Rect:
        """Меняет зону удаления. ``None`` возвращает зону по умолчанию."""
        if zone is None:
            self._trash_zone = self._default_trash_zone()
        else:
            self._trash_zone = self._check_trash_zone(zone)
        return self._trash_zone

    def _default_trash_zone(self) -> Rect:
        """Зона удаления в правом нижнем углу с отступом от краёв."""
        margin = min(32.0, self._width * 0.08, self._height * 0.08)
        size = min(96.0, self._width * 0.25, self._height * 0.25)
        return Rect(self._width - margin - size, self._height - margin - size, size, size)

    def _check_trash_zone(self, zone: Rect) -> Rect:
        """Проверяет, что зона удаления — прямоугольник внутри поля."""
        if not isinstance(zone, Rect):
            raise TypeError("trash_zone должно быть объектом Rect")
        inside = (
            zone.left >= 0.0
            and zone.top >= 0.0
            and zone.right <= self._width
            and zone.bottom <= self._height
        )
        if not inside:
            raise ValueError("Зона удаления должна целиком помещаться внутри игрового поля")
        return zone

    def _emit(self, event: GameEvent) -> None:
        """Добавляет событие в очередь для интерфейса."""
        self._events.append(event)

    def drain_events(self) -> list[GameEvent]:
        """Возвращает все накопленные события и очищает очередь.

        Интерфейс обычно вызывает метод раз в кадр после ``update`` и действий
        пользователя.
        """
        events = self._events
        self._events = []
        return events

    # ------------------------------------------------------------------
    # Шарики и инвентарь
    # ------------------------------------------------------------------

    def spawn_ball(
        self,
        x: float,
        y: float,
        color: Color,
        *,
        radius: float = 18.0,
        velocity: tuple[float, float] = (0.0, 0.0),
    ) -> Ball:
        """Создаёт шарик на экране и возвращает его.

        Если центр выходит за допустимые границы, он прижимается к краю так,
        чтобы шарик целиком помещался на экране. Радиус должен позволять
        шарику поместиться на поле.
        """
        if not isinstance(color, Color):
            raise TypeError("color должно быть объектом Color")
        start_x = _finite_float(x, "x")
        start_y = _finite_float(y, "y")
        ball_radius = _positive_float(radius, "radius")
        if ball_radius * 2.0 > self._width or ball_radius * 2.0 > self._height:
            raise ValueError("Шарик с таким радиусом не помещается на игровом поле")
        vx, vy = _vector(velocity, "velocity")

        fitted_x, fitted_y = self._fit_center(start_x, start_y, ball_radius)
        ball = Ball(
            id=self._next_ball_id,
            x=fitted_x,
            y=fitted_y,
            radius=ball_radius,
            color=color,
            vx=vx,
            vy=vy,
        )
        self._next_ball_id += 1
        self.balls.append(ball)
        return ball

    def _fit_center(self, x: float, y: float, radius: float) -> tuple[float, float]:
        """Прижимает центр шарика к границам так, чтобы он помещался на поле."""
        min_x = min(radius, self._width / 2.0)
        max_x = max(self._width - radius, self._width / 2.0)
        min_y = min(radius, self._height / 2.0)
        max_y = max(self._height - radius, self._height / 2.0)
        return min(max(x, min_x), max_x), min(max(y, min_y), max_y)

    def _inventory_space(self) -> int:
        """Сколько шариков ещё можно положить в инвентарь."""
        if self.inventory_capacity is None:
            return len(self.balls)
        return max(0, self.inventory_capacity - len(self.inventory))

    def _has_inventory_space(self) -> bool:
        """Есть ли место в инвентаре."""
        return self.inventory_capacity is None or len(self.inventory) < self.inventory_capacity

    # ------------------------------------------------------------------
    # Управление курсором
    # ------------------------------------------------------------------

    def set_pointer(self, x: float, y: float) -> None:
        """Задаёт положение курсора в координатах игрового поля.

        Координаты за пределами поля прижимаются к его границам. Направление
        последнего заметного движения запоминается и используется методом
        ``spit``, если направление выплёвывания не задано явно.
        """
        new_x = min(max(_finite_float(x, "x"), 0.0), self._width)
        new_y = min(max(_finite_float(y, "y"), 0.0), self._height)
        dx = new_x - self.pointer_x
        dy = new_y - self.pointer_y
        length = math.hypot(dx, dy)
        if length > 1e-9:
            self._aim_x = dx / length
            self._aim_y = dy / length
        self.pointer_x = new_x
        self.pointer_y = new_y

    def start_suction(self) -> None:
        """Включает всасывание шариков вокруг курсора."""
        self.suction_active = True

    def stop_suction(self) -> None:
        """Выключает всасывание."""
        self.suction_active = False

    def spit(self, direction: tuple[float, float] | None = None) -> Ball | None:
        """Выплёвывает последний шарик из инвентаря обратно на экран.

        Шарик появляется в точке курсора (с прижатием к границам поля) и
        получает скорость ``spit_speed`` в направлении ``direction``. Если
        направление не задано, используется направление последнего движения
        курсора; сразу после создания игры это движение вверх.

        Возвращает выплюнутый шарик или ``None``, если инвентарь пуст.
        """
        if direction is None:
            dir_x, dir_y = self._aim_x, self._aim_y
        else:
            dir_x, dir_y = _unit_vector(direction, "direction")

        if not self.inventory:
            return None

        ball = self.inventory.pop()
        ball.x, ball.y = self._fit_center(self.pointer_x, self.pointer_y, ball.radius)
        ball.vx = dir_x * self.spit_speed
        ball.vy = dir_y * self.spit_speed
        if self.spit_suction_delay > 0.0:
            self._suction_delays[ball.id] = self.spit_suction_delay
        else:
            self._suction_delays.pop(ball.id, None)
        self.balls.append(ball)
        self._emit(BallSpit(ball_id=ball.id, color=ball.color))
        return ball

    # ------------------------------------------------------------------
    # Главный шаг симуляции
    # ------------------------------------------------------------------

    def update(self, dt: float) -> None:
        """Продвигает симуляцию на ``dt`` секунд.

        За один вызов шаг разбивается на подшаги, чтобы шарики не «перепрыгивали»
        курсор, зону удаления и друг друга даже при большой задержке кадра.
        Порядок обработки внутри подшага: всасывание, движение и отражение от
        стен, попадание в инвентарь, удаление в зоне, смешивание цветов.
        """
        delta = _non_negative_float(dt, "dt")
        if delta == 0.0:
            return

        self.time += delta
        if not self.balls:
            return

        substeps = self._count_substeps(delta)
        step = delta / substeps
        for _ in range(substeps):
            if not self.balls:
                break
            # Защиту выплюнутых шариков уменьшаем на каждом подшаге, чтобы
            # большой dt не «съедал» её целиком до первого всасывания.
            self._tick_suction_delays(step)
            if self.suction_active and self._has_inventory_space():
                self._steer_with_suction(step)
            self._advance_balls(step)
            if self.suction_active and self._has_inventory_space():
                self._capture_at_pointer()
            if self.balls:
                self._delete_balls_in_trash()
            if len(self.balls) >= 2:
                self._mix_touching_balls()

    def _tick_suction_delays(self, dt: float) -> None:
        """Уменьшает время защиты выплюнутых шариков от повторного всасывания."""
        for ball_id in list(self._suction_delays):
            remaining = self._suction_delays[ball_id] - dt
            if remaining <= 0.0:
                del self._suction_delays[ball_id]
            else:
                self._suction_delays[ball_id] = remaining

    def _count_substeps(self, dt: float) -> int:
        """Подбирает число подшагов, чтобы шарики не проскакивали препятствия."""
        min_radius = min(ball.radius for ball in self.balls)
        step_limit = min(min_radius, self.capture_distance) * 0.5
        max_speed = max(math.hypot(ball.vx, ball.vy) for ball in self.balls)
        if self.suction_active and self._has_inventory_space():
            max_speed = max(max_speed, self.suction_speed)
        if max_speed <= 0.0:
            return 1
        needed = math.ceil(max_speed * dt / step_limit)
        return max(1, min(self._MAX_SUBSTEPS, needed))

    # ------------------------------------------------------------------
    # Всасывание
    # ------------------------------------------------------------------

    def _steer_with_suction(self, dt: float) -> None:
        """Плавно направляет скорости шариков в радиусе всасывания к курсору."""
        # Доля изменения скорости за подшаг: не зависит от размера подшага.
        blend = 1.0 - math.exp(-self.suction_response * dt)
        radius = self.suction_radius
        spread = 1.0 - self._SUCTION_EDGE_FACTOR

        for ball in self.balls:
            if self._suction_delays.get(ball.id, 0.0) > 0.0:
                continue
            dx = self.pointer_x - ball.x
            dy = self.pointer_y - ball.y
            distance = math.hypot(dx, dy)
            if distance <= 0.0 or distance > radius:
                continue

            proximity = 1.0 - distance / radius
            target_speed = self.suction_speed * (self._SUCTION_EDGE_FACTOR + spread * proximity)
            target_vx = dx / distance * target_speed
            target_vy = dy / distance * target_speed
            ball.vx += (target_vx - ball.vx) * blend
            ball.vy += (target_vy - ball.vy) * blend

    def _capture_at_pointer(self) -> None:
        """Переносит в инвентарь шарики, достигшие курсора."""
        space = self._inventory_space()
        if space <= 0:
            return

        limit_sq = self.capture_distance * self.capture_distance
        captured: list[Ball] = []
        for ball in sorted(self.balls, key=lambda item: item.id):
            if self._suction_delays.get(ball.id, 0.0) > 0.0:
                continue
            dx = ball.x - self.pointer_x
            dy = ball.y - self.pointer_y
            if dx * dx + dy * dy <= limit_sq:
                captured.append(ball)
                if len(captured) >= space:
                    break

        if not captured:
            return

        captured_ids = {ball.id for ball in captured}
        self.balls = [ball for ball in self.balls if ball.id not in captured_ids]
        for ball in captured:
            ball.x = self.pointer_x
            ball.y = self.pointer_y
            ball.vx = 0.0
            ball.vy = 0.0
            self._suction_delays.pop(ball.id, None)
            self.inventory.append(ball)
            self._emit(BallAbsorbed(ball_id=ball.id, color=ball.color))

    # ------------------------------------------------------------------
    # Движение и границы
    # ------------------------------------------------------------------

    def _advance_balls(self, dt: float) -> None:
        """Двигает шарики и отражает их от границ игрового поля."""
        width = self._width
        height = self._height

        for ball in self.balls:
            ball.x += ball.vx * dt
            ball.y += ball.vy * dt
            radius = ball.radius

            # Левая и правая стены.
            if ball.x < radius:
                ball.x = radius + (radius - ball.x)
                ball.vx = abs(ball.vx)
            elif ball.x > width - radius:
                ball.x = (width - radius) - (ball.x - (width - radius))
                ball.vx = -abs(ball.vx)

            # Верхняя и нижняя стены.
            if ball.y < radius:
                ball.y = radius + (radius - ball.y)
                ball.vy = abs(ball.vy)
            elif ball.y > height - radius:
                ball.y = (height - radius) - (ball.y - (height - radius))
                ball.vy = -abs(ball.vy)

            # Страховка от численных сюрпризов при экстремально большом шаге.
            if ball.x < radius:
                ball.x = radius
                ball.vx = abs(ball.vx)
            elif ball.x > width - radius:
                ball.x = width - radius
                ball.vx = -abs(ball.vx)
            if ball.y < radius:
                ball.y = radius
                ball.vy = abs(ball.vy)
            elif ball.y > height - radius:
                ball.y = height - radius
                ball.vy = -abs(ball.vy)

    # ------------------------------------------------------------------
    # Зона удаления
    # ------------------------------------------------------------------

    def _delete_balls_in_trash(self) -> None:
        """Удаляет шарики, центр которых находится в зоне удаления."""
        zone = self._trash_zone
        survivors: list[Ball] = []
        for ball in self.balls:
            if zone.contains(ball.x, ball.y):
                self._suction_delays.pop(ball.id, None)
                self._emit(BallDeleted(ball_id=ball.id, color=ball.color))
            else:
                survivors.append(ball)
        self.balls = survivors

    # ------------------------------------------------------------------
    # Смешивание цветов
    # ------------------------------------------------------------------

    def _mix_touching_balls(self) -> None:
        """Смешивает цвета всех групп шариков, связанных касаниями.

        Шарики считаются касающимися, если расстояние между их центрами не
        больше суммы радиусов. Для каждой связной группы цвет собирается по
        возрастанию идентификаторов, после чего всем участникам группы
        назначается общий результат.
        """
        balls = sorted(self.balls, key=lambda item: item.id)
        count = len(balls)
        parent = list(range(count))

        def find(index: int) -> int:
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        for i in range(count):
            first = balls[i]
            for j in range(i + 1, count):
                second = balls[j]
                dx = first.x - second.x
                dy = first.y - second.y
                touch_distance = first.radius + second.radius
                if dx * dx + dy * dy <= touch_distance * touch_distance + self._CONTACT_EPSILON:
                    root_i = find(i)
                    root_j = find(j)
                    if root_i != root_j:
                        if root_i < root_j:
                            parent[root_j] = root_i
                        else:
                            parent[root_i] = root_j

        groups: dict[int, list[Ball]] = {}
        for index, ball in enumerate(balls):
            groups.setdefault(find(index), []).append(ball)

        for members in groups.values():
            if len(members) < 2:
                continue
            mixed_color = members[0].color
            for ball in members[1:]:
                mixed_color = mixed_color.mix(ball.color)
            if all(ball.color == mixed_color for ball in members):
                continue
            for ball in members:
                ball.color = mixed_color
            self._emit(
                BallsMixed(
                    ball_ids=tuple(ball.id for ball in members),
                    color=mixed_color,
                )
            )
