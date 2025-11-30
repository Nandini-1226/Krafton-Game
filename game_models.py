import time
import json

class Player:
    def __init__(self, player_id, x=400, y=300):
        self.id = player_id
        self.x = x
        self.y = y
        self.score = 0
        self.speed = 5
        self.last_input_time = time.time()
        self.input_count = 0
        self.input_sequence = 0  # For input reconciliation

    def to_dict(self):
        return {
            'id': self.id,
            'x': self.x,
            'y': self.y,
            'score': self.score,
            'sequence': self.input_sequence
        }


class Coin:
    def __init__(self, coin_id, x, y):
        self.id = coin_id
        self.x = x
        self.y = y
        self.spawn_time = time.time()

    def to_dict(self):
        return {
            'id': self.id,
            'x': self.x,
            'y': self.y
        }


class GameSession:
    """Stores game session history for replay and AI training"""
    def __init__(self, session_id):
        self.session_id = session_id
        self.start_time = time.time()
        self.events = []
        self.tick_count = 0

    def log_event(self, event_type, data):
        """Log game event with timestamp"""
        event = {
            'timestamp': time.time() - self.start_time,
            'tick': self.tick_count,
            'type': event_type,
            'data': data
        }
        self.events.append(event)

    def save_to_file(self, filename):
        """Save session data for AI training"""
        with open(filename, 'w') as f:
            json.dump({
                'session_id': self.session_id,
                'start_time': self.start_time,
                'total_ticks': self.tick_count,
                'events': self.events
            }, f, indent=2)
