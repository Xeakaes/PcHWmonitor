import argparse
import asyncio
import logging
import os
import secrets
import sys
from pathlib import Path

from app import _run_forever, build_app
from tray import _run_with_tray
from tunnel import TunnelManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("pchw.cli")


def _redirect_noconsole_streams() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if getattr(sys, "frozen", False):
        try:
            handler = logging.FileHandler(Path(sys.executable).parent / "pchw.log", encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
            logging.getLogger().addHandler(handler)
        except Exception:
            pass


def main() -> None:
    _redirect_noconsole_streams()
    parser = argparse.ArgumentParser(description="PC HW Monitor bridge server")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--simulate", action="store_true", help="generate fake data instead of reading hardware")
    parser.add_argument("--source", choices=["auto", "http", "lib"], default="auto", help="data source: auto | http (LibreHardwareMonitor remote web server) | lib (embedded LibreHardwareMonitorLib)")
    parser.add_argument("--lhm-url", default="http://127.0.0.1:8085/data.json")
    parser.add_argument("--interval", type=int, default=1000, help="broadcast interval in ms")
    parser.add_argument("--fps-process", default=None, help="process name to measure FPS for (empty = auto)")
    parser.add_argument("--token", default=None, help="require clients to authenticate with this token")
    parser.add_argument("--ssl-cert", default=None, help="path to PEM certificate file for WSS, or 'auto' for self-signed")
    parser.add_argument("--ssl-key", default=None, help="path to PEM private key file for WSS")
    parser.add_argument("--tunnel", default=None, nargs="?", const="quick",
                        help="start a Cloudflare Tunnel. Use 'quick' for temporary URL, or provide a tunnel name for persistent URL")
    parser.add_argument("--tunnel-hostname", default=None, help="public hostname for a named tunnel (falls back to saved tunnel config)")
    args = parser.parse_args()

    # Always require auth: auto-generate if not provided
    token = args.token if args.token else secrets.token_urlsafe(16)

    # SSL setup
    ssl_cert = args.ssl_cert
    ssl_key = args.ssl_key
    if ssl_cert == "auto":
        from certs import load_or_create_cert
        from tunnel import default_config_dir
        import platform
        import socket
        hostname = platform.node()
        # Resolve local IP for SAN
        try:
            local_ip = socket.gethostbyname(hostname)
        except Exception:
            local_ip = "127.0.0.1"
        # Persist a self-signed cert (pin is stable across restarts)
        ssl_cert, ssl_key, _ = load_or_create_cert(default_config_dir(), hostname, local_ip)

    app = build_app(simulate=args.simulate, lhm_url=args.lhm_url, interval_ms=args.interval, source=args.source, fps_process=args.fps_process, token=token)
    if args.simulate:
        logger.info("running in SIMULATION mode on 0.0.0.0:%d", args.port)
    else:
        logger.info("running with source=%s on 0.0.0.0:%d (auth required)", args.source, args.port)

    # Cloudflare Tunnel — one shared manager (also handed to the tray)
    manager = TunnelManager(
        on_state=lambda s: logger.info("tunnel state: %s", s.value),
        on_url=lambda u: print(f"  TUNNEL: {u}"),
    )
    if args.tunnel == "quick":
        ok = manager.start_quick(args.port)
    elif args.tunnel is not None:
        hostname = args.tunnel_hostname or manager.get_config().hostname
        if not hostname:
            logger.error("named tunnel needs a hostname (--tunnel-hostname or saved config)")
            sys.exit(1)
        ok = manager.start_named(args.tunnel, hostname, args.port)
    else:
        ok = True
    if not ok:
        logger.error("tunnel failed: %s", manager.last_error)
        sys.exit(1)

    if getattr(sys, "frozen", False) and not args.simulate:
        _run_with_tray(app, args.port, ssl_cert=ssl_cert, ssl_key=ssl_key, tunnel_manager=manager)
    else:
        scheme = "wss" if ssl_cert else "ws"
        print(f"\n{'='*50}")
        print(f"  ACCESS TOKEN: {token}")
        print(f"  Enter this in the Android app's Access Key field")
        if ssl_cert:
            print(f"  SSL: enabled ({scheme}://)")
        if manager.url:
            print(f"  TUNNEL: {manager.url}")
        elif args.tunnel is not None:
            print(f"  TUNNEL: starting... check tray icon or logs")
        print(f"{'='*50}\n")
        asyncio.run(_run_forever(app, args.port, ssl_cert=ssl_cert, ssl_key=ssl_key))

    manager.stop()


if __name__ == "__main__":
    main()