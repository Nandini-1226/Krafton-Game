import json
import struct
import asyncio
import time
from collections import deque

class MessageProtocol:
    """Length-prefixed message framing for TCP streams"""
    
    @staticmethod
    def encode_message(msg_dict):
        json_bytes = json.dumps(msg_dict).encode('utf-8')
        length_prefix = struct.pack('!I', len(json_bytes))
        return length_prefix + json_bytes
    
    @staticmethod
    def decode_message(data):
        if len(data) < 4:
            return None, data
        
        msg_length = struct.unpack('!I', data[:4])[0]
        
        if len(data) < 4 + msg_length:
            return None, data
        
        json_bytes = data[4:4 + msg_length]
        message = json.loads(json_bytes.decode('utf-8'))
        remaining = data[4 + msg_length:]
        
        return message, remaining

class LatencyQueue:
    """
    Simulates network latency by delaying message delivery.
    Messages are queued with timestamps and delivered after delay.
    """
    
    def __init__(self, latency_ms=200):
        self.latency_ms = latency_ms
        self.queue = deque()
        self.total_messages = 0
        self.total_delay = 0.0
    
    async def put(self, message):
        """Add message to delay queue"""
        delivery_time = time.time() + (self.latency_ms / 1000.0)
        self.queue.append((delivery_time, message))
        self.total_messages += 1
    
    async def get(self):
        """Get next message if delivery time has passed"""
        while self.queue:
            delivery_time, message = self.queue[0]
            current_time = time.time()
            
            if current_time >= delivery_time:
                self.queue.popleft()
                actual_delay = (current_time - delivery_time + self.latency_ms / 1000.0) * 1000
                self.total_delay += actual_delay
                return message
            else:
                # Wait until message is ready
                wait_time = delivery_time - current_time
                await asyncio.sleep(wait_time)
        
        return None
    
    def has_messages(self):
        """Check if any messages are ready for delivery"""
        if not self.queue:
            return False
        delivery_time, _ = self.queue[0]
        return time.time() >= delivery_time
    
    def get_average_delay(self):
        """Get average measured delay in ms"""
        if self.total_messages == 0:
            return 0.0
        return self.total_delay / self.total_messages

# Message Types
MSG_TYPE = {
    'CONNECT': 'CONNECT',
    'MOVE': 'MOVE',
    'STATE_UPDATE': 'STATE_UPDATE',
    'SPAWN_COIN': 'SPAWN_COIN',
    'SCORE_UPDATE': 'SCORE_UPDATE',
    'GAME_START': 'GAME_START',
    'POSITION_CORRECTION': 'POSITION_CORRECTION'
}
