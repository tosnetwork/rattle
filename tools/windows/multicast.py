# Copyright 2026 TOS Network
"""Compare bound and explicitly routed localhost multicast with native sockets."""

import platform
import socket
import struct
import sys
from contextlib import closing

LOCAL = "127.0.0.1"
GROUP = "239.1.2.3"


def probe(explicit, host_only, *, join_first=False):
    step = "create"
    label = "explicit" if explicit else "bound"
    label += " TTL=0" if host_only else " default TTL"
    try:
        with (
            closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as member,
            closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sender,
        ):
            step = "bind"
            member.bind(("0.0.0.0", 0))
            sender.bind((LOCAL, 0))
            destination = (GROUP, member.getsockname()[1])
            step = "receive timeout"
            timeout = (
                struct.pack("I", 5000)
                if sys.platform == "win32"
                else struct.pack("@ll", 5, 0)
            )
            member.setsockopt(socket.SOL_SOCKET, socket.SO_RCVTIMEO, timeout)
            if host_only:
                step = "host-only TTL"
                sender.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 0)
            interface = socket.inet_aton(LOCAL)
            if explicit:
                step = "select interface"
                sender.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, interface)
            if not join_first:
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

    def first_send(label, ttl):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx:
            tx.bind((LOCAL, 0))
            tx.setsockopt(
                socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(LOCAL)
            )
            if ttl is not None:
                tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, ttl)
            try:
                print(label, "sent", tx.sendto(b"1", (GROUP, 40123)))
            except OSError as error:
                print(label, error)

    first_send("cold", None)
    first_send("explicit ttl one", 1)
    if sys.argv[1] == "ttl":
        first_send("only ttl zero", 0)
    else:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as temp:
            temp.bind(("0.0.0.0", 0))
            membership = socket.inet_aton(GROUP) + socket.inet_aton(LOCAL)
            temp.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
            temp.setsockopt(socket.IPPROTO_IP, socket.IP_DROP_MEMBERSHIP, membership)
    first_send("after " + sys.argv[1], None)
    default = probe(True, False)
    local = probe(True, True)
    print("join before sending", flush=True)
    joined = probe(True, False, join_first=True)
    print("repeat after membership", flush=True)
    repeat = probe(True, False)
    probe(False, True)
    probe(False, False)
    if not all((default, local, joined, repeat)):
        raise SystemExit("explicit loopback multicast failed")
