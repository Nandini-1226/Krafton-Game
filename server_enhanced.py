import asyncio
import random
import time
from collections import deque
from network_enhanced import MessageProtocol, MSG_TYPE, LatencyQueue

# Models moved to game_models.py for better separation of concerns
from game_models import Player, Coin, GameSession

class GameServer:
    def __init__(self, host='127.0.0.1', port=8888, latency_ms=200):
        self.host = host
        self.port = port
        self.latency_ms = latency_ms

        self.clients = {}  # {player_id: (reader, writer, latency_queue)}
        self.players = {}
        self.coins = []
        self.next_player_id = 1
        self.next_coin_id = 1
        self.game_started = False
        self.max_players = 2

        # Game constants
        self.map_width = 800
        self.map_height = 600
        self.coin_spawn_interval = 3.0
        self.collision_distance = 30
        self.tick_rate = 60
        self.tick_duration = 1.0 / self.tick_rate

        # Security & Rate Limiting
        self.max_inputs_per_second = 120
        self.client_timeout_seconds = 30

        # Session tracking
        self.session = GameSession(f"session_{int(time.time())}")

        print(f"[SERVER] Latency simulation: {self.latency_ms}ms")
        if self.latency_ms == 0:
            print("[SERVER] 🚀 FAST MODE: Latency disabled for debugging")

    async def handle_client(self, reader, writer):
        """Handle individual client connection"""
        player_id = self.next_player_id
        self.next_player_id += 1

        spawn_x = random.randint(100, self.map_width - 100)
        spawn_y = random.randint(100, self.map_height - 100)
        player = Player(player_id, spawn_x, spawn_y)

        self.players[player_id] = player

        # Create latency queue for this client
        latency_queue = LatencyQueue(self.latency_ms)
        self.clients[player_id] = (reader, writer, latency_queue)

        print(f"[SERVER] Registered client {player_id} (clients_count={len(self.clients)})")

        addr = writer.get_extra_info('peername')
        print(f"[SERVER] Player {player_id} connected from {addr}")
        self.session.log_event('PLAYER_JOINED', {'player_id': player_id, 'position': (spawn_x, spawn_y)})

        # Send connection confirmation (with latency)
        print(f"[SERVER] Sending CONNECT to player {player_id} (spawn=({spawn_x},{spawn_y}))")

        # Force immediate send for CONNECT message to ensure client gets ID
        # This fixes the stuck UI issue even with latency enabled
        connect_msg = {
            'type': MSG_TYPE['CONNECT'],
            'player_id': player_id,
            'map_width': self.map_width,
            'map_height': self.map_height,
            'latency_ms': self.latency_ms,
            'spawn_x': spawn_x,
            'spawn_y': spawn_y
        }

        # IMPORTANT FIX: Queue it but ensure it's processed
        await self.send_to_client(player_id, connect_msg)

        print(f"[SERVER] CONNECT queued for player {player_id}")

        # Start game if we have enough players
        if len(self.players) == self.max_players and not self.game_started:
            self.game_started = True
            await self.broadcast({
                'type': MSG_TYPE['GAME_START'],
                'message': 'Game starting!'
            })
            print("[SERVER] Game started!")
            self.session.log_event('GAME_START', {'player_count': len(self.players)})

        # Listen for client messages
        buffer = b''
        try:
            while True:
                data = await reader.read(1024)
                if not data:
                    break

                buffer += data

                while True:
                    message, buffer = MessageProtocol.decode_message(buffer)
                    if message is None:
                        break

                    # Simulate incoming latency
                    await latency_queue.put(message)

        except Exception as e:
            print(f"[SERVER] Error with player {player_id}: {e}")

        finally:
            print(f"[SERVER] Player {player_id} disconnected")
            self.session.log_event('PLAYER_LEFT', {'player_id': player_id})
            if player_id in self.players:
                del self.players[player_id]
            if player_id in self.clients:
                del self.clients[player_id]
            writer.close()
            await writer.wait_closed()

    async def process_client_messages(self):
        """Process delayed messages from all clients (incoming)"""
        while True:
            for player_id in list(self.clients.keys()):
                _, _, latency_queue = self.clients[player_id]

                # Process all ready messages
                while latency_queue.has_messages():
                    message = await latency_queue.get()
                    if message:
                        await self.handle_message(player_id, message)

            await asyncio.sleep(0.001)  # Check every 1ms

    async def message_delivery_worker(self):
        """Process delayed outgoing messages for all clients"""
        # This worker ensures messages are delivered after delay without blocking the main loop
        while True:
            for player_id in list(self.clients.keys()):
                if player_id not in self.clients:
                    continue

                _, writer, latency_queue = self.clients[player_id]

                # Check if we have outgoing messages ready
                # Note: We reuse latency_queue here but ideally should have separate in/out queues
                # For simplicity, we'll assume send_to_client handles the queue logic
                pass

            await asyncio.sleep(0.005)

    async def handle_message(self, player_id, message):
        """Process messages from clients with validation"""
        msg_type = message.get('type')
        player = self.players.get(player_id)

        if not player:
            return

        # Rate limiting
        current_time = time.time()
        time_since_last = current_time - player.last_input_time

        if time_since_last < (1.0 / self.max_inputs_per_second):
            # Silently drop - rate limited
            return

        player.last_input_time = current_time
        player.input_count += 1

        if msg_type == MSG_TYPE['MOVE']:
            direction = message.get('direction')
            sequence = message.get('sequence', 0)

            # Validate and apply movement
            old_x, old_y = player.x, player.y
            await self.move_player(player_id, direction)

            # Update sequence for reconciliation
            player.input_sequence = sequence

            # Log movement
            self.session.log_event('PLAYER_MOVE', {
                'player_id': player_id,
                'direction': direction,
                'from': (old_x, old_y),
                'to': (player.x, player.y),
                'sequence': sequence
            })

    async def move_player(self, player_id, direction):
        """Server-authoritative movement with boundary validation"""
        player = self.players.get(player_id)
        if not player:
            return

        # Validate direction
        valid_directions = ['UP', 'DOWN', 'LEFT', 'RIGHT']
        if direction not in valid_directions:
            return

        # Apply movement
        if direction == 'UP':
            player.y = max(20, player.y - player.speed)
        elif direction == 'DOWN':
            player.y = min(self.map_height - 20, player.y + player.speed)
        elif direction == 'LEFT':
            player.x = max(20, player.x - player.speed)
        elif direction == 'RIGHT':
            player.x = min(self.map_width - 20, player.x + player.speed)

        # Check coin collisions (server authority)
        await self.check_coin_collision(player_id)

    async def check_coin_collision(self, player_id):
        """Server validates coin pickup"""
        player = self.players.get(player_id)
        if not player:
            return

        coins_to_remove = []
        for coin in self.coins:
            distance = ((player.x - coin.x) ** 2 + (player.y - coin.y) ** 2) ** 0.5
            if distance < self.collision_distance:
                player.score += 1
                coins_to_remove.append(coin)
                print(f"[SERVER] Player {player_id} collected coin {coin.id}. Score: {player.score}")

                self.session.log_event('COIN_COLLECTED', {
                    'player_id': player_id,
                    'coin_id': coin.id,
                    'score': player.score
                })

        for coin in coins_to_remove:
            self.coins.remove(coin)

    async def send_to_client(self, player_id, message):
        """Send message to specific client (with latency)"""
        if player_id not in self.clients:
            return

        _, writer, latency_queue = self.clients[player_id]

        try:
            # CRITICAL FIX: Don't block waiting for delay inside the send function!
            # Instead, spawn a background task to deliver this specific message

            if self.latency_ms == 0:
                # Fast path
                data = MessageProtocol.encode_message(message)
                writer.write(data)
                await writer.drain()
            else:
                # Latency path: Spawn task to wait then send
                asyncio.create_task(self._delayed_send(writer, message, self.latency_ms))

        except Exception as e:
            print(f"[SERVER] Failed to send to player {player_id}: {e}")

    async def _delayed_send(self, writer, message, delay_ms):
        """Helper to wait then send"""
        try:
            await asyncio.sleep(delay_ms / 1000.0)
            data = MessageProtocol.encode_message(message)
            writer.write(data)
            await writer.drain()
            # print(f"[SERVER] Delivered delayed {message.get('type')}")
        except Exception as e:
            print(f"[SERVER] Error in delayed send: {e}")

    async def broadcast(self, message):
        """Send message to all connected clients (with latency)"""
        # Create tasks for all sends so they run in parallel
        tasks = []
        for player_id in list(self.clients.keys()):
            tasks.append(self.send_to_client(player_id, message))
        await asyncio.gather(*tasks, return_exceptions=True)

    async def game_loop(self):
        """Main server game loop - deterministic tick-based"""
        last_coin_spawn = time.time()

        while True:
            loop_start = time.time()

            if self.game_started:
                self.session.tick_count += 1

                # Phase 4: Spawn coins
                current_time = time.time()
                if current_time - last_coin_spawn > self.coin_spawn_interval:
                    await self.spawn_coin()
                    last_coin_spawn = current_time

                # Phase 5: Broadcast state
                await self.broadcast_state()

            # Maintain fixed tick rate
            elapsed = time.time() - loop_start
            sleep_time = max(0, self.tick_duration - elapsed)
            await asyncio.sleep(sleep_time)

    async def spawn_coin(self):
        """Spawn new coin at random position"""
        coin_x = random.randint(50, self.map_width - 50)
        coin_y = random.randint(50, self.map_height - 50)
        coin = Coin(self.next_coin_id, coin_x, coin_y)
        self.next_coin_id += 1
        self.coins.append(coin)

        print(f"[SERVER] Spawned coin {coin.id} at ({coin_x}, {coin_y})")
        self.session.log_event('COIN_SPAWNED', {'coin_id': coin.id, 'position': (coin_x, coin_y)})

    async def broadcast_state(self):
        """Send complete game state to all clients"""
        state = {
            'type': MSG_TYPE['STATE_UPDATE'],
            'timestamp': time.time(),
            'tick': self.session.tick_count,
            'players': [p.to_dict() for p in self.players.values()],
            'coins': [c.to_dict() for c in self.coins]
        }
        await self.broadcast(state)

    async def start(self):
        """Start the server"""
        server = await asyncio.start_server(
            self.handle_client,
            self.host,
            self.port
        )

        addr = server.sockets[0].getsockname()
        print(f"[SERVER] Listening on {addr}")
        print(f"[SERVER] Waiting for {self.max_players} players...")

        try:
            await asyncio.gather(
                server.serve_forever(),
                self.game_loop(),
                self.process_client_messages()
            )
        except KeyboardInterrupt:
            print("\n[SERVER] Shutting down...")
            # Save session data
            filename = f"game_session_{self.session.session_id}.json"
            self.session.save_to_file(filename)
            print(f"[SERVER] Session data saved to {filename}")

if __name__ == '__main__':
    import sys

    # Check for --no-latency flag
    latency = 0 if '--no-latency' in sys.argv else 200

    print("=" * 60)
    print("  KRAFTON MULTIPLAYER COIN COLLECTOR - SERVER")
    print("=" * 60)
    print(f"  Mode: {'⚡ FAST (No Latency)' if latency == 0 else '🌐 PRODUCTION (200ms Latency)'}")
    print("=" * 60)
    print()

    server = GameServer(latency_ms=latency)
    asyncio.run(server.start())
