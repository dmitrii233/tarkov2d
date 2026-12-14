"""Движение в пикселях и секундах. Полный цикл шага — две опоры."""
import math

from pygame import Vector2


class Motion:
    def __init__(self):
        self.velocity = Vector2()
        self.contact = Vector2()
        self.phase = 0.0
        self.step = False
        self.speed = 0.0
        self.stance = 0.0
        self.exhausted = False
        self.recovery = 0.0
        self.leg_direction = 0
        self.backwards = False

    @staticmethod
    def _travel(actor, axis, delta, collides):
        if not delta:
            return True
        x, y = actor.x, actor.y
        dx, dy = (delta, 0) if axis == 0 else (0, delta)
        free = 1.0
        blocked = collides(x + dx, y + dy, actor.r)
        if blocked:
            # Дойти до поверхности, сохранив движение вдоль стены.
            free, stop = 0.0, 1.0
            for _ in range(7):
                mid = (free + stop) / 2
                if collides(x + dx * mid, y + dy * mid, actor.r):
                    stop = mid
                else:
                    free = mid
        actor.x += dx * free
        actor.y += dy * free
        return not blocked

    def advance(self, actor, target, dt, collides, load=0.0):
        self.step = False
        if dt <= 0:
            return
        # Мелкие шаги ограничивают путь до проверки столкновения.
        steps = math.ceil(dt * 120)
        h = dt / steps
        path = 0.0
        start = Vector2(actor.x, actor.y)
        for _ in range(steps):
            # Упор в стену не должен отнимать ускорение у свободной оси.
            desired = target.copy()
            for axis in (0, 1):
                if self.contact[axis] * target[axis] > 0:
                    dx = target.x * h if axis == 0 else 0
                    dy = target.y * h if axis == 1 else 0
                    if collides(actor.x + dx, actor.y + dy, actor.r):
                        desired[axis] = 0
                        continue
                self.contact[axis] = 0
            braking = self.velocity.dot(desired - self.velocity) < 0
            acceleration = (1660 if braking else 1120) / (1 + 0.38 * load)
            change = desired - self.velocity
            if change.length_squared() > (acceleration * h) ** 2:
                change.scale_to_length(acceleration * h)
            delta = (self.velocity + change * 0.5) * h
            self.velocity += change
            x, y = actor.x, actor.y
            for axis in (0, 1):
                if not self._travel(actor, axis, delta[axis], collides):
                    self.contact[axis] = delta[axis]
                    self.velocity[axis] = 0
            path += math.hypot(actor.x - x, actor.y - y)

        self.speed = path / dt
        actor.walking = self.speed > 3
        if not actor.walking:
            return
        travel = Vector2(actor.x, actor.y) - start
        if not travel.length_squared():
            return
        heading = travel.normalize()
        forward = heading.dot(Vector2(math.cos(actor.angle), math.sin(actor.angle)))
        # Гистерезис исключает смену ведущей ноги при движении боком.
        self.backwards = forward < (-0.22 if self.backwards else -0.42)
        if self.backwards:
            heading = -heading
        angle = math.atan2(heading.y, heading.x)
        offset = math.remainder(angle - self.leg_direction * math.pi / 4, math.tau)
        if abs(offset) > math.pi / 8 + 0.06:
            self.leg_direction = round(angle * 4 / math.pi) % 8
        cycle = 46 + min(60, self.speed * 0.24) - 13 * self.stance
        old_phase = self.phase
        self.phase = (self.phase + (-path if self.backwards else path) / cycle) % 1
        self.step = int(old_phase * 2) != int(self.phase * 2)

    def drive(self, player, direction, sprint, crouch, dt, collides, load=0.0, quiet=False):
        player.quiet = bool(quiet)
        self.stance += max(-dt * 4, min(dt * 4, float(crouch) - self.stance))
        player.crouch = self.stance >= 0.5
        if player.stamina <= 0:
            self.exhausted = True
        elif player.stamina >= 25:
            self.exhausted = False
        condition = player.condition
        running = (sprint and not quiet and not crouch and self.stance < 0.1
                   and not self.exhausted and not condition.limp and not condition.pending
                   and not condition.stagger)
        target = Vector2(direction)
        if target.length_squared():
            target.normalize_ip()
            forward = target.dot(Vector2(math.cos(player.angle), math.sin(player.angle)))
            # Шаг назад короче бокового, боковой короче прямого.
            factor = 0.84 + 0.16 * forward
            speed = (64 if quiet else 255 if running else 150) * (1 - 0.48 * self.stance)
            target *= speed * factor * (1 - 0.12 * load) * condition.speed_factor
        self.advance(player, target, dt, collides, load)
        player.moving = player.walking
        player.sprinting = bool(running and target and self.speed > 150 * (1 - 0.12 * load))
        if player.sprinting:
            player.stamina = max(0, player.stamina - 26 * (1 + 0.25 * load) * dt)
            self.recovery = 0.45
        else:
            self.recovery = max(0, self.recovery - dt)
            if not self.recovery:
                recovery = (14 if player.moving else 20) * (1 - .2 * condition.bleeding)
                player.stamina = min(100, player.stamina + recovery * dt)
