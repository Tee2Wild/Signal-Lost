"""
Signal Lost

2D horror strategy game inspired by tension structure of FNAF but mechanically original.

Run: python signal_lost.py
Requires: pygame

Controls:
 - 1/2/3: switch frequency bands (Low, Mid, High)
 - A: toggle Audio Scanner
 - Q/W/E: route power to SignalBoost / DoorLock / LightPulse slots
 - SPACE: pulse Light (when powered)
 - B: boost signal (when SignalBoost powered)

Survive from 12:00 AM to 6:00 AM.
"""

import pygame
import sys
import random
import math
import numpy as np
from pygame.locals import *

# ------------- CONFIG -------------
WIDTH, HEIGHT = 1000, 600
FPS = 30

# Night duration in seconds (default: 6 minutes = 6 in-game hours)
NIGHT_SECONDS = 6 * 60

# Signal mechanics
MAX_SIGNAL = 100.0
BASE_DRAIN_PER_SEC = 0.5
SCAN_DRAIN_MULT = 4.0

# Frequencies
FREQUENCIES = ["LOW", "MID", "HIGH"]

# Power routing
TOTAL_POWER_POINTS = 3

# Entity constants
ENTITY_START_DIST = 8

# Colors
BLACK = (0, 0, 0)
WHITE = (230, 230, 230)
DARK = (20, 20, 25)
RED = (200, 40, 40)
GREEN = (40, 200, 80)
YELLOW = (220, 200, 70)
GREY = (90, 90, 100)


class Entity:
    """Base entity class. Entities advance along a path towards control room."""

    def __init__(self, name, freq_affinity, exists_in_audio=False):
        self.name = name
        self.freq_affinity = freq_affinity  # which frequency reveals it best
        self.exists_in_audio = exists_in_audio
        self.distance = ENTITY_START_DIST
        self.active = True
        self.alerted = False
        self.timer = 0.0

    def update(self, dt, game):
        """Advance logic depends on whether observed, power, and audio scan."""
        if not self.active:
            return

        observed = self.is_observed(game)

        move_chance = self.move_probability(observed, game)
        self.timer += dt
        if self.timer >= 1.0 / game.difficulty_speed():
            self.timer = 0.0
            if random.random() < move_chance:
                self.distance = max(0, self.distance - 1)

        if self.distance == 0:
            game.on_entity_reach(self)

    def is_observed(self, game):
        # Observed if current frequency equals affinity and not in audio-only
        return (not self.exists_in_audio) and (game.current_freq == self.freq_affinity)

    def move_probability(self, observed, game):
        # Base chance and modifications
        base = 0.25
        if observed:
            return 0.01
        # Doors locked slow them
        if game.power_routing['DoorLock'] > 0:
            base *= 0.5
        # LightPulse when pulsed repels
        if game.light_pulse_active:
            base *= 0.25
        return min(1.0, base + game.night_progress() * 0.25)


class StaticWalker(Entity):
    def __init__(self, room_freq):
        super().__init__("Static Walker", room_freq)


class Whisper(Entity):
    def __init__(self):
        # Whisper doesn't show on visual frequencies; only detectable via audio scanner
        super().__init__("Whisper", None, exists_in_audio=True)

    def is_observed(self, game):
        # Only observed when audio scanner active
        return game.audio_scanning and (game.signal > 0)

    def move_probability(self, observed, game):
        base = 0.15
        if observed:
            # Audio scanning can agitate it if not handled
            base = 0.35
        if game.power_routing['DoorLock'] > 0:
            base *= 0.8
        return min(1.0, base + game.night_progress() * 0.3)


class Glitch(Entity):
    def __init__(self, freq_affinity):
        super().__init__("Glitch", freq_affinity)
        self.corruption_power = 8

    def update(self, dt, game):
        # Glitch both advances and corrupts controls when near
        super().update(dt, game)
        # When within 4 steps, it raises corruption over time
        if self.distance <= 4 and self.active:
            game.signal_corruption = min(100, game.signal_corruption + dt * self.corruption_power)
            if random.random() < 0.02:
                game.scramble_controls(0.5)


class Game:
    def __init__(self):
        pygame.init()
        try:
            pygame.mixer.init(frequency=44100)
        except Exception:
            # Mixer might already be initialized or unavailable in headless env
            pass
        pygame.display.set_caption("Signal Lost")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()

        # State
        self.time_elapsed = 0.0
        self.running = True
        self.signal = MAX_SIGNAL
        self.signal_corruption = 0.0
        self.current_freq = FREQUENCIES[1]
        self.freq_switch_timer = 0.0
        self.freq_switch_delay = 1.0
        self.audio_scanning = False
        self.scan_display_timer = 0.0
        self.power_routing = {'SignalBoost': 0, 'DoorLock': 0, 'LightPulse': 0}
        self.light_pulse_active = False
        self.light_pulse_timer = 0.0
        self.signal_boost_active = False
        self.signal_boost_timer = 0.0
        self.entities = []
        self.spawn_initial_entities()
        self.font = pygame.font.SysFont('Consolas', 16)
        self.large_font = pygame.font.SysFont('Consolas', 36)
        self.win = False
        self.lose_reason = None
        self.night_len = NIGHT_SECONDS
        self.scramble = 0.0
        # Game state: 'menu', 'playing', 'game_over'
        self.state = 'menu'
        self.killer = None
        self.jumpscare_timer = 0.0

        # SFX: procedural tones and noise
        self.sfx = {}
        self.create_sfx()

    def spawn_initial_entities(self):
        # Spawn one Static in each freq, one Whisper, and one Glitch
        self.entities = [StaticWalker('LOW'), StaticWalker('MID'), StaticWalker('HIGH'), Whisper(), Glitch(random.choice(FREQUENCIES))]

    def reset_game(self):
        self.time_elapsed = 0.0
        self.running = True
        self.signal = MAX_SIGNAL
        self.signal_corruption = 0.0
        self.current_freq = FREQUENCIES[1]
        self.freq_switch_timer = 0.0
        self.audio_scanning = False
        self.power_routing = {'SignalBoost': 0, 'DoorLock': 0, 'LightPulse': 0}
        self.light_pulse_active = False
        self.light_pulse_timer = 0.0
        self.win = False
        self.lose_reason = None
        self.scramble = 0.0
        self.jumpscare_timer = 0.0
        self.killer = None
        self.spawn_initial_entities()

    def create_sfx(self):
        # helper to create a pygame Sound from numpy sine/noise
        def tone(freq, duration=0.25, vol=0.5):
            sr = 44100
            t = np.linspace(0, duration, int(sr * duration), False)
            wave = np.sin(2 * np.pi * freq * t)
            audio = (wave * (2**15 - 1) * vol).astype(np.int16)
            sound = pygame.sndarray.make_sound(audio)
            return sound

        def noise(duration=0.6, vol=0.6):
            sr = 44100
            samples = (np.random.uniform(-1, 1, int(sr * duration)) * (2**15 - 1) * vol).astype(np.int16)
            return pygame.sndarray.make_sound(samples)

        try:
            self.sfx['click'] = tone(880, 0.06, 0.6)
            self.sfx['play'] = tone(660, 0.12, 0.7)
            self.sfx['scan'] = tone(440, 0.15, 0.35)
            self.sfx['jumpscare'] = noise(0.8, 1.0)
        except Exception:
            # If sound creation fails (headless env), fill with None
            self.sfx['click'] = None
            self.sfx['play'] = None
            self.sfx['scan'] = None
            self.sfx['jumpscare'] = None

    def difficulty_speed(self):
        # Difficulty scaling across the night
        return 1.0 + self.night_progress() * 1.5

    def night_progress(self):
        return min(1.0, self.time_elapsed / self.night_len)

    def scramble_controls(self, seconds):
        self.scramble = max(self.scramble, seconds)

    def on_entity_reach(self, entity):
        # Trigger game over with jumpscare
        self.running = False
        self.lose_reason = f"{entity.name} reached the control room."
        self.killer = entity.name
        self.state = 'game_over'
        self.jumpscare_timer = 0.0
        if self.sfx.get('jumpscare'):
            try:
                self.sfx['jumpscare'].play()
            except Exception:
                pass

    def update(self, dt):
        if self.win or (not self.running):
            return

        self.time_elapsed += dt

        # Time win
        if self.time_elapsed >= self.night_len:
            self.win = True

        # Signal drain
        drain = BASE_DRAIN_PER_SEC * dt
        if self.audio_scanning:
            drain *= SCAN_DRAIN_MULT
        # Signal boost reduces drain if powered
        if self.power_routing['SignalBoost'] > 0:
            drain *= 0.6
            self.signal_boost_timer = max(0.0, self.signal_boost_timer - dt)

        self.signal = max(0.0, self.signal - drain)

        # Audio scanner consumption handled in input; but we also add noise
        if self.signal <= 0:
            # signal failure -> static attack
            self.running = False
            self.lose_reason = "Signal dropped to 0% (Static Attack)."
            self.killer = 'Static'
            self.state = 'game_over'
            self.jumpscare_timer = 0.0
            if self.sfx.get('jumpscare'):
                try:
                    self.sfx['jumpscare'].play()
                except Exception:
                    pass

        # Update entities
        for e in self.entities:
            e.update(dt, self)

        # Light pulse timing
        if self.light_pulse_active:
            self.light_pulse_timer -= dt
            if self.light_pulse_timer <= 0:
                self.light_pulse_active = False

        # Frequency switch delay
        if self.freq_switch_timer > 0:
            self.freq_switch_timer = max(0.0, self.freq_switch_timer - dt)

        # Scramble timer
        if self.scramble > 0.0:
            self.scramble = max(0.0, self.scramble - dt)

        # Corruption loss condition
        if self.signal_corruption >= 100:
            self.running = False
            self.lose_reason = "Signal corrupted beyond repair."

    def handle_input(self, events):
        keys = pygame.key.get_pressed()

        if self.state == 'menu':
            for ev in events:
                if ev.type == QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == MOUSEBUTTONDOWN and ev.button == 1:
                    mx, my = ev.pos
                    # play button area centered
                    bx, by, br = WIDTH // 2, HEIGHT // 2, 40
                    if (mx - bx)**2 + (my - by)**2 <= br**2:
                        # start
                        if self.sfx.get('play'):
                            try: self.sfx['play'].play()
                            except Exception: pass
                        self.reset_game()
                        self.state = 'playing'
            return

        if self.state == 'game_over':
            for ev in events:
                if ev.type == QUIT:
                    pygame.quit(); sys.exit()
                if ev.type == KEYDOWN and ev.key == K_ESCAPE:
                    pygame.quit(); sys.exit()
                if ev.type == MOUSEBUTTONDOWN and ev.button == 1:
                    # restart -> return to menu
                    mx, my = ev.pos
                    # simple restart rect bottom center
                    rx, ry, rw, rh = WIDTH//2 - 80, HEIGHT//2 + 100, 160, 40
                    if rx <= mx <= rx+rw and ry <= my <= ry+rh:
                        if self.sfx.get('click'):
                            try: self.sfx['click'].play()
                            except Exception: pass
                        self.state = 'menu'
            return

        for ev in events:
            if ev.type == QUIT:
                pygame.quit()
                sys.exit()
            if ev.type == KEYDOWN:
                if ev.key == K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                if self.scramble > 0.0:
                    # scrambled controls may invert or randomize
                    if random.random() < 0.6:
                        continue

                if ev.key == K_1:
                    self.switch_frequency(0)
                if ev.key == K_2:
                    self.switch_frequency(1)
                if ev.key == K_3:
                    self.switch_frequency(2)
                if ev.key == K_a:
                    # toggle audio scanning
                    self.audio_scanning = not self.audio_scanning
                if ev.key == K_q:
                    self.route_power('SignalBoost')
                if ev.key == K_w:
                    self.route_power('DoorLock')
                if ev.key == K_e:
                    self.route_power('LightPulse')
                if ev.key == K_SPACE:
                    if self.power_routing['LightPulse'] > 0 and not self.light_pulse_active:
                        self.light_pulse_active = True
                        self.light_pulse_timer = 3.0
                if ev.key == K_b:
                    if self.power_routing['SignalBoost'] > 0:
                        self.signal = min(MAX_SIGNAL, self.signal + 25)

        # Audio scanning drains more when active
        if self.audio_scanning:
            self.signal = max(0.0, self.signal - (BASE_DRAIN_PER_SEC * (SCAN_DRAIN_MULT - 1)) / FPS)

    def switch_frequency(self, index):
        if index < 0 or index >= len(FREQUENCIES):
            return
        # switching causes a delayed input effect and distortion
        if self.freq_switch_timer > 0:
            # delayed input
            return
        target = FREQUENCIES[index]
        # scrambled controls might pick random freq
        if self.scramble > 0.0 and random.random() < 0.5:
            target = random.choice(FREQUENCIES)

        if target != self.current_freq:
            self.current_freq = target
            self.freq_switch_timer = self.freq_switch_delay
            # small corruption on mis-tuning
            if random.random() < 0.2:
                self.signal_corruption = min(100.0, self.signal_corruption + 2.0 + self.night_progress() * 5.0)

    def route_power(self, key):
        # Cycle allocation: if we have free points, allocate; else move allocation between slots
        if self.power_routing[key] > 0:
            # deallocate
            self.power_routing[key] -= 1
        else:
            if sum(self.power_routing.values()) < TOTAL_POWER_POINTS:
                self.power_routing[key] += 1

    def draw(self):
        s = self.screen
        s.fill(DARK)

        if self.state == 'menu':
            self.draw_start_screen()
            pygame.display.flip()
            return

        # Main camera feed area (left)
        feed_rect = pygame.Rect(20, 20, 640, 440)
        pygame.draw.rect(s, BLACK, feed_rect)

        self.draw_feed(feed_rect)

        # Side panel
        panel_rect = pygame.Rect(680, 20, 300, 560)
        pygame.draw.rect(s, (14,14,16), panel_rect)

        self.draw_side_panel(panel_rect)

        # If freq switch delay -> distortion overlay
        if self.freq_switch_timer > 0 or self.signal_corruption > 25:
            self.draw_static_overlay()

        if not self.running and not self.win:
            self.draw_lose()
        if self.win:
            self.draw_win()

        pygame.display.flip()

    def draw_feed(self, rect):
        # Simple visualization of the current frequency 'view'
        feed_surf = pygame.Surface((rect.w, rect.h))
        feed_surf.fill((8, 8, 12))

        # Draw a nominal room grid depending on frequency
        band_tint = {'LOW': (20, 30, 60), 'MID': (40, 30, 20), 'HIGH': (30, 10, 40)}
        tint = band_tint.get(self.current_freq, (30, 30, 30))
        overlay = pygame.Surface((rect.w, rect.h))
        overlay.set_alpha(60 + int(self.signal_corruption * 0.8))
        overlay.fill(tint)
        feed_surf.blit(overlay, (0, 0))

        # Entities visible on this frequency
        y = 40
        for e in self.entities:
            visible = (not e.exists_in_audio) and (e.freq_affinity == self.current_freq)
            if isinstance(e, Whisper):
                # whispers aren't shown visually
                continue
            if visible and e.active:
                x = 80 + (ENTITY_START_DIST - e.distance) * 40
                color = RED if isinstance(e, Glitch) else YELLOW if isinstance(e, StaticWalker) else WHITE
                pygame.draw.rect(feed_surf, color, pygame.Rect(x, y, 24, 24))
                # name
                txt = self.font.render(f"{e.name} d={e.distance}", True, WHITE)
                feed_surf.blit(txt, (20, y - 2))
                y += 42

        # Draw static noise based on corruption and low signal
        noise = int((100 - self.signal) * 0.15 + self.signal_corruption * 0.2)
        for i in range(noise):
            rx = random.randrange(rect.w)
            ry = random.randrange(rect.h)
            feed_surf.set_at((rx, ry), (random.randrange(60, 200),) * 3)

        # Audio scanner waveform
        if self.audio_scanning:
            self.draw_audio_wave(feed_surf)

        self.screen.blit(feed_surf, rect.topleft)

    def draw_audio_wave(self, surf):
        w, h = surf.get_size()
        center = h - 80
        points = []
        freq = 0.5 + self.night_progress() * 2.0
        for i in range(0, w, 8):
            amp = 10 + abs(math.sin((i + pygame.time.get_ticks() * 0.001) * freq)) * 40
            y = int(center + math.sin(i * 0.02 + pygame.time.get_ticks() * 0.004) * amp)
            points.append((i, y))
        if len(points) > 1:
            pygame.draw.lines(surf, GREEN, False, points, 2)

        # Detect movement direction as small indicator
        # Random false positives
        dx = random.choice([-1, 0, 1, 0, 0])
        txt = self.font.render(f"Audio ping: {'Left' if dx<0 else 'Right' if dx>0 else 'Near'}", True, GREEN)
        surf.blit(txt, (10, 10))

    def draw_side_panel(self, rect):
        x, y = rect.topleft
        pad = 12

        # Time
        time_str = self.format_time()
        t_s = self.large_font.render(time_str, True, WHITE)
        self.screen.blit(t_s, (x + pad, y + pad))

        # Signal bar
        self.draw_bar(x + pad, y + 100, 260, 22, self.signal, MAX_SIGNAL, 'Signal')

        # Corruption bar
        self.draw_bar(x + pad, y + 140, 260, 18, self.signal_corruption, 100, 'Corruption', bar_color=RED)

        # Frequency display
        freq_txt = self.font.render(f"Frequency: {self.current_freq}", True, WHITE)
        self.screen.blit(freq_txt, (x + pad, y + 180))

        # Audio scanner state
        scan_txt = self.font.render(f"Audio Scan: {'ON' if self.audio_scanning else 'OFF'} (A)", True, GREEN if self.audio_scanning else GREY)
        self.screen.blit(scan_txt, (x + pad, y + 210))

        # Power routing
        pr_txt = self.font.render("Power Routing (Q/W/E):", True, WHITE)
        self.screen.blit(pr_txt, (x + pad, y + 250))
        i = 0
        for k, v in self.power_routing.items():
            txt = self.font.render(f"{k}: {v}", True, WHITE)
            self.screen.blit(txt, (x + pad, y + 280 + i * 26))
            i += 1

        insts = ["1/2/3: switch freq", "A: Toggle Audio Scan", "Q/W/E: Route Power", "SPACE: Light Pulse (if powered)", "B: Boost Signal (if powered)"]
        for j, line in enumerate(insts):
            txt = self.font.render(line, True, GREY)
            self.screen.blit(txt, (x + pad, y + 420 + j * 20))

    def draw_bar(self, x, y, w, h, val, maxv, label, bar_color=GREEN):
        pygame.draw.rect(self.screen, GREY, (x, y, w, h))
        pct = max(0.0, min(1.0, val / maxv))
        inner_w = int(w * pct)
        pygame.draw.rect(self.screen, bar_color, (x, y, inner_w, h))
        txt = self.font.render(f"{label}: {int(val)}%", True, WHITE)
        self.screen.blit(txt, (x + 6, y - 2))

    def draw_static_overlay(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        intensity = int(80 + self.signal_corruption)
        overlay.fill((random.randint(10, 30), random.randint(10, 30), random.randint(10, 30), min(200, intensity)))
        for i in range(80):
            rx = random.randrange(WIDTH)
            ry = random.randrange(HEIGHT)
            overlay.set_at((rx, ry), (random.randint(100, 255),) * 3 + (random.randint(10, 80),))
        self.screen.blit(overlay, (0, 0))

    def draw_start_screen(self):
        # Static, minimal start screen with green play button
        self.screen.fill(BLACK)
        title = self.large_font.render("Signal Lost", True, GREEN)
        self.screen.blit(title, (WIDTH//2 - title.get_width()//2, HEIGHT//2 - 120))

        # draw play button (green circle)
        bx, by, br = WIDTH // 2, HEIGHT // 2, 40
        pygame.draw.circle(self.screen, (30,180,60), (bx, by), br)
        pygame.draw.polygon(self.screen, BLACK, [(bx-10, by-14), (bx-10, by+14), (bx+14, by)])

        hint = self.font.render("Click Play to begin", True, GREY)
        self.screen.blit(hint, (WIDTH//2 - hint.get_width()//2, HEIGHT//2 + 80))

    def draw_lose(self):
        # During game over, show jumpscare then lecture and restart option
        if self.state != 'game_over':
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((0,0,0,200))
            self.screen.blit(overlay, (0,0))
            return

        # Jumpscare flash
        self.jumpscare_timer += 1.0 / FPS
        if self.jumpscare_timer < 1.0:
            # big static flash and name of killer
            overlay = pygame.Surface((WIDTH, HEIGHT))
            overlay.fill(WHITE if random.random() < 0.5 else RED)
            self.screen.blit(overlay, (0,0))
            ks = self.large_font.render(self.killer or "UNKNOWN", True, BLACK)
            self.screen.blit(ks, (WIDTH//2 - ks.get_width()//2, HEIGHT//2 - ks.get_height()//2))
            return

        # After initial flash, show lecture text and restart button
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 220))
        self.screen.blit(overlay, (0, 0))

        header = self.large_font.render("You were taken!", True, RED)
        self.screen.blit(header, (WIDTH//2 - header.get_width()//2, HEIGHT//2 - 140))

        # lecture text depends on killer
        lecture = {
            'Static Walker': "The Static Walker moves when unseen. Keep it in sight by tuning its frequency.",
            'Whisper': "Whispers hide in audio. Use the audio scanner to reveal and route power to DoorLock.",
            'Glitch': "Glitches scramble controls. Route power to SignalBoost and avoid mis-tuning.",
            'Static': "Your signal fell to 0%. Monitor Signal Strength and boost when low.",
            None: "Unknown entity. Stay alert and manage power.",
        }

        text = lecture.get(self.killer, lecture[None])
        wrap = self.wrap_text(text, 50)
        for i, line in enumerate(wrap):
            t = self.font.render(line, True, WHITE)
            self.screen.blit(t, (WIDTH//2 - 360//2, HEIGHT//2 - 40 + i*22))

        # Restart button
        rx, ry, rw, rh = WIDTH//2 - 80, HEIGHT//2 + 100, 160, 40
        pygame.draw.rect(self.screen, GREEN, (rx, ry, rw, rh))
        rt = self.font.render("Restart", True, BLACK)
        self.screen.blit(rt, (rx + rw//2 - rt.get_width()//2, ry + rh//2 - rt.get_height()//2))

    def wrap_text(self, text, width):
        words = text.split(' ')
        lines = []
        cur = ''
        for w in words:
            if len(cur) + len(w) + 1 > width:
                lines.append(cur)
                cur = w
            else:
                cur = cur + ' ' + w if cur else w
        if cur:
            lines.append(cur)
        return lines

    def draw_lose(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 200))
        txt = self.large_font.render("SYSTEM FAILURE", True, RED)
        reason = self.font.render(self.lose_reason or "You lost.", True, WHITE)
        self.screen.blit(overlay, (0, 0))
        self.screen.blit(txt, (WIDTH // 2 - txt.get_width() // 2, HEIGHT // 2 - 40))
        self.screen.blit(reason, (WIDTH // 2 - reason.get_width() // 2, HEIGHT // 2 + 8))

    def draw_win(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        txt = self.large_font.render("Dawn Arrives", True, GREEN)
        reason = self.font.render("You survived until 6:00 AM.", True, WHITE)
        self.screen.blit(overlay, (0, 0))
        self.screen.blit(txt, (WIDTH // 2 - txt.get_width() // 2, HEIGHT // 2 - 40))
        self.screen.blit(reason, (WIDTH // 2 - reason.get_width() // 2, HEIGHT // 2 + 8))

    def format_time(self):
        # Map time_elapsed to 12:00 -> 6:00
        progress = min(1.0, self.time_elapsed / self.night_len)
        total_hours = 6.0 * progress
        hour = 0 + int(total_hours)
        minute = int((total_hours - hour) * 60)
        display_hour = 0 + hour
        # display as 12:00 -> 6:00
        h = 12 + display_hour
        return f"{h:02d}:{minute:02d} AM"

    def run(self):
        while True:
            dt = self.clock.tick(FPS) / 1000.0
            events = pygame.event.get()
            self.handle_input(events)
            self.update(dt)
            self.draw()


def main():
    game = Game()
    game.run()


if __name__ == '__main__':
    main()
