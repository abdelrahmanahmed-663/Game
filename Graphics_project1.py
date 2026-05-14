import pygame
import random
import math
import sys
pygame.init()
pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)

W, H = 800, 700
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Galactic Defender")
clock = pygame.time.Clock()
FPS = 60

BLACK      = (5, 5, 20)
NEON_BLUE  = (0, 200, 255)
NEON_GREEN = (0, 255, 150)
NEON_RED   = (255, 50, 80)
NEON_PINK  = (255, 0, 200)
NEON_YELLOW= (255, 220, 0)
NEON_ORANGE= (255, 140, 0)
WHITE      = (240, 240, 255)
DARK_BLUE  = (10, 10, 40)
PURPLE     = (120, 0, 200)

def make_sound(freq=440, duration=0.1, wave="square", volume=0.3):
    """Generate a sound buffer without numpy."""
    sample_rate = 44100
    n_samples = int(sample_rate * duration)
    buf = bytearray(n_samples * 4)  # 16-bit stereo
    for i in range(n_samples):
        t = i / sample_rate
        if wave == "square":
            val = 1.0 if math.sin(2 * math.pi * freq * t) > 0 else -1.0
        elif wave == "sawtooth":
            val = 2 * ((freq * t) % 1) - 1
        elif wave == "sine":
            val = math.sin(2 * math.pi * freq * t)
        else:  # noise
            val = random.uniform(-1, 1)
        # Fade out to avoid clicks
        fade = min(1.0, (n_samples - i) / (sample_rate * 0.02))
        sample = int(val * fade * volume * 32767)
        sample = max(-32768, min(32767, sample))
        # Pack as little-endian int16 for both channels
        packed = sample.to_bytes(2, "little", signed=True)
        buf[i*4:i*4+2] = packed
        buf[i*4+2:i*4+4] = packed
    sound = pygame.mixer.Sound(buffer=bytes(buf))
    return sound

# Pre-generate sound effects
SFX = {
    "shoot":     make_sound(880,  0.08, "square",   0.2),
    "shoot2":    make_sound(660,  0.06, "square",   0.15),
    "explode":   make_sound(120,  0.25, "noise",    0.4),
    "hit":       make_sound(300,  0.1,  "sawtooth", 0.25),
    "powerup":   make_sound(1200, 0.2,  "sine",     0.3),
    "gameover":  make_sound(80,   0.8,  "sawtooth", 0.5),
    "levelup":   make_sound(1600, 0.15, "square",   0.3),
    "boss":      make_sound(60,   0.5,  "sawtooth", 0.45),
}

# Simple background music via a repeating channel beat
_beat_notes = [220, 165, 196, 165, 220, 196, 165, 132]
_beat_sounds = [make_sound(n, 0.18, "square", 0.08) for n in _beat_notes]
_beat_idx = 0
MUSIC_EVENT = pygame.USEREVENT + 1
pygame.time.set_timer(MUSIC_EVENT, 220)  # beat every 220 ms

def play_sfx(name):
    SFX.get(name, SFX["hit"]).play()
try:
    FONT_BIG   = pygame.font.SysFont("couriernew", 48, bold=True)
    FONT_MED   = pygame.font.SysFont("couriernew", 28, bold=True)
    FONT_SMALL = pygame.font.SysFont("couriernew", 20)
except:
    FONT_BIG   = pygame.font.SysFont(None, 48)
    FONT_MED   = pygame.font.SysFont(None, 28)
    FONT_SMALL = pygame.font.SysFont(None, 20)
class Star:
    def __init__(self):
        self.reset(random.randint(0, H))

    def reset(self, y=0):
        self.x = random.randint(0, W)
        self.y = y
        self.speed = random.uniform(0.5, 3.0)
        self.size  = random.choice([1, 1, 1, 2])
        self.bright = random.randint(80, 200)

    def update(self):
        self.y += self.speed
        if self.y > H:
            self.reset()

    def draw(self, surf):
        c = (self.bright, self.bright, self.bright + 30)
        pygame.draw.circle(surf, c, (int(self.x), int(self.y)), self.size)

STARS = [Star() for _ in range(120)]

particles = []

def spawn_explosion(x, y, color, count=18):
    for _ in range(count):
        angle = random.uniform(0, 2 * math.pi)
        speed = random.uniform(1.5, 6)
        particles.append({
            "x": x, "y": y,
            "vx": math.cos(angle) * speed,
            "vy": math.sin(angle) * speed,
            "life": random.randint(20, 45),
            "max_life": 45,
            "color": color,
            "size": random.randint(2, 5),
        })

def update_particles():
    for p in particles[:]:
        p["x"] += p["vx"]
        p["y"] += p["vy"]
        p["vy"] += 0.1
        p["life"] -= 1
        if p["life"] <= 0:
            particles.remove(p)

def draw_particles(surf):
    for p in particles:
        alpha = p["life"] / p["max_life"]
        c = tuple(int(ch * alpha) for ch in p["color"])
        pygame.draw.circle(surf, c, (int(p["x"]), int(p["y"])), p["size"])

class Bullet:
    def __init__(self, x, y, vy=-12, color=NEON_BLUE, is_enemy=False):
        self.x = x
        self.y = y
        self.vy = vy
        self.color = color
        self.is_enemy = is_enemy
        self.w, self.h = 4, 14

    def update(self):
        self.y += self.vy

    def draw(self, surf):
        # Glowing bullet
        glow_rect = pygame.Rect(self.x - 3, self.y - 2, self.w + 6, self.h + 4)
        glow_color = tuple(min(255, int(c * 0.4)) for c in self.color)
        pygame.draw.rect(surf, glow_color, glow_rect, border_radius=3)
        pygame.draw.rect(surf, self.color,
                         pygame.Rect(self.x, self.y, self.w, self.h), border_radius=2)

    def rect(self):
        return pygame.Rect(self.x, self.y, self.w, self.h)

    def off_screen(self):
        return self.y < -20 or self.y > H + 20
    
class Player:
    def __init__(self):
        self.w, self.h = 52, 52
        self.x = W // 2 - self.w // 2
        self.y = H - 100
        self.speed = 6
        self.lives = 3
        self.score = 0
        self.shoot_cooldown = 0
        self.shoot_rate = 15         # frames between shots
        self.rapid_fire_timer = 0
        self.shield_timer = 0
        self.triple_shot_timer = 0
        self.invincible_timer = 0    # brief invincibility after hit
        self.engine_anim = 0

    def update(self, keys):
        # Movement
        if keys[pygame.K_LEFT]  or keys[pygame.K_a]: self.x -= self.speed
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]: self.x += self.speed
        if keys[pygame.K_UP]    or keys[pygame.K_w]: self.y -= self.speed
        if keys[pygame.K_DOWN]  or keys[pygame.K_s]: self.y += self.speed
        self.x = max(0, min(W - self.w, self.x))
        self.y = max(H // 2, min(H - self.h - 10, self.y))

        # Timers
        if self.shoot_cooldown > 0:    self.shoot_cooldown -= 1
        if self.rapid_fire_timer > 0:  self.rapid_fire_timer -= 1
        if self.shield_timer > 0:      self.shield_timer -= 1
        if self.triple_shot_timer > 0: self.triple_shot_timer -= 1
        if self.invincible_timer > 0:  self.invincible_timer -= 1

        self.engine_anim = (self.engine_anim + 1) % 10
        rate = 6 if self.rapid_fire_timer > 0 else self.shoot_rate
        return rate

    def shoot(self, bullets, rate):
        if self.shoot_cooldown == 0:
            cx = self.x + self.w // 2
            if self.triple_shot_timer > 0:
                for dx in [-14, 0, 14]:
                    bullets.append(Bullet(cx + dx - 2, self.y, -13, NEON_GREEN))
                play_sfx("shoot2")
            else:
                bullets.append(Bullet(cx - 2, self.y, -13, NEON_BLUE))
                play_sfx("shoot")
            self.shoot_cooldown = rate

    def take_hit(self):
        if self.shield_timer > 0:
            self.shield_timer = 0
            play_sfx("hit")
            return False   # shield absorbed
        if self.invincible_timer > 0:
            return False
        self.lives -= 1
        self.invincible_timer = 90
        play_sfx("explode")
        return True

    def draw(self, surf):
        cx = self.x + self.w // 2
        # Blink when invincible
        if self.invincible_timer > 0 and (self.invincible_timer // 5) % 2:
            return

        # Engine flame
        flame_h = 10 + self.engine_anim % 6
        flame_color = NEON_ORANGE if self.engine_anim < 5 else NEON_YELLOW
        pygame.draw.polygon(surf, flame_color, [
            (cx - 10, self.y + self.h),
            (cx + 10, self.y + self.h),
            (cx,      self.y + self.h + flame_h)
        ])

        # Ship body (sleek fighter)
        body_color = NEON_BLUE
        # Main hull
        pygame.draw.polygon(surf, body_color, [
            (cx,          self.y),           # nose
            (cx - 20,     self.y + self.h),  # left tail
            (cx,          self.y + self.h - 12),
            (cx + 20,     self.y + self.h),  # right tail
        ])
        # Cockpit
        pygame.draw.ellipse(surf, NEON_GREEN,
                            (cx - 8, self.y + 14, 16, 18))
        # Wing accents
        pygame.draw.polygon(surf, NEON_PINK, [
            (cx - 20, self.y + self.h - 5),
            (cx - 6,  self.y + self.h - 22),
            (cx - 6,  self.y + self.h - 5),
        ])
        pygame.draw.polygon(surf, NEON_PINK, [
            (cx + 20, self.y + self.h - 5),
            (cx + 6,  self.y + self.h - 22),
            (cx + 6,  self.y + self.h - 5),
        ])

        # Shield ring
        if self.shield_timer > 0:
            alpha_val = min(255, self.shield_timer * 4)
            pygame.draw.circle(surf, NEON_GREEN,
                               (cx, self.y + self.h // 2), 34, 2)

    def rect(self):
        return pygame.Rect(self.x + 6, self.y + 6, self.w - 12, self.h - 12)

class Enemy:
    def __init__(self, kind="normal"):
        self.kind = kind
        self.w, self.h = 48, 42

        if kind == "normal":
            self.hp = self.max_hp = 1
            self.speed = random.uniform(1.5, 2.5)
            self.color = NEON_RED
            self.score_val = 10
        elif kind == "fast":
            self.hp = self.max_hp = 1
            self.speed = random.uniform(3.0, 4.5)
            self.color = NEON_YELLOW
            self.score_val = 20
        elif kind == "tank":
            self.hp = self.max_hp = 4
            self.speed = random.uniform(0.8, 1.3)
            self.color = NEON_ORANGE
            self.score_val = 40
            self.w, self.h = 56, 50

        self.x = random.randint(10, W - self.w - 10)
        self.y = -self.h - random.randint(0, 200)
        self.shoot_timer = random.randint(60, 180)
        self.wobble = random.uniform(0, math.pi * 2)
        self.wobble_amp = random.uniform(0.5, 1.5) if kind != "fast" else 0.2

    def update(self):
        self.y += self.speed
        self.wobble += 0.05
        self.x += math.sin(self.wobble) * self.wobble_amp
        self.x = max(0, min(W - self.w, self.x))
        self.shoot_timer -= 1

    def should_shoot(self):
        if self.shoot_timer <= 0:
            self.shoot_timer = random.randint(80, 200)
            return True
        return False

    def draw(self, surf):
        cx = int(self.x + self.w / 2)
        cy = int(self.y + self.h / 2)
        # HP bar
        if self.max_hp > 1:
            bar_w = self.w
            filled = int(bar_w * (self.hp / self.max_hp))
            pygame.draw.rect(surf, (60, 0, 0),    (self.x, self.y - 8, bar_w, 5))
            pygame.draw.rect(surf, NEON_RED,       (self.x, self.y - 8, filled, 5))

        # Body shape per type
        if self.kind == "normal":
            # Saucer shape
            pygame.draw.ellipse(surf, self.color, (self.x + 4, self.y + 14, self.w - 8, 18))
            pygame.draw.ellipse(surf, NEON_PINK,  (self.x + 12, self.y + 6, self.w - 24, 20))
            pygame.draw.circle(surf, WHITE, (cx, cy - 4), 6)
        elif self.kind == "fast":
            # Arrow/needle shape
            pygame.draw.polygon(surf, self.color, [
                (cx,          self.y + self.h),
                (cx - 16,     self.y),
                (cx,          self.y + 12),
                (cx + 16,     self.y),
            ])
            pygame.draw.circle(surf, WHITE, (cx, int(self.y + self.h * 0.6)), 5)
        elif self.kind == "tank":
            # Heavy boxy ship
            pygame.draw.rect(surf, self.color, (self.x + 6, self.y + 8, self.w - 12, self.h - 12), border_radius=6)
            pygame.draw.rect(surf, NEON_ORANGE, (self.x + 14, self.y + 2, self.w - 28, 16), border_radius=4)
            # Side cannons
            pygame.draw.rect(surf, NEON_RED, (self.x,      self.y + 18, 8, 20), border_radius=2)
            pygame.draw.rect(surf, NEON_RED, (self.x + self.w - 8, self.y + 18, 8, 20), border_radius=2)

    def rect(self):
        return pygame.Rect(self.x + 4, self.y + 4, self.w - 8, self.h - 8)

    def off_screen(self):
        return self.y > H + 10

class Boss:
    def __init__(self, wave):
        self.w, self.h = 140, 90
        self.x = W // 2 - self.w // 2
        self.y = -self.h
        self.max_hp = 20 + wave * 10
        self.hp = self.max_hp
        self.speed = 1.2
        self.direction = 1
        self.phase = "enter"   # enter → fight → rage
        self.shoot_timer = 0
        self.score_val = 500 + wave * 100
        self.anim = 0

    def update(self):
        self.anim += 1
        if self.phase == "enter":
            self.y += 2
            if self.y >= 40:
                self.phase = "fight"
        else:
            self.x += self.speed * self.direction
            if self.x <= 0 or self.x >= W - self.w:
                self.direction *= -1
            if self.hp < self.max_hp * 0.35 and self.phase != "rage":
                self.phase = "rage"
                self.speed = 2.5
        self.shoot_timer -= 1

    def should_shoot(self):
        rate = 35 if self.phase == "rage" else 55
        if self.shoot_timer <= 0:
            self.shoot_timer = rate
            return True
        return False

    def draw(self, surf):
        cx = int(self.x + self.w / 2)
        cy = int(self.y + self.h / 2)

        # Glow aura
        if self.phase == "rage":
            glow_c = (80, 0, 0)
        else:
            glow_c = (0, 0, 60)
        pygame.draw.ellipse(surf, glow_c,
                            (self.x - 10, self.y - 8, self.w + 20, self.h + 16))

        # Main body
        col = NEON_RED if self.phase == "rage" else NEON_ORANGE
        pygame.draw.rect(surf, col, (self.x + 20, self.y + 10, self.w - 40, self.h - 20), border_radius=10)
        # Side wings
        pygame.draw.polygon(surf, col, [
            (self.x,      self.y + 30),
            (self.x + 30, self.y + 10),
            (self.x + 30, self.y + self.h - 10),
        ])
        pygame.draw.polygon(surf, col, [
            (self.x + self.w,      self.y + 30),
            (self.x + self.w - 30, self.y + 10),
            (self.x + self.w - 30, self.y + self.h - 10),
        ])
        # Core
        core_col = NEON_YELLOW if self.anim % 20 < 10 else NEON_PINK
        pygame.draw.circle(surf, core_col, (cx, cy), 18)
        pygame.draw.circle(surf, WHITE,    (cx, cy), 8)
        # Cannons
        pygame.draw.rect(surf, PURPLE, (cx - 40, self.y + self.h - 8, 14, 22), border_radius=3)
        pygame.draw.rect(surf, PURPLE, (cx - 7,  self.y + self.h - 8, 14, 22), border_radius=3)
        pygame.draw.rect(surf, PURPLE, (cx + 26, self.y + self.h - 8, 14, 22), border_radius=3)

        # HP bar
        bar_w = self.w + 20
        bx = self.x - 10
        filled = int(bar_w * (self.hp / self.max_hp))
        pygame.draw.rect(surf, (60, 0, 0),  (bx, self.y - 18, bar_w, 10), border_radius=3)
        pygame.draw.rect(surf, NEON_RED,    (bx, self.y - 18, filled, 10), border_radius=3)
        lbl = FONT_SMALL.render("BOSS", True, NEON_YELLOW)
        surf.blit(lbl, (bx + bar_w // 2 - lbl.get_width() // 2, self.y - 34))

    def rect(self):
        return pygame.Rect(self.x + 10, self.y + 5, self.w - 20, self.h - 10)

    def get_shoot_positions(self):
        cx = self.x + self.w // 2
        by = self.y + self.h + 14
        if self.phase == "rage":
            return [(cx - 40, by), (cx, by), (cx + 40, by)]
        return [(cx - 33, by), (cx + 20, by)]

POWERUP_TYPES = ["shield", "rapid", "triple"]
POWERUP_COLORS = {"shield": NEON_GREEN, "rapid": NEON_YELLOW, "triple": NEON_PINK}
POWERUP_SYMBOLS = {"shield": "🛡", "rapid": "", "triple": ""}
POWERUP_LABELS = {"shield": "SHIELD", "rapid": "RAPID", "triple": "TRIPLE"}

class PowerUp:
    def __init__(self, x, y):
        self.kind = random.choice(POWERUP_TYPES)
        self.x, self.y = x, y
        self.w = self.h = 28
        self.speed = 1.8
        self.anim = 0

    def update(self):
        self.y += self.speed
        self.anim += 1

    def draw(self, surf):
        self.anim += 0
        col = POWERUP_COLORS[self.kind]
        pulse = abs(math.sin(self.anim * 0.1)) * 6
        r = int(16 + pulse)
        cx = int(self.x + self.w / 2)
        cy = int(self.y + self.h / 2)
        pygame.draw.circle(surf, col, (cx, cy), r, 2)
        lbl = FONT_SMALL.render(POWERUP_LABELS[self.kind][0], True, col)
        surf.blit(lbl, (cx - lbl.get_width() // 2, cy - lbl.get_height() // 2))

    def rect(self):
        return pygame.Rect(self.x, self.y, self.w, self.h)

    def off_screen(self):
        return self.y > H + 10
def draw_text(surf, text, font, color, x, y, center=False):
    img = font.render(str(text), True, color)
    if center:
        surf.blit(img, (x - img.get_width() // 2, y))
    else:
        surf.blit(img, (x, y))

def draw_hud(surf, player, wave, high_score):
    # Top bar background
    pygame.draw.rect(surf, DARK_BLUE, (0, 0, W, 50))
    pygame.draw.line(surf, NEON_BLUE, (0, 50), (W, 50), 1)

    draw_text(surf, f"SCORE: {player.score:06d}", FONT_MED, NEON_BLUE,  20, 10)
    draw_text(surf, f"BEST:  {high_score:06d}", FONT_MED, NEON_GREEN, 220, 10)
    draw_text(surf, f"WAVE {wave}", FONT_MED, NEON_YELLOW, W // 2, 10, center=True)

    # Lives 
    for i in range(player.lives):
        lx = W - 40 - i * 30
        pygame.draw.polygon(surf, NEON_BLUE, [
            (lx + 10, 12), (lx, 42), (lx + 10, 36), (lx + 20, 42)
        ])

    # Power-up indicators
    px = 20
    if player.rapid_fire_timer > 0:
        draw_text(surf, f"{player.rapid_fire_timer // 60 + 1}s", FONT_SMALL, NEON_YELLOW, px, 56)
        px += 70
    if player.shield_timer > 0:
        draw_text(surf, f"{player.shield_timer // 60 + 1}s", FONT_SMALL, NEON_GREEN, px, 56)
        px += 70
    if player.triple_shot_timer > 0:
        draw_text(surf, f"{player.triple_shot_timer // 60 + 1}s", FONT_SMALL, NEON_PINK, px, 56)

def draw_start_screen(surf):
    surf.fill(BLACK)
    for s in STARS: s.update(); s.draw(surf)
    
    title = FONT_BIG.render("GALACTIC DEFENDER", True, NEON_BLUE)
    surf.blit(title, (W // 2 - title.get_width() // 2, 160))
    sub = FONT_MED.render("PRESS  SPACE  TO  START", True, NEON_GREEN)
    surf.blit(sub, (W // 2 - sub.get_width() // 2, 260))
    controls = [
        "WASD / ARROWS  →  Move",
        "SPACE          →  Shoot",
        "Collect power-ups  →  Special abilities",
        "Survive the waves & defeat the BOSS!",
    ]
    for i, line in enumerate(controls):
        t = FONT_SMALL.render(line, True, WHITE)
        surf.blit(t, (W // 2 - t.get_width() // 2, 360 + i * 32))

def draw_gameover_screen(surf, score, high_score, new_best):
    surf.fill(BLACK)
    for s in STARS: s.update(); s.draw(surf)
    t = FONT_BIG.render("GAME  OVER", True, NEON_RED)
    surf.blit(t, (W // 2 - t.get_width() // 2, 200))
    s_txt = FONT_MED.render(f"SCORE: {score}", True, NEON_YELLOW)
    surf.blit(s_txt, (W // 2 - s_txt.get_width() // 2, 290))
    if new_best:
        nb = FONT_MED.render("NEW HIGH SCORE!", True, NEON_GREEN)
        surf.blit(nb, (W // 2 - nb.get_width() // 2, 340))
    h_txt = FONT_MED.render(f"BEST:  {high_score}", True, NEON_GREEN)
    surf.blit(h_txt, (W // 2 - h_txt.get_width() // 2, 390))
    r_txt = FONT_MED.render("PRESS  SPACE  TO  RETRY", True, WHITE)
    surf.blit(r_txt, (W // 2 - r_txt.get_width() // 2, 460))

def draw_wave_banner(surf, wave, timer):
    if timer > 0:
        alpha = min(255, timer * 8)
        txt = FONT_BIG.render(f"— WAVE  {wave} —", True, NEON_YELLOW)
        x = W // 2 - txt.get_width() // 2
        surf.blit(txt, (x, H // 2 - 30))

def spawn_wave(wave):
    enemies = []
    count_n = 4 + wave * 2
    count_f = wave
    count_t = wave // 2
    for _ in range(count_n): enemies.append(Enemy("normal"))
    for _ in range(count_f): enemies.append(Enemy("fast"))
    for _ in range(count_t): enemies.append(Enemy("tank"))
    return enemies


def game_loop(high_score):
    global _beat_idx
    player = Player()
    bullets = []       # player bullets
    e_bullets = []     # enemy bullets
    enemies = []
    powerups = []
    boss = None
    wave = 1
    wave_banner_timer = 0
    spawn_delay = 0    # small delay between waves
    boss_wave_interval = 3  # boss every N waves
    global _beat_idx

    enemies = spawn_wave(wave)
    wave_banner_timer = 30

    running = True
    while running:
        clock.tick(FPS)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type == MUSIC_EVENT:
                _beat_sounds[_beat_idx % len(_beat_sounds)].play()
                _beat_idx += 1

        keys = pygame.key.get_pressed()
        rate = player.update(keys)

        if keys[pygame.K_SPACE]:
            player.shoot(bullets, rate)

        for b in bullets[:]:
            b.update()
            if b.off_screen(): bullets.remove(b)

        for b in e_bullets[:]:
            b.update()
            if b.off_screen(): e_bullets.remove(b)

       
        for e in enemies[:]:
            e.update()
            if e.off_screen():
                enemies.remove(e)
                continue
            if e.should_shoot():
                cx = e.x + e.w // 2
                e_bullets.append(Bullet(cx - 2, e.y + e.h, 4.5, NEON_RED, is_enemy=True))

        if boss:
            boss.update()
            if boss.should_shoot():
                for (bx, by) in boss.get_shoot_positions():
                    e_bullets.append(Bullet(bx, by, 5, NEON_PINK, is_enemy=True))

        for p in powerups[:]:
            p.update()
            if p.off_screen(): powerups.remove(p)

        
        for b in bullets[:]:
            hit = False
            for e in enemies[:]:
                if b.rect().colliderect(e.rect()):
                    e.hp -= 1
                    spawn_explosion(e.x + e.w // 2, e.y + e.h // 2, e.color, 12)
                    bullets.remove(b)
                    if e.hp <= 0:
                        player.score += e.score_val
                        enemies.remove(e)
                        play_sfx("explode")
                        if random.random() < 0.18:
                            powerups.append(PowerUp(e.x, e.y))
                    else:
                        play_sfx("hit")
                    hit = True
                    break
            if hit: continue
            if boss and b.rect().colliderect(boss.rect()):
                boss.hp -= 1
                spawn_explosion(b.x, b.y, NEON_ORANGE, 6)
                bullets.remove(b)
                if boss.hp <= 0:
                    player.score += boss.score_val
                    spawn_explosion(boss.x + boss.w // 2, boss.y + boss.h // 2, NEON_RED, 40)
                    play_sfx("explode")
                    boss = None

     
        for b in e_bullets[:]:
            if b.rect().colliderect(player.rect()):
                e_bullets.remove(b)
                if player.take_hit():
                    spawn_explosion(player.x + player.w // 2, player.y, NEON_BLUE, 20)
                break

        for e in enemies[:]:
            if e.rect().colliderect(player.rect()):
                enemies.remove(e)
                spawn_explosion(e.x + e.w // 2, e.y, e.color)
                player.take_hit()

        # ── COLLECT POWERUPS ──
        for p in powerups[:]:
            if p.rect().colliderect(player.rect()):
                powerups.remove(p)
                play_sfx("powerup")
                if p.kind == "shield":  player.shield_timer      = 300
                if p.kind == "rapid":   player.rapid_fire_timer  = 300
                if p.kind == "triple":  player.triple_shot_timer = 300

        # ── WAVE LOGIC ──
        if not enemies and not boss and spawn_delay <= 0:
            wave += 1
            play_sfx("levelup")
            wave_banner_timer = 30
            if wave % boss_wave_interval == 0:
                boss = Boss(wave)
                play_sfx("boss")
            else:
                enemies = spawn_wave(wave)
            spawn_delay = 90

        if spawn_delay > 0: spawn_delay -= 1
        if wave_banner_timer > 0: wave_banner_timer -= 1

        # ── GAME OVER CHECK ──
        if player.lives <= 0:
            new_best = player.score > high_score
            if new_best: high_score = player.score
            return "gameover", player.score, high_score, new_best

        # ── DRAW ──
        screen.fill(BLACK)

        for s in STARS: s.update(); s.draw(screen)

        # Grid overlay (subtle)
        for gx in range(0, W, 80):
            pygame.draw.line(screen, (15, 15, 40), (gx, 50), (gx, H), 1)
        for gy in range(50, H, 80):
            pygame.draw.line(screen, (15, 15, 40), (0, gy), (W, gy), 1)

        # Draw everything
        for e in enemies:   e.draw(screen)
        if boss:            boss.draw(screen)
        for b in bullets:   b.draw(screen)
        for b in e_bullets: b.draw(screen)
        for p in powerups:  p.draw(screen)
        player.draw(screen)
        update_particles(); draw_particles(screen)

        draw_hud(screen, player, wave, high_score)
        draw_wave_banner(screen, wave, wave_banner_timer)

        pygame.display.flip()

    return "quit", player.score, high_score, False

# ─────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────
def main():
    global _beat_idx
    high_score = 0
    state = "start"
    score = 0
    new_best = False

    while True:
        clock.tick(FPS)

        if state == "start":
            draw_start_screen(screen)
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.QUIT: pygame.quit(); sys.exit()
                if event.type == MUSIC_EVENT:
                    _beat_sounds[_beat_idx % len(_beat_sounds)].play()
                    _beat_idx += 1
                if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                    state = "game"

        elif state == "game":
            result, score, high_score, new_best = game_loop(high_score)
            if result == "quit": pygame.quit(); sys.exit()
            state = "gameover"
            play_sfx("gameover")

        elif state == "gameover":
            draw_gameover_screen(screen, score, high_score, new_best)
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.QUIT: pygame.quit(); sys.exit()
                if event.type == MUSIC_EVENT:
                    _beat_sounds[_beat_idx % len(_beat_sounds)].play()
                    _beat_idx += 1
                if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                    state = "game"

if __name__ == "__main__":
    main()