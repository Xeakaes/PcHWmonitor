"""
UDP broadcast module for LAN server discovery.
Broadcasts server info (name, IP, port) to the local network every 2 seconds.
"""

import json
import logging
import platform
import socket
import threading
import time

logger = logging.getLogger("pchw.discovery")

BROADCAST_PORT = 8766
BROADCAST_INTERVAL = 2.0
MAGIC = "PCHW"
BROADCAST_ADDRESS = "255.255.255.255"


def get_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.connect(("255.255.255.255", 1))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def best_lan_ip() -> str:
    """Pick the IPv4 address of the adapter that carries real traffic.

    Multi-homed machines (WSL, Hyper-V, Docker) expose several private
    addresses; picking by name/range heuristics can still land on a virtual
    switch. The default route never lies: ask the kernel which source address
    it would use to reach a public DNS server, then accept it when it is a
    LAN-range address. Falls back to interface enumeration heuristics offline.
    """
    for dns in ("8.8.8.8", "1.1.1.1"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.5)
            s.connect((dns, 53))
            ip = s.getsockname()[0]
            s.close()
            octets = ip.split(".")
            a, b = int(octets[0]), int(octets[1])
            is_lan_range = (
                len(octets) == 4
                and ((a == 192 and b == 168) or a == 10 or (a == 172 and 16 <= b <= 31))
                and not ip.startswith("169.254.")
            )
            if is_lan_range:
                return ip
        except Exception as e:
            logger.debug("default-route probe via %s failed: %s", dns, e)
    try:
        import psutil

        virtual_hints = ("vethernet", "wsl", "docker", "hyper-v", "virtualbox",
                         "vmware", "loopback", "tailscale", "zerotier", "hamachi",
                         "libvirt", "virbr")
        scored: list[tuple[int, str]] = []
        for name, addrs in psutil.net_if_addrs().items():
            lname = name.lower()
            if lname == "lo":
                continue
            penalty = 0
            if any(h in lname for h in virtual_hints):
                penalty = -10
            for addr in addrs:
                if addr.family != socket.AF_INET:
                    continue
                ip = addr.address
                octets = ip.split(".")
                if len(octets) != 4 or ip.startswith(("127.", "169.254.")):
                    continue
                a, b = int(octets[0]), int(octets[1])
                if a == 192 and b == 168:
                    scored.append((3 + penalty, ip))
                elif a == 10:
                    scored.append((2 + penalty, ip))
                elif a == 172 and 16 <= b <= 31:
                    scored.append((1 + penalty, ip))
        if scored:
            scored.sort(reverse=True)
            return scored[0][1]
    except Exception as e:
        logger.debug("best_lan_ip fallback: %s", e)
    return get_local_ip()


def interface_broadcast_addresses() -> list[str]:
    """Collect the directed broadcast address of every IPv4 interface.

    Virtual adapters (WSL, Hyper-V, VPN, Docker) mean the phone may live on
    any of several subnets; sending only to the default route's subnet
    misses phones on the others.
    """
    targets = {BROADCAST_ADDRESS}
    try:
        import psutil

        for _name, addrs in psutil.net_if_addrs().items():
            for addr in addrs:
                if addr.family == socket.AF_INET:
                    broadcast = getattr(addr, "broadcast", None)
                    if broadcast:
                        targets.add(broadcast)
    except Exception as e:
        logger.debug("interface enumeration failed: %s", e)
    return sorted(targets)


def start_broadcast(server_port: int, server_name: str | None = None) -> threading.Thread:
    if server_name is None:
        server_name = platform.node() or "PC-HW-Monitor"

    stop_event = threading.Event()

    def broadcast_loop():
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        logger.info("discovery broadcast started on %s:%d", "0.0.0.0", BROADCAST_PORT)

        while not stop_event.is_set():
            # Recompute every tick: DHCP, Wi-Fi and VPN can change the LAN IP;
            # never announce a stale (or loopback) address.
            local_ip = best_lan_ip()
            payload = json.dumps({
                "magic": MAGIC,
                "name": server_name,
                "ip": local_ip,
                "port": server_port,
                "version": "1.5",
            }).encode("utf-8")
            targets = interface_broadcast_addresses()
            # Subnet-directed broadcast (e.g. 192.168.1.255) survives routers
            # that swallow the global 255.255.255.255 packet; also cover the
            # default-route subnet even when psutil is unavailable.
            octets = local_ip.split(".")
            if len(octets) == 4 and local_ip != "127.0.0.1":
                targets.append(f"{octets[0]}.{octets[1]}.{octets[2]}.255")
            for target in dict.fromkeys(targets):
                try:
                    sock.sendto(payload, (target, BROADCAST_PORT))
                except Exception as e:
                    logger.debug("broadcast to %s failed: %s", target, e)
            stop_event.wait(BROADCAST_INTERVAL)

        sock.close()

    thread = threading.Thread(target=broadcast_loop, daemon=True, name="discovery-broadcast")
    thread.stop_event = stop_event  # type: ignore[attr-defined]
    thread.start()
    return thread


def stop_broadcast(thread: threading.Thread | None) -> None:
    """Signal the broadcaster to stop; safe to call with None or twice."""
    event = getattr(thread, "stop_event", None)
    if event is not None:
        event.set()
