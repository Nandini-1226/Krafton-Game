import asyncio
import pygame
import sys
import time
import random
import math
from network_enhanced import MessageProtocol, MSG_TYPE

class Particle:
    """Simple particle for visual effects"""
    def __init__(self, x, y, color, velocity_x, velocity_y, lifetime=1.0):
        self.x = x
        self.y = y
        self.color = color
        self.vx = velocity_x
        self.vy = velocity_y
        self.lifetime = lifetime
        self.max_lifetime = lifetime
        self.size = random.randint(3, 6)
    
    def update(self, dt):
        """Update particle position and lifetime"""
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += 200 * dt  # gravity
        self.lifetime -= dt
        return self.lifetime > 0
    
    def draw(self, surface, camera_x, camera_y):
        """Draw particle with fade effect"""
        alpha = int(255 * (self.lifetime / self.max_lifetime))
        color_with_alpha = (*self.color[:3], alpha)
        size = max(1, int(self.size * (self.lifetime / self.max_lifetime)))
        
        # Create a temporary surface for alpha blending
        temp_surf = pygame.Surface((size*2, size*2), pygame.SRCALPHA)
        pygame.draw.circle(temp_surf, color_with_alpha, (size, size), size)
        surface.blit(temp_surf, (int(self.x - camera_x - size), int(self.y - camera_y - size)))

class RemoteEntity:
    """Stores state for interpolation"""
    def __init__(self, entity_id, x, y):
        self.id = entity_id
        self.server_x = x
        self.server_y = y
        self.render_x = x
        self.render_y = y
        self.prev_x = x
        self.prev_y = y
        self.last_update_time = time.time()
        self.interpolation_delay = 0.1  # 100ms buffer for smooth interpolation

    def update_from_server(self, x, y):
        """Receive new authoritative position"""
        self.prev_x = self.server_x
        self.prev_y = self.server_y
        self.server_x = x
        self.server_y = y
        self.last_update_time = time.time()

    def interpolate(self, current_time):
        """Linear interpolation between previous and current position"""
        elapsed = current_time - self.last_update_time
        t = min(1.0, elapsed / self.interpolation_delay)

        self.render_x = self.prev_x + (self.server_x - self.prev_x) * t
        self.render_y = self.prev_y + (self.server_y - self.prev_y) * t

class GameClient:
    def __init__(self, host='127.0.0.1', port=8888):
        self.host = host
        self.port = port
        self.reader = None
        self.writer = None
        self.my_player_id = None

        # Client-side prediction
        self.predicted_x = 0
        self.predicted_y = 0
        self.pending_inputs = []  # Store inputs for reconciliation
        self.input_sequence = 0
        self.player_speed = 5

        # Game state - now tracking all player scores
        self.remote_players = {}  # {player_id: RemoteEntity}
        self.remote_coins = {}    # {coin_id: RemoteEntity}
        self.player_scores = {}   # {player_id: score}
        self.my_score = 0
        self.map_width = 800
        self.map_height = 600
        self.game_started = False
        self.server_latency_ms = 0

        # Buffer for state updates received before CONNECT
        self._preconnect_state_buffer = []

        # Performance tracking
        self.last_state_update = time.time()
        self.state_update_count = 0
        self.average_update_rate = 0

        # Pygame setup with modern styling
        pygame.init()
        self.screen = pygame.display.set_mode((self.map_width, self.map_height))
        pygame.display.set_caption("Coin Collector - Connecting...")
        self.clock = pygame.time.Clock()

        # Modern fonts
        self.title_font = pygame.font.Font(None, 48)
        self.header_font = pygame.font.Font(None, 32)
        self.font = pygame.font.Font(None, 24)
        self.small_font = pygame.font.Font(None, 18)

        # Modern color palette - Dark mode with neon accents
        self.BG_COLOR = (15, 15, 30)  # Deep dark blue
        self.BG_GRADIENT_COLOR = (25, 25, 45)  # Slightly lighter
        self.PLAYER_COLOR = (0, 200, 255)  # Cyan blue
        self.PLAYER_GLOW = (0, 150, 200)  # Darker cyan for glow
        self.OTHER_PLAYER_COLOR = (255, 80, 120)  # Pink/red
        self.OTHER_PLAYER_GLOW = (200, 60, 100)
        self.COIN_COLOR = (255, 220, 0)  # Gold
        self.COIN_GLOW = (200, 170, 0)
        self.TEXT_COLOR = (240, 240, 255)  # Off-white
        self.ACCENT_COLOR = (100, 255, 180)  # Mint green
        self.UI_BG = (30, 30, 50, 180)  # Semi-transparent UI background
        self.UI_BORDER = (80, 80, 120)  # Border color

        # Input
        self.keys_pressed = set()

        # Animation
        self.connection_dots = 0
        self.last_dot_time = time.time()

        # UI animation state
        self.scoreboard_tweens = {}   # {player_id: {'y': target_y, 'vis': alpha, 'score_display': float}}
        self.camera_x = 0
        self.camera_y = 0
        self.show_minimap = True
        
        # Particle system
        self.particles = []
        self.previous_coin_count = 0

    async def connect(self):
        """Connect to game server"""
        print(f"[CLIENT] Connecting to {self.host}:{self.port}...")
        self.reader, self.writer = await asyncio.open_connection(self.host, self.port)
        print("[CLIENT] Connected!")

    async def send_message(self, message):
        """Send message to server"""
        try:
            data = MessageProtocol.encode_message(message)
            self.writer.write(data)
            await self.writer.drain()
        except Exception as e:
            print(f"[CLIENT] Failed to send message: {e}")

    async def receive_messages(self):
        """Listen for messages from server"""
        buffer = b''
        try:
            while True:
                data = await self.reader.read(1024)
                if not data:
                    print("[CLIENT] Server closed connection")
                    break

                buffer += data

                while True:
                    message, buffer = MessageProtocol.decode_message(buffer)
                    if message is None:
                        break

                    self.handle_message(message)

        except Exception as e:
            print(f"[CLIENT] Error receiving messages: {e}")

    def handle_message(self, message):
        """Process messages from server"""
        msg_type = message.get('type')

        if msg_type == MSG_TYPE['CONNECT']:
            self.my_player_id = message.get('player_id')
            self.map_width = message.get('map_width', 800)
            self.map_height = message.get('map_height', 600)
            self.server_latency_ms = message.get('latency_ms', 0)

            # Initialize predicted position to server spawn position
            spawn_x = message.get('spawn_x')
            spawn_y = message.get('spawn_y')
            if spawn_x is not None and spawn_y is not None:
                self.predicted_x = spawn_x
                self.predicted_y = spawn_y

            # Process buffered state updates
            if self._preconnect_state_buffer:
                print(f"[CLIENT] Processing {len(self._preconnect_state_buffer)} buffered states")
                for buffered in self._preconnect_state_buffer:
                    self.handle_message(buffered)
                self._preconnect_state_buffer.clear()

            print(f"[CLIENT] Assigned player ID: {self.my_player_id}")
            print(f"[CLIENT] Server latency simulation: {self.server_latency_ms}ms")
            pygame.display.set_caption(f"Coin Collector - Player {self.my_player_id}")

        elif msg_type == MSG_TYPE['GAME_START']:
            self.game_started = True
            print(f"[CLIENT] {message.get('message')}")

        elif msg_type == MSG_TYPE['STATE_UPDATE']:
            if self.my_player_id is None:
                if len(self._preconnect_state_buffer) < 60:
                    self._preconnect_state_buffer.append(message.copy())
                return

            self.state_update_count += 1
            current_time = time.time()

            # Calculate update rate
            time_since_last = current_time - self.last_state_update
            if time_since_last > 1.0:
                self.average_update_rate = self.state_update_count / time_since_last
                self.state_update_count = 0
                self.last_state_update = current_time

            # Update ALL players and their scores
            for player_data in message.get('players', []):
                player_id = player_data['id']
                x, y = player_data['x'], player_data['y']
                score = player_data['score']

                # Store score for all players
                self.player_scores[player_id] = score

                if player_id == self.my_player_id:
                    self.my_score = score
                    server_sequence = player_data.get('sequence', 0)

                    # Remove acknowledged inputs
                    self.pending_inputs = [
                        inp for inp in self.pending_inputs 
                        if inp['sequence'] > server_sequence
                    ]

                    # Reconcile position
                    self.reconcile_position(x, y)

                else:
                    # Update remote players for interpolation
                    if player_id not in self.remote_players:
                        self.remote_players[player_id] = RemoteEntity(player_id, x, y)
                    else:
                        self.remote_players[player_id].update_from_server(x, y)

            # Update coins
            new_coins = {}
            for coin_data in message.get('coins', []):
                coin_id = coin_data['id']
                x, y = coin_data['x'], coin_data['y']

                if coin_id in self.remote_coins:
                    self.remote_coins[coin_id].update_from_server(x, y)
                    new_coins[coin_id] = self.remote_coins[coin_id]
                else:
                    new_coins[coin_id] = RemoteEntity(coin_id, x, y)

            # Detect coin pickups (coins that disappeared)
            current_coin_count = len(new_coins)
            if current_coin_count < self.previous_coin_count and self.game_started:
                # Find which coins disappeared
                for old_coin_id, old_coin in self.remote_coins.items():
                    if old_coin_id not in new_coins:
                        # Spawn particles at the coin's last position
                        self.spawn_coin_particles(old_coin.server_x, old_coin.server_y)
            
            self.previous_coin_count = current_coin_count
            self.remote_coins = new_coins

    def spawn_coin_particles(self, x, y):
        """Spawn particle effect at coin pickup location"""
        num_particles = random.randint(8, 12)
        for _ in range(num_particles):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(50, 150)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed - random.uniform(50, 100)  # upward bias
            
            # Gold/yellow color with slight variation
            color = (
                random.randint(220, 255),
                random.randint(180, 220),
                random.randint(0, 50),
                255
            )
            
            lifetime = random.uniform(0.5, 1.2)
            particle = Particle(x, y, color, vx, vy, lifetime)
            self.particles.append(particle)

    def reconcile_position(self, server_x, server_y):
        """Reconcile predicted position with server position"""
        reconciled_x = server_x
        reconciled_y = server_y

        for pending_input in self.pending_inputs:
            direction = pending_input['direction']
            reconciled_x, reconciled_y = self.apply_movement(
                reconciled_x, reconciled_y, direction
            )

        error = ((self.predicted_x - reconciled_x) ** 2 + 
                 (self.predicted_y - reconciled_y) ** 2) ** 0.5

        # Smooth correction
        correction_speed = 0.3
        self.predicted_x += (reconciled_x - self.predicted_x) * correction_speed
        self.predicted_y += (reconciled_y - self.predicted_y) * correction_speed

    def apply_movement(self, x, y, direction):
        """Apply movement (used for prediction and reconciliation)"""
        if direction == 'UP':
            y = max(20, y - self.player_speed)
        elif direction == 'DOWN':
            y = min(self.map_height - 20, y + self.player_speed)
        elif direction == 'LEFT':
            x = max(20, x - self.player_speed)
        elif direction == 'RIGHT':
            x = min(self.map_width - 20, x + self.player_speed)
        return x, y

    async def send_input(self):
        """Send player input to server with client-side prediction"""
        if not self.game_started or self.my_player_id is None:
            return

        directions_to_send = []

        if pygame.K_UP in self.keys_pressed or pygame.K_w in self.keys_pressed:
            directions_to_send.append('UP')
        if pygame.K_DOWN in self.keys_pressed or pygame.K_s in self.keys_pressed:
            directions_to_send.append('DOWN')
        if pygame.K_LEFT in self.keys_pressed or pygame.K_a in self.keys_pressed:
            directions_to_send.append('LEFT')
        if pygame.K_RIGHT in self.keys_pressed or pygame.K_d in self.keys_pressed:
            directions_to_send.append('RIGHT')

        for direction in directions_to_send:
            self.input_sequence += 1

            # Client-side prediction
            self.predicted_x, self.predicted_y = self.apply_movement(
                self.predicted_x, self.predicted_y, direction
            )

            # Store for reconciliation
            self.pending_inputs.append({
                'sequence': self.input_sequence,
                'direction': direction,
                'timestamp': time.time()
            })

            # Send to server
            await self.send_message({
                'type': MSG_TYPE['MOVE'],
                'direction': direction,
                'sequence': self.input_sequence
            })

    def draw_gradient_background(self):
        """Draw a subtle gradient background"""
        for y in range(self.map_height):
            ratio = y / self.map_height
            color = tuple(
                int(self.BG_COLOR[i] + (self.BG_GRADIENT_COLOR[i] - self.BG_COLOR[i]) * ratio)
                for i in range(3)
            )
            pygame.draw.line(self.screen, color, (0, y), (self.map_width, y))

    def draw_rounded_rect(self, surface, color, rect, corner_radius=10, border_color=None, border_width=0):
        """Draw a rounded rectangle"""
        x, y, width, height = rect

        # Create a surface with alpha
        shape_surf = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.rect(shape_surf, color, (0, 0, width, height), border_radius=corner_radius)

        if border_color and border_width > 0:
            pygame.draw.rect(shape_surf, border_color, (0, 0, width, height), 
                           border_width, border_radius=corner_radius)

        surface.blit(shape_surf, (x, y))

    def draw_shadow(self, surface, rect, radius=8, offset=(4,4), color=(0,0,0,100)):
        """Draw soft shadow for a rect (fake blur via offset surfaces)."""
        x, y, w, h = rect
        shadow_surf = pygame.Surface((w + abs(offset[0]) + 8, h + abs(offset[1]) + 8), pygame.SRCALPHA)
        pygame.draw.rect(shadow_surf, color, (4,4,w,h), border_radius=radius)
        surface.blit(shadow_surf, (x + offset[0] - 4, y + offset[1] - 4))

    def draw_progress_bar(self, surface, rect, progress, bg_color=(40,40,60,200), fg_color=(100,255,180)):
        x,y,w,h = rect
        # background
        self.draw_rounded_rect(surface, bg_color, (x,y,w,h), corner_radius=h//2)
        # foreground
        fg_w = max(2, int(w * max(0.0, min(1.0, progress))))
        if fg_w > 4:
            self.draw_rounded_rect(surface, fg_color, (x+2,y+2, fg_w-4, h-4), corner_radius=(h-4)//2)

    def draw_glow_circle(self, surface, color, glow_color, pos, radius):
        """Draw a circle with glow effect"""
        # Outer glow
        for i in range(3):
            glow_radius = radius + 5 - i * 2
            alpha = 50 - i * 15
            glow_surf = pygame.Surface((glow_radius * 2, glow_radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow_surf, (*glow_color, alpha), (glow_radius, glow_radius), glow_radius)
            surface.blit(glow_surf, (pos[0] - glow_radius, pos[1] - glow_radius))

        # Main circle
        pygame.draw.circle(surface, color, pos, radius)

    def render_scoreboard(self):
        """Animated modern scoreboard with avatars and progress bars"""
        board_width = 240
        board_height = min(140, 50 + len(self.player_scores) * 30)
        board_x = self.map_width - board_width - 12
        board_y = 12

        # shadow + panel
        self.draw_shadow(self.screen, (board_x, board_y, board_width, board_height), radius=12, offset=(4,4))
        self.draw_rounded_rect(self.screen, self.UI_BG, (board_x, board_y, board_width, board_height), corner_radius=12, border_color=self.UI_BORDER, border_width=2)

        title_text = self.font.render("SCOREBOARD", True, self.ACCENT_COLOR)
        title_rect = title_text.get_rect(x=board_x+12, y=board_y+8)
        self.screen.blit(title_text, title_rect)

        # sort players by score and limit display
        sorted_players = sorted(self.player_scores.items(), key=lambda x: x[1], reverse=True)[:4]
        entry_h = 22
        base_y = board_y + 36

        # normalize scores for progress (simple heuristic)
        max_score = max((s for _,s in sorted_players), default=1)

        for idx, (player_id, score) in enumerate(sorted_players):
            target_y = base_y + idx * (entry_h + 4)

            # tween y/alpha for smooth slide in
            state = self.scoreboard_tweens.setdefault(player_id, {'y': target_y, 'vis': 1.0, 'score_display': float(score)})
            # simple easing
            state['y'] += (target_y - state['y']) * 0.18
            state['score_display'] += (score - state['score_display']) * 0.12

            is_me = (player_id == self.my_player_id)
            entry_x = board_x + 10
            entry_w = board_width - 20

            # avatar circle (smaller)
            avatar_x = entry_x + 8
            avatar_y = int(state['y']) + 9
            avatar_color = self.PLAYER_COLOR if is_me else self.OTHER_PLAYER_COLOR
            pygame.draw.circle(self.screen, avatar_color, (avatar_x, avatar_y), 7)
            # rank badge for top 3 (smaller)
            if idx < 3:
                badge_color = [(255,200,0),(192,192,192),(205,127,50)][idx]
                pygame.draw.circle(self.screen, badge_color, (avatar_x+10, avatar_y-6), 6)

            # name (smaller font)
            name = f"P{player_id}" + (" (You)" if is_me else "")
            name_text = self.small_font.render(name, True, self.TEXT_COLOR if not is_me else self.ACCENT_COLOR)
            self.screen.blit(name_text, (entry_x + 22, int(state['y']) - 2))

            # animated score number
            score_s = f"{int(state['score_display'])}"
            score_text = self.small_font.render(score_s, True, self.ACCENT_COLOR)
            score_rect = score_text.get_rect(right=board_x + board_width - 12, centery=avatar_y)
            self.screen.blit(score_text, score_rect)

            # progress bar (smaller)
            progress = score / max_score if max_score > 0 else 0.0
            bar_rect = (entry_x + 22, int(state['y']) + 10, entry_w - 30, 6)
            self.draw_progress_bar(self.screen, bar_rect, progress, bg_color=(30,30,40,180), fg_color=(90,230,170))

    def render_hud(self):
        """Render modern HUD elements (ping, fps, queue, mini-map)"""
        metrics_width = 340
        metrics_height = 40
        metrics_x = 16
        metrics_y = self.map_height - metrics_height - 16

        # shadow + panel
        self.draw_shadow(self.screen, (metrics_x, metrics_y, metrics_width, metrics_height), radius=12, offset=(4,4))
        self.draw_rounded_rect(self.screen, self.UI_BG, (metrics_x, metrics_y, metrics_width, metrics_height), corner_radius=12, border_color=self.UI_BORDER, border_width=1)

        fps = int(self.clock.get_fps())
        latency_color = self.ACCENT_COLOR if self.server_latency_ms == 0 else (255,180,60)
        metrics_text = self.small_font.render(
            f"Ping: {self.server_latency_ms}ms  |  FPS: {fps}  |  Updates: {self.average_update_rate:.0f}/s  |  Queue: {len(self.pending_inputs)}",
            True, latency_color
        )
        self.screen.blit(metrics_text, (metrics_x + 12, metrics_y + 10))

        # Controls hint
        controls_text = self.small_font.render("Controls: WASD / Arrows  •  Tab: Toggle Minimap", True, (170,170,190))
        self.screen.blit(controls_text, (self.map_width//2 - controls_text.get_width()//2, self.map_height - 24))

        # Mini-map
        if self.show_minimap:
            mm_w = 140
            mm_h = 100
            mm_x = 16
            mm_y = 16
            # panel
            self.draw_shadow(self.screen, (mm_x, mm_y, mm_w, mm_h), radius=10, offset=(4,4))
            self.draw_rounded_rect(self.screen, (20,20,30,200), (mm_x, mm_y, mm_w, mm_h), corner_radius=10, border_color=(60,60,80), border_width=1)
            # draw coins
            for coin in self.remote_coins.values():
                cx = int(mm_x + (coin.server_x / self.map_width) * mm_w)
                cy = int(mm_y + (coin.server_y / self.map_height) * mm_h)
                pygame.draw.circle(self.screen, self.COIN_COLOR, (cx, cy), 3)
            # draw players
            for pid, r in self.remote_players.items():
                px = int(mm_x + (r.server_x / self.map_width) * mm_w)
                py = int(mm_y + (r.server_y / self.map_height) * mm_h)
                color = self.PLAYER_COLOR if pid == self.my_player_id else self.OTHER_PLAYER_COLOR
                pygame.draw.circle(self.screen, color, (px, py), 4)

    def render(self):
        """Render game state with modern UI"""
        # Draw gradient background
        self.draw_gradient_background()

        current_time = time.time()

        # Gate rendering until CONNECT is received
        if self.my_player_id is None:
            # Animated connection screen
            if current_time - self.last_dot_time > 0.3:
                self.connection_dots = (self.connection_dots + 1) % 4
                self.last_dot_time = current_time

            dots = "." * self.connection_dots

            title = self.title_font.render("COIN COLLECTOR", True, self.ACCENT_COLOR)
            title_rect = title.get_rect(center=(self.map_width // 2, self.map_height // 2 - 60))
            self.screen.blit(title, title_rect)

            connecting_text = self.header_font.render(f"Connecting{dots}", True, self.TEXT_COLOR)
            connecting_rect = connecting_text.get_rect(center=(self.map_width // 2, self.map_height // 2))
            self.screen.blit(connecting_text, connecting_rect)

            info_text = self.font.render("Establishing secure connection...", True, (150, 150, 170))
            info_rect = info_text.get_rect(center=(self.map_width // 2, self.map_height // 2 + 50))
            self.screen.blit(info_text, info_rect)

            pygame.display.flip()
            return

        if not self.game_started:
            title = self.title_font.render("COIN COLLECTOR", True, self.ACCENT_COLOR)
            title_rect = title.get_rect(center=(self.map_width // 2, self.map_height // 2 - 60))
            self.screen.blit(title, title_rect)

            waiting_text = self.header_font.render("Waiting for players...", True, self.TEXT_COLOR)
            waiting_rect = waiting_text.get_rect(center=(self.map_width // 2, self.map_height // 2))
            self.screen.blit(waiting_text, waiting_rect)

            player_text = self.font.render(f"You are Player {self.my_player_id}", True, self.PLAYER_COLOR)
            player_rect = player_text.get_rect(center=(self.map_width // 2, self.map_height // 2 + 50))
            self.screen.blit(player_text, player_rect)
        else:
            # Update camera smoothing - follow player with easing
            target_camera_x = self.predicted_x - self.map_width // 2
            target_camera_y = self.predicted_y - self.map_height // 2
            
            # Clamp camera to map bounds
            target_camera_x = max(0, min(target_camera_x, 0))  # For now, no scrolling (map = screen)
            target_camera_y = max(0, min(target_camera_y, 0))
            
            # Smooth camera movement
            camera_speed = 0.1
            self.camera_x += (target_camera_x - self.camera_x) * camera_speed
            self.camera_y += (target_camera_y - self.camera_y) * camera_speed
            
            # Update and render particles
            dt = self.clock.get_time() / 1000.0  # Convert to seconds
            self.particles = [p for p in self.particles if p.update(dt)]
            
            for particle in self.particles:
                particle.draw(self.screen, self.camera_x, self.camera_y)
            
            # Render coins with glow effect
            for coin in self.remote_coins.values():
                coin.interpolate(current_time)
                screen_x = int(coin.render_x - self.camera_x)
                screen_y = int(coin.render_y - self.camera_y)
                self.draw_glow_circle(
                    self.screen, 
                    self.COIN_COLOR, 
                    self.COIN_GLOW,
                    (screen_x, screen_y), 
                    15
                )

            # Render remote players with glow
            for player in self.remote_players.values():
                player.interpolate(current_time)
                screen_x = int(player.render_x - self.camera_x)
                screen_y = int(player.render_y - self.camera_y)
                self.draw_glow_circle(
                    self.screen,
                    self.OTHER_PLAYER_COLOR,
                    self.OTHER_PLAYER_GLOW,
                    (screen_x, screen_y),
                    20
                )

                # Player ID label with background
                id_text = self.small_font.render(f"P{player.id}", True, self.TEXT_COLOR)
                id_rect = id_text.get_rect(center=(screen_x, screen_y - 35))

                # Label background
                label_bg = pygame.Rect(id_rect.x - 5, id_rect.y - 2, id_rect.width + 10, id_rect.height + 4)
                self.draw_rounded_rect(self.screen, (20, 20, 40, 200), label_bg, corner_radius=5)

                self.screen.blit(id_text, id_rect)

            # Render my player with glow
            screen_x = int(self.predicted_x - self.camera_x)
            screen_y = int(self.predicted_y - self.camera_y)
            self.draw_glow_circle(
                self.screen,
                self.PLAYER_COLOR,
                self.PLAYER_GLOW,
                (screen_x, screen_y),
                20
            )

            # My player label
            id_text = self.font.render(f"P{self.my_player_id}", True, self.ACCENT_COLOR)
            id_rect = id_text.get_rect(center=(screen_x, screen_y - 35))

            label_bg = pygame.Rect(id_rect.x - 5, id_rect.y - 2, id_rect.width + 10, id_rect.height + 4)
            self.draw_rounded_rect(self.screen, (20, 40, 50, 220), label_bg, corner_radius=5)

            self.screen.blit(id_text, id_rect)

            # Render modern UI elements
            self.render_scoreboard()
            self.render_hud()

        pygame.display.flip()

    async def game_loop(self):
        """Main client game loop"""
        running = True

        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    # Toggle minimap with TAB
                    if event.key == pygame.K_TAB:
                        self.show_minimap = not self.show_minimap
                    self.keys_pressed.add(event.key)
                elif event.type == pygame.KEYUP:
                    self.keys_pressed.discard(event.key)

            await self.send_input()
            self.render()

            self.clock.tick(60)
            await asyncio.sleep(0)

        self.writer.close()
        await self.writer.wait_closed()
        pygame.quit()

    async def run(self):
        """Start client"""
        await self.connect()
        await asyncio.gather(
            self.receive_messages(),
            self.game_loop()
        )

if __name__ == '__main__':
    client = GameClient()
    try:
        asyncio.run(client.run())
    except KeyboardInterrupt:
        print("\n[CLIENT] Shutting down...")
        pygame.quit()
        sys.exit(0)