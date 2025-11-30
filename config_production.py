# Server Configuration
SERVER_HOST = '127.0.0.1'
SERVER_PORT = 8888
MAX_PLAYERS = 2

# Network Simulation
LATENCY_MS = 200  # Simulated network latency

# Game Settings
MAP_WIDTH = 800
MAP_HEIGHT = 600
PLAYER_SPEED = 5
PLAYER_SIZE = 20
COIN_SIZE = 15
COLLISION_DISTANCE = 30

# Timing
TICK_RATE = 60
COIN_SPAWN_INTERVAL = 3.0

# Client Prediction
INTERPOLATION_DELAY = 0.1  # 100ms interpolation buffer
RECONCILIATION_SPEED = 0.3  # Smooth correction factor

# Security
MAX_INPUTS_PER_SECOND = 120
CLIENT_TIMEOUT_SECONDS = 30
