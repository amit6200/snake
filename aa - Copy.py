#!/usr/bin/env python3
"""
Professional Snake Evolution Game
--------------------------------
A modern, smooth-movement snake game with power-ups, particle effects,
sound, menus, and persistent high scores. Built with Pygame.
"""

import pygame
import random
import sys
import math
import json
import os
from collections import deque

# Initialize Pygame and mixer
pygame.init()
pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)

# ----------------------------------------------------------------------
# Constants & Configuration
# ----------------------------------------------------------------------
WINDOW_WIDTH = 900
WINDOW_HEIGHT = 700
PLAY_AREA_TOP = 60
PLAY_AREA_BOTTOM = WINDOW_HEIGHT - 20
PLAY_AREA_LEFT = 20
PLAY_AREA_RIGHT = WINDOW_WIDTH - 20
PLAY_WIDTH = PLAY_AREA_RIGHT - PLAY_AREA_LEFT
PLAY_HEIGHT = PLAY_AREA_BOTTOM - PLAY_AREA_TOP

CELL_SIZE = 30  # visual cell size for food placement
SEGMENT_RADIUS = 12
SEGMENT_SPACING = 20
BASE_SPEED = 180  # pixels per second
MAX_SPEED = 350
SPEED_INCREMENT = 15
INITIAL_SEGMENTS = 3
SEGMENTS_PER_FOOD = 2

POWERUP_DURATION = 5.0  # seconds
POWERUP_SPAWN_CHANCE = 0.15  # per food eaten

# Colors (modern, neon-like palette)
COLORS = {
    'background': (15, 20, 25),
    'play_area': (25, 30, 35),
    'grid_line': (35, 45, 55),
    'snake_head': (0, 230, 118),
    'snake_body': (0, 200, 83),
    'snake_outline': (220, 255, 230),
    'food': (255, 82, 82),
    'food_glow': (255, 150, 150),
    'powerup_speed': (255, 235, 59),
    'powerup_invincible': (0, 229, 255),
    'powerup_shrink': (186, 104, 200),
    'powerup_double': (255, 152, 0),
    'ui_text': (220, 220, 220),
    'ui_highlight': (255, 255, 255),
    'menu_title': (0, 230, 118),
    'menu_option': (200, 200, 200),
    'menu_option_hover': (255, 255, 255),
    'overlay': (0, 0, 0, 160),
}

GAME_STATES = ['MENU', 'DIFFICULTY', 'HIGH_SCORES', 'PLAYING', 'PAUSED', 'GAME_OVER']
DIFFICULTIES = {
    'EASY': {'speed': 150, 'powerup_chance': 0.25},
    'MEDIUM': {'speed': 210, 'powerup_chance': 0.15},
    'HARD': {'speed': 280, 'powerup_chance': 0.08},
}
HIGH_SCORE_FILE = 'snake_scores.json'

# ----------------------------------------------------------------------
# Utility Functions
# ----------------------------------------------------------------------
def generate_sound(frequency=440, duration=0.1, volume=0.5):
    """Generate a simple sine wave sound as bytes (no external files)."""
    sample_rate = 22050
    n_samples = int(sample_rate * duration)
    if n_samples < 1:
        n_samples = 1
    # Create a raw bytes array for 16-bit signed PCM
    raw = bytearray()
    for i in range(n_samples):
        t = i / sample_rate
        value = int(math.sin(2 * math.pi * frequency * t) * 32767 * volume)
        # clamp to 16-bit signed range
        if value > 32767:
            value = 32767
        elif value < -32768:
            value = -32768
        raw += value.to_bytes(2, 'little', signed=True)
    # Duplicate for stereo
    stereo = raw + raw
    return pygame.mixer.Sound(buffer=stereo)

# Pre-generate common sounds
sound_eat = generate_sound(800, 0.08, 0.6)
sound_powerup = generate_sound(1200, 0.15, 0.7)
sound_die = generate_sound(200, 0.4, 0.8)
sound_menu = generate_sound(600, 0.05, 0.4)

# ----------------------------------------------------------------------
# Particle System
# ----------------------------------------------------------------------
class Particle:
    def __init__(self, pos, color, velocity, lifetime):
        self.pos = pygame.Vector2(pos)
        self.velocity = pygame.Vector2(velocity)
        self.lifetime = lifetime
        self.age = 0.0
        self.color = color
        self.radius = random.uniform(2, 5)

    def update(self, dt):
        self.pos += self.velocity * dt
        self.age += dt
        self.lifetime -= dt
        return self.lifetime > 0

    def draw(self, surface):
        alpha = max(0, int(255 * (1 - self.age / (self.age + self.lifetime))))
        color = (*self.color[:3], alpha)
        pygame.draw.circle(surface, color, (int(self.pos.x), int(self.pos.y)), int(self.radius))

class ParticleManager:
    def __init__(self):
        self.particles = []

    def emit(self, pos, color, count=10, speed=50, lifetime=0.5):
        for _ in range(count):
            angle = random.uniform(0, 2 * math.pi)
            vel = pygame.Vector2(math.cos(angle), math.sin(angle)) * speed * random.uniform(0.5, 1.5)
            self.particles.append(Particle(pos, color, vel, lifetime))

    def update(self, dt):
        self.particles = [p for p in self.particles if p.update(dt)]

    def draw(self, surface):
        for p in self.particles:
            p.draw(surface)

# ----------------------------------------------------------------------
# Power‑Up System
# ----------------------------------------------------------------------
class PowerUp:
    TYPES = {
        'speed_boost': {'color': COLORS['powerup_speed'], 'label': 'SPEED'},
        'invincible': {'color': COLORS['powerup_invincible'], 'label': 'INVINCIBLE'},
        'shrink': {'color': COLORS['powerup_shrink'], 'label': 'SHRINK'},
        'double_points': {'color': COLORS['powerup_double'], 'label': 'X2'},
    }

    def __init__(self, pos, pu_type):
        self.pos = pygame.Vector2(pos)
        self.type = pu_type
        self.color = self.TYPES[pu_type]['color']
        self.radius = 12
        self.pulse = 0.0

    def update(self, dt):
        self.pulse += dt * 5

    def draw(self, surface):
        # Pulsing glow
        glow_radius = self.radius + math.sin(self.pulse) * 4
        alpha = 100 + int(math.sin(self.pulse) * 50)
        glow_color = (*self.color, alpha)
        pygame.draw.circle(surface, glow_color, (int(self.pos.x), int(self.pos.y)), int(glow_radius))
        pygame.draw.circle(surface, self.color, (int(self.pos.x), int(self.pos.y)), self.radius)
        # Label
        font = pygame.font.Font(None, 18)
        text = font.render(self.TYPES[self.type]['label'], True, (0, 0, 0))
        text_rect = text.get_rect(center=self.pos)
        surface.blit(text, text_rect)

# ----------------------------------------------------------------------
# Snake (smooth continuous movement)
# ----------------------------------------------------------------------
class Snake:
    def __init__(self, start_pos, length):
        self.segments = deque()
        self.segment_spacing = SEGMENT_SPACING
        # Initialize segments in a straight line to the left
        for i in range(length):
            x = start_pos[0] - i * self.segment_spacing
            self.segments.append(pygame.Vector2(x, start_pos[1]))
        self.direction = pygame.Vector2(1, 0)  # moving right
        self.target_direction = self.direction.copy()
        self.speed = BASE_SPEED
        self.length = length
        self.growing = 0  # number of segments to add (used after eating)
        self.invincible = False

    def change_direction(self, new_dir):
        """Only allow 90° turns, no reversing."""
        if pygame.Vector2(new_dir) + self.direction != pygame.Vector2(0, 0):
            self.target_direction = pygame.Vector2(new_dir).normalize()

    def update(self, dt):
        # Update direction
        self.direction = self.target_direction

        # Move head
        head = self.segments[0]
        head += self.direction * self.speed * dt
        self.segments[0] = head

        # Move body segments to follow the previous one
        for i in range(1, len(self.segments)):
            prev = self.segments[i-1]
            curr = self.segments[i]
            direction = prev - curr
            dist = direction.length()
            if dist > self.segment_spacing:
                direction.scale_to_length(dist - self.segment_spacing)
                curr += direction
            self.segments[i] = curr

        # Handle growing (add segments at tail after eating)
        if self.growing > 0:
            # Add a new segment at the position of the last segment
            tail = self.segments[-1]
            self.segments.append(pygame.Vector2(tail))
            self.growing -= 1
            self.length += 1

    def check_self_collision(self):
        """Check if head touches any body segment (skip first few)."""
        if self.invincible:
            return False
        head = self.segments[0]
        for i, seg in enumerate(self.segments):
            if i == 0:
                continue
            if i < 5:  # skip very close segments
                continue
            if head.distance_to(seg) < SEGMENT_RADIUS * 1.5:
                return True
        return False

    def check_wall_collision(self, bounds):
        """Bounds is (left, top, right, bottom) of play area."""
        head = self.segments[0]
        if (head.x - SEGMENT_RADIUS < bounds[0] or
            head.x + SEGMENT_RADIUS > bounds[2] or
            head.y - SEGMENT_RADIUS < bounds[1] or
            head.y + SEGMENT_RADIUS > bounds[3]):
            return True
        return False

    def eat(self):
        self.growing += SEGMENTS_PER_FOOD
        self.speed = min(self.speed + SPEED_INCREMENT, MAX_SPEED)

    def shrink(self):
        """Remove half the body length (minimum 2 segments)."""
        target_len = max(2, len(self.segments) // 2)
        while len(self.segments) > target_len:
            self.segments.pop()
            self.length -= 1

    def draw(self, surface):
        # Draw body segments with color gradient
        for i in range(len(self.segments)-1, 0, -1):
            # Color gets darker towards tail
            t = i / len(self.segments)
            color = (
                int(COLORS['snake_body'][0] * (1 - t)),
                int(COLORS['snake_body'][1] * (1 - t)),
                int(COLORS['snake_body'][2] * (1 - t))
            )
            pos = self.segments[i]
            pygame.draw.circle(surface, color, (int(pos.x), int(pos.y)), SEGMENT_RADIUS)
            pygame.draw.circle(surface, COLORS['snake_outline'], (int(pos.x), int(pos.y)), SEGMENT_RADIUS, 2)

        # Head
        head = self.segments[0]
        pygame.draw.circle(surface, COLORS['snake_head'], (int(head.x), int(head.y)), SEGMENT_RADIUS + 2)
        pygame.draw.circle(surface, COLORS['snake_outline'], (int(head.x), int(head.y)), SEGMENT_RADIUS + 2, 3)

        # Eyes (two small circles)
        eye_offset = SEGMENT_RADIUS * 0.5
        left_eye = head + self.direction.rotate(90) * eye_offset * 0.7
        right_eye = head + self.direction.rotate(-90) * eye_offset * 0.7
        pygame.draw.circle(surface, (255, 255, 255), (int(left_eye.x), int(left_eye.y)), 4)
        pygame.draw.circle(surface, (255, 255, 255), (int(right_eye.x), int(right_eye.y)), 4)
        pygame.draw.circle(surface, (0, 0, 0), (int(left_eye.x), int(left_eye.y)), 2)
        pygame.draw.circle(surface, (0, 0, 0), (int(right_eye.x), int(right_eye.y)), 2)

# ----------------------------------------------------------------------
# Food
# ----------------------------------------------------------------------
class Food:
    def __init__(self, pos):
        self.pos = pygame.Vector2(pos)
        self.radius = 8
        self.pulse = 0.0

    def update(self, dt):
        self.pulse += dt * 4

    def draw(self, surface):
        # Pulsing glow
        glow_radius = self.radius + math.sin(self.pulse) * 3
        glow_alpha = 100 + int(math.sin(self.pulse) * 60)
        glow_color = (*COLORS['food_glow'][:3], glow_alpha)
        pygame.draw.circle(surface, glow_color, (int(self.pos.x), int(self.pos.y)), int(glow_radius))
        pygame.draw.circle(surface, COLORS['food'], (int(self.pos.x), int(self.pos.y)), self.radius)
        pygame.draw.circle(surface, (255, 255, 255), (int(self.pos.x), int(self.pos.y)), self.radius, 2)

# ----------------------------------------------------------------------
# High Score Manager
# ----------------------------------------------------------------------
class HighScoreManager:
    def __init__(self):
        self.scores = self.load()

    def load(self):
        if os.path.exists(HIGH_SCORE_FILE):
            try:
                with open(HIGH_SCORE_FILE, 'r') as f:
                    return json.load(f)
            except:
                pass
        return []

    def save(self):
        with open(HIGH_SCORE_FILE, 'w') as f:
            json.dump(self.scores, f)

    def add_score(self, name, score):
        self.scores.append({'name': name, 'score': score})
        self.scores.sort(key=lambda x: x['score'], reverse=True)
        self.scores = self.scores[:10]  # keep top 10
        self.save()

    def get_top(self):
        return self.scores[:10]

# ----------------------------------------------------------------------
# Main Game Class
# ----------------------------------------------------------------------
class SnakeGame:
    def __init__(self):
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        pygame.display.set_caption("🐍 Snake Evolution Pro")
        self.clock = pygame.time.Clock()
        self.font_large = pygame.font.Font(None, 72)
        self.font_medium = pygame.font.Font(None, 36)
        self.font_small = pygame.font.Font(None, 24)
        self.state = 'MENU'
        self.difficulty = 'MEDIUM'
        self.high_scores = HighScoreManager()
        self.reset_game()

    def reset_game(self):
        """Initialize/reset game variables."""
        # Play area bounds
        self.bounds = (PLAY_AREA_LEFT, PLAY_AREA_TOP, PLAY_AREA_RIGHT, PLAY_AREA_BOTTOM)

        # Snake starts in the middle
        start_x = PLAY_AREA_LEFT + PLAY_WIDTH // 2
        start_y = PLAY_AREA_TOP + PLAY_HEIGHT // 2
        self.snake = Snake((start_x, start_y), INITIAL_SEGMENTS)
        self.snake.speed = DIFFICULTIES[self.difficulty]['speed']

        self.food = self.spawn_food()
        self.powerups = []
        self.particles = ParticleManager()
        self.score = 0
        self.combo = 0
        self.combo_timer = 0.0
        self.active_effects = {}  # e.g., {'double_points': remaining time}
        self.game_time = 0.0
        self.screen_shake = 0.0
        self.screen_shake_intensity = 0.0

    def spawn_food(self):
        """Place food at a random cell within play area, not too close to snake head."""
        while True:
            cell_x = random.randint(0, (PLAY_WIDTH // CELL_SIZE) - 1)
            cell_y = random.randint(0, (PLAY_HEIGHT // CELL_SIZE) - 1)
            pos = (PLAY_AREA_LEFT + cell_x * CELL_SIZE + CELL_SIZE//2,
                   PLAY_AREA_TOP + cell_y * CELL_SIZE + CELL_SIZE//2)
            pos_vec = pygame.Vector2(pos)
            if pos_vec.distance_to(self.snake.segments[0]) > 150:
                return Food(pos)

    def spawn_powerup(self):
        if random.random() < DIFFICULTIES[self.difficulty]['powerup_chance']:
            # Choose type
            types = list(PowerUp.TYPES.keys())
            weights = [0.3, 0.25, 0.2, 0.25]  # speed_boost, invincible, shrink, double_points
            pu_type = random.choices(types, weights=weights, k=1)[0]
            # Random position on grid
            cell_x = random.randint(0, (PLAY_WIDTH // CELL_SIZE) - 1)
            cell_y = random.randint(0, (PLAY_HEIGHT // CELL_SIZE) - 1)
            pos = (PLAY_AREA_LEFT + cell_x * CELL_SIZE + CELL_SIZE//2,
                   PLAY_AREA_TOP + cell_y * CELL_SIZE + CELL_SIZE//2)
            self.powerups.append(PowerUp(pos, pu_type))

    def handle_input(self):
        """Process pygame events based on current state."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit_game()

            if self.state == 'MENU':
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_RETURN:
                        sound_menu.play()
                        self.state = 'DIFFICULTY'
                    elif event.key == pygame.K_h:
                        sound_menu.play()
                        self.state = 'HIGH_SCORES'
                    elif event.key == pygame.K_ESCAPE:
                        self.quit_game()

            elif self.state == 'DIFFICULTY':
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_1:
                        self.difficulty = 'EASY'
                        sound_menu.play()
                        self.start_game()
                    elif event.key == pygame.K_2:
                        self.difficulty = 'MEDIUM'
                        sound_menu.play()
                        self.start_game()
                    elif event.key == pygame.K_3:
                        self.difficulty = 'HARD'
                        sound_menu.play()
                        self.start_game()
                    elif event.key == pygame.K_ESCAPE:
                        self.state = 'MENU'

            elif self.state == 'HIGH_SCORES':
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE or event.key == pygame.K_RETURN:
                        self.state = 'MENU'

            elif self.state == 'PLAYING':
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self.state = 'PAUSED'
                    elif event.key == pygame.K_UP or event.key == pygame.K_w:
                        self.snake.change_direction((0, -1))
                    elif event.key == pygame.K_DOWN or event.key == pygame.K_s:
                        self.snake.change_direction((0, 1))
                    elif event.key == pygame.K_LEFT or event.key == pygame.K_a:
                        self.snake.change_direction((-1, 0))
                    elif event.key == pygame.K_RIGHT or event.key == pygame.K_d:
                        self.snake.change_direction((1, 0))

            elif self.state == 'PAUSED':
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE or event.key == pygame.K_p:
                        self.state = 'PLAYING'
                    elif event.key == pygame.K_q:
                        self.state = 'MENU'

            elif self.state == 'GAME_OVER':
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_RETURN:
                        self.reset_game()
                        self.state = 'PLAYING'
                    elif event.key == pygame.K_ESCAPE:
                        self.state = 'MENU'

    def start_game(self):
        self.reset_game()
        self.state = 'PLAYING'

    def update(self, dt):
        """Update game logic only when playing."""
        if self.state != 'PLAYING':
            return

        # Update snake
        self.snake.update(dt)
        self.game_time += dt

        # Update food and powerups
        self.food.update(dt)
        for pu in self.powerups:
            pu.update(dt)

        # Update particles
        self.particles.update(dt)

        # Update combo timer
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo = 0

        # Update active effects timers
        for effect in list(self.active_effects.keys()):
            self.active_effects[effect] -= dt
            if self.active_effects[effect] <= 0:
                # Remove effect
                if effect == 'speed_boost':
                    self.snake.speed = DIFFICULTIES[self.difficulty]['speed']
                elif effect == 'invincible':
                    self.snake.invincible = False
                del self.active_effects[effect]

        # Check collisions
        head = self.snake.segments[0]

        # Food collision
        if head.distance_to(self.food.pos) < SEGMENT_RADIUS + self.food.radius:
            points = 10
            if 'double_points' in self.active_effects:
                points *= 2
            self.score += points
            self.snake.eat()
            self.particles.emit(self.food.pos, COLORS['food'], 15, 80, 0.4)
            sound_eat.play()
            self.food = self.spawn_food()
            self.combo += 1
            self.combo_timer = 2.0  # reset combo window
            self.spawn_powerup()

        # PowerUp collision
        for pu in self.powerups[:]:
            if head.distance_to(pu.pos) < SEGMENT_RADIUS + pu.radius:
                self.activate_powerup(pu.type)
                self.particles.emit(pu.pos, pu.color, 20, 100, 0.5)
                sound_powerup.play()
                self.powerups.remove(pu)

        # Wall collision
        if self.snake.check_wall_collision(self.bounds):
            self.game_over_trigger()

        # Self collision
        if self.snake.check_self_collision():
            self.game_over_trigger()

        # Screen shake decay
        if self.screen_shake > 0:
            self.screen_shake -= dt

    def activate_powerup(self, pu_type):
        if pu_type == 'speed_boost':
            self.snake.speed = min(self.snake.speed * 1.8, MAX_SPEED * 1.5)
            self.active_effects['speed_boost'] = POWERUP_DURATION
        elif pu_type == 'invincible':
            self.snake.invincible = True
            self.active_effects['invincible'] = POWERUP_DURATION
        elif pu_type == 'shrink':
            self.snake.shrink()
            self.particles.emit(self.snake.segments[0], COLORS['powerup_shrink'], 10, 60, 0.4)
        elif pu_type == 'double_points':
            self.active_effects['double_points'] = POWERUP_DURATION

    def game_over_trigger(self):
        self.state = 'GAME_OVER'
        self.screen_shake = 0.5
        self.screen_shake_intensity = 8
        sound_die.play()
        # Save high score
        if self.score > 0:
            self.high_scores.add_score('Player', self.score)

    def draw_grid(self):
        """Draw subtle grid lines in the play area."""
        for x in range(PLAY_AREA_LEFT, PLAY_AREA_RIGHT, CELL_SIZE):
            pygame.draw.line(self.screen, COLORS['grid_line'], (x, PLAY_AREA_TOP), (x, PLAY_AREA_BOTTOM), 1)
        for y in range(PLAY_AREA_TOP, PLAY_AREA_BOTTOM, CELL_SIZE):
            pygame.draw.line(self.screen, COLORS['grid_line'], (PLAY_AREA_LEFT, y), (PLAY_AREA_RIGHT, y), 1)

    def draw_hud(self):
        """Draw score, combo, effects, etc."""
        score_text = self.font_medium.render(f"Score: {self.score}", True, COLORS['ui_text'])
        self.screen.blit(score_text, (PLAY_AREA_LEFT + 10, 20))
        high_text = self.font_small.render(f"Best: {self.high_scores.get_top()[0]['score'] if self.high_scores.get_top() else 0}", True, COLORS['ui_highlight'])
        self.screen.blit(high_text, (PLAY_AREA_LEFT + 200, 25))
        if self.combo > 1:
            combo_text = self.font_medium.render(f"Combo x{self.combo}", True, (255, 200, 0))
            self.screen.blit(combo_text, (PLAY_AREA_LEFT + 10, 45))
        # Active effects
        y_off = 20
        for effect, timer in self.active_effects.items():
            label = effect.replace('_', ' ').upper()
            txt = self.font_small.render(f"{label}: {timer:.1f}s", True, COLORS['ui_highlight'])
            self.screen.blit(txt, (PLAY_AREA_RIGHT - 200, y_off))
            y_off += 25

    def draw_menu(self):
        """Main menu screen."""
        self.screen.fill(COLORS['background'])
        title = self.font_large.render("SNAKE EVOLUTION", True, COLORS['menu_title'])
        title_rect = title.get_rect(center=(WINDOW_WIDTH//2, 150))
        self.screen.blit(title, title_rect)

        instructions = [
            "Press ENTER to Play",
            "Press H for High Scores",
            "Press ESC to Quit"
        ]
        for i, line in enumerate(instructions):
            color = COLORS['menu_option_hover'] if i == 0 else COLORS['menu_option']
            txt = self.font_medium.render(line, True, color)
            rect = txt.get_rect(center=(WINDOW_WIDTH//2, 300 + i * 60))
            self.screen.blit(txt, rect)

    def draw_difficulty_menu(self):
        """Difficulty selection screen."""
        self.screen.fill(COLORS['background'])
        title = self.font_large.render("SELECT DIFFICULTY", True, COLORS['menu_title'])
        title_rect = title.get_rect(center=(WINDOW_WIDTH//2, 150))
        self.screen.blit(title, title_rect)
        options = [
            ("1 - EASY (slow, more power-ups)", 'EASY'),
            ("2 - MEDIUM (balanced)", 'MEDIUM'),
            ("3 - HARD (fast, fewer power-ups)", 'HARD')
        ]
        for i, (text, diff) in enumerate(options):
            color = COLORS['menu_option_hover'] if self.difficulty == diff else COLORS['menu_option']
            txt = self.font_medium.render(text, True, color)
            rect = txt.get_rect(center=(WINDOW_WIDTH//2, 280 + i * 60))
            self.screen.blit(txt, rect)
        back = self.font_small.render("ESC to go back", True, COLORS['ui_text'])
        self.screen.blit(back, (50, WINDOW_HEIGHT - 50))

    def draw_high_scores(self):
        """High score table."""
        self.screen.fill(COLORS['background'])
        title = self.font_large.render("HIGH SCORES", True, COLORS['menu_title'])
        title_rect = title.get_rect(center=(WINDOW_WIDTH//2, 100))
        self.screen.blit(title, title_rect)
        scores = self.high_scores.get_top()
        if not scores:
            no_scores = self.font_medium.render("No scores yet", True, COLORS['ui_text'])
            self.screen.blit(no_scores, (WINDOW_WIDTH//2 - 100, 250))
        else:
            for i, entry in enumerate(scores):
                txt = self.font_medium.render(f"{i+1}. {entry['name']} - {entry['score']}", True, COLORS['ui_text'])
                self.screen.blit(txt, (WINDOW_WIDTH//2 - 150, 200 + i * 40))
        back = self.font_small.render("Press any key to return", True, COLORS['ui_text'])
        self.screen.blit(back, (WINDOW_WIDTH//2 - 100, WINDOW_HEIGHT - 60))

    def draw_game_over(self):
        """Game over overlay."""
        overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        overlay.fill(COLORS['overlay'])
        self.screen.blit(overlay, (0, 0))
        # Game Over text
        game_over = self.font_large.render("GAME OVER", True, (255, 82, 82))
        rect = game_over.get_rect(center=(WINDOW_WIDTH//2, WINDOW_HEIGHT//2 - 60))
        self.screen.blit(game_over, rect)
        score_txt = self.font_medium.render(f"Score: {self.score}", True, COLORS['ui_highlight'])
        rect2 = score_txt.get_rect(center=(WINDOW_WIDTH//2, WINDOW_HEIGHT//2))
        self.screen.blit(score_txt, rect2)
        restart = self.font_medium.render("ENTER to Play Again   ESC to Menu", True, COLORS['ui_text'])
        rect3 = restart.get_rect(center=(WINDOW_WIDTH//2, WINDOW_HEIGHT//2 + 60))
        self.screen.blit(restart, rect3)

    def apply_screen_shake(self):
        """Return offset for screen shake."""
        if self.screen_shake > 0:
            intensity = self.screen_shake_intensity * (self.screen_shake / 0.5)
            dx = random.randint(-int(intensity), int(intensity))
            dy = random.randint(-int(intensity), int(intensity))
            return (dx, dy)
        return (0, 0)

    def draw(self):
        """Render everything."""
        # Clear
        self.screen.fill(COLORS['background'])

        # State-specific drawing
        if self.state == 'MENU':
            self.draw_menu()
        elif self.state == 'DIFFICULTY':
            self.draw_difficulty_menu()
        elif self.state == 'HIGH_SCORES':
            self.draw_high_scores()
        else:
            # Draw play area background
            pygame.draw.rect(self.screen, COLORS['play_area'],
                             (PLAY_AREA_LEFT, PLAY_AREA_TOP, PLAY_WIDTH, PLAY_HEIGHT))
            self.draw_grid()

            # Apply screen shake offset
            shake = self.apply_screen_shake()
            # We'll draw game objects offset by shake using a temporary surface or translate
            # For simplicity, we can shift the whole screen by blitting onto a temp surface, but
            # here we'll just offset drawing coordinates (more work). Instead, we'll use a surface.
            if shake != (0, 0):
                temp_surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
                temp_surface.fill((0, 0, 0, 0))
                # Draw game objects onto temp surface
                self.food.draw(temp_surface)
                self.snake.draw(temp_surface)
                for pu in self.powerups:
                    pu.draw(temp_surface)
                self.particles.draw(temp_surface)
                # Blit with offset
                self.screen.blit(temp_surface, shake)
            else:
                self.food.draw(self.screen)
                self.snake.draw(self.screen)
                for pu in self.powerups:
                    pu.draw(self.screen)
                self.particles.draw(self.screen)

            # HUD
            self.draw_hud()

            # Overlays
            if self.state == 'PAUSED':
                overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
                overlay.fill(COLORS['overlay'])
                self.screen.blit(overlay, (0, 0))
                pause_txt = self.font_large.render("PAUSED", True, COLORS['ui_highlight'])
                rect = pause_txt.get_rect(center=(WINDOW_WIDTH//2, WINDOW_HEIGHT//2))
                self.screen.blit(pause_txt, rect)
                resume = self.font_medium.render("Press ESC to resume, Q to quit", True, COLORS['ui_text'])
                rect2 = resume.get_rect(center=(WINDOW_WIDTH//2, WINDOW_HEIGHT//2 + 60))
                self.screen.blit(resume, rect2)
            elif self.state == 'GAME_OVER':
                self.draw_game_over()

        pygame.display.flip()

    def run(self):
        """Main game loop."""
        running = True
        while running:
            dt = self.clock.tick(60) / 1000.0  # delta time in seconds, capped at 60 FPS

            self.handle_input()
            self.update(dt)
            self.draw()

    def quit_game(self):
        pygame.quit()
        sys.exit()

# ----------------------------------------------------------------------
# Entry Point
# ----------------------------------------------------------------------
if __name__ == "__main__":
    print("🐍 Snake Evolution Pro - Starting...")
    print("Controls: Arrow keys/WASD to move, ESC to pause/menu.")
    game = SnakeGame()
    game.run()