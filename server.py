from registry import PeerTable


class PeerServer:
    def __init__(self, peers: PeerTable, port: int):
        self.port: int = port
        self.peers: PeerTable = peers

    def start(self):
        # Start the port and endpoint listeners
        # Perform peers.cleanup() every 10 or 15s
        pass

    def stop(self):
        pass

    def heartbeat_received(self):
        pass

    def deregister_received(self):
        pass

    def peers_received(self):
        pass
