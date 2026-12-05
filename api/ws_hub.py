"""Event-loop-only latest-message fanout; slow consumers never block scoring."""
import asyncio


class SnapshotHub:
    def __init__(self, max_clients=20):
        self.clients = set()
        self.max_clients = max_clients

    def register(self):
        if len(self.clients) >= self.max_clients:
            return None
        queue = asyncio.Queue(maxsize=1)
        self.clients.add(queue)
        return queue

    def unregister(self, queue):
        self.clients.discard(queue)

    def publish(self, message):
        for queue in tuple(self.clients):
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(message)
