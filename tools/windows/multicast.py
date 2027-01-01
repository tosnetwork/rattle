# Copyright 2026 TOS Network
"""Compare bound and explicitly routed localhost multicast with native sockets."""

import platform
import socket
import sys
from contextlib import closing

LOCAL = "127.0.0.1"
GROUP = "239.1.2.3"


def probe(explicit):
    step = "create"
    label = "explicit" if explicit else "bound"
    try:
        with (
            closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as member,
            closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sender,
        ):
            step = "bind"
            member.bind(("0.0.0.0", 0))
            sender.bind((LOCAL, 0))
            destination = (GROUP, member.getsockname()[1])
            member.settimeout(5)
            step = "host-only TTL"
            sender.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 0)
            interface = socket.inet_aton(LOCAL)
            if explicit:
                step = "select interface"
                sender.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, interface)
            step = "send before membership"
            sender.sendto(b"1", destination)
            step = "join"
            membership = socket.inet_aton(GROUP) + interface
            member.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
            step = "send after membership"
            sender.sendto(b"2", destination)
            step = "receive"
            data, address = member.recvfrom(16)
            if data != b"2" or address != sender.getsockname():
                raise ValueError(f"{label} received unexpected datagram or source")
            step = "leave"
            member.setsockopt(socket.IPPROTO_IP, socket.IP_DROP_MEMBERSHIP, membership)
            print(label, "received the post-join datagram from loopback")
            return True
    except OSError as error:
        print(label, step, type(error).__name__, error.errno, flush=True)
        return False


if __name__ == "__main__":
    print(sys.platform, platform.machine(), platform.version(), flush=True)
    probe(False)
    if not probe(True):
        raise SystemExit("explicit loopback multicast failed")
