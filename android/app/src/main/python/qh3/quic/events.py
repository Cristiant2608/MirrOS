"""Stub qh3.quic.events."""
class QuicEvent:
    pass

class ConnectionTerminated(QuicEvent):
    pass

class DatagramFrameReceived(QuicEvent):
    pass

class StreamDataReceived(QuicEvent):
    pass
