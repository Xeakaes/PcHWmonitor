import asyncio
import logging
import sys
import threading
import time
from pathlib import Path

from fastapi import FastAPI

from app import _run_forever
from tunnel import TunnelManager, TunnelState

logger = logging.getLogger("pchw.tray")


def connection_payload(port: int, token: str, tunnel_url: str | None = None) -> str:
    """Build the QR payload shared by the tray and terminal startup banner."""
    if tunnel_url:
        from urllib.parse import urlparse

        host = urlparse(tunnel_url).hostname
        if host:
            return f"pchw://connect?hostname={host}&token={token}"

    from discovery import best_lan_ip

    return f"pchw://connect?ip={best_lan_ip()}&port={port}&token={token}"


def _tray_backends_available() -> bool:
    """True if pystray (+ its Linux AppIndicator/Gtk backend via gi) and
    tkinter can be imported. Never raises."""
    try:
        import pystray  # noqa: F401
    except Exception:
        return False
    if sys.platform.startswith("linux"):
        # pystray's Linux backend needs Gtk / AppIndicator via gi; without it
        # Icon.run() would blow up on a headless box.
        try:
            import gi  # noqa: F401
        except Exception:
            return False
    try:
        import tkinter  # noqa: F401  # QR / tunnel-picker dialogs
    except Exception:
        return False
    return True


def try_run_tray() -> bool:
    """Probe whether a GUI tray can run on this machine.

    cli.py uses this to decide tray vs. headless on headless boxes where
    pystray/AppIndicator/tkinter may be missing. Never raises; returns False
    when any part of the stack is unavailable.
    """
    try:
        return _tray_backends_available()
    except Exception:
        return False


def _font(family: str, size: int):
    """Named font with graceful fallback to the toolkit default; never raises.

    Windows font names (Segoe UI, Consolas) are absent on Linux, so fall back
    instead of crashing the tray dialog.
    """
    try:
        from tkinter import font as _tkfont
        _tkfont.Font(family=family, size=size)
        return (family, size)
    except Exception:
        return None


def _tray_image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 6, 56, 46], radius=6, outline="#FFFFFF", width=5)
    d.line([(32, 46), (32, 54)], fill="#FFFFFF", width=5)
    d.line([(22, 54), (42, 54)], fill="#FFFFFF", width=5)
    d.line([(20, 30), (26, 30), (30, 22), (36, 38), (41, 30), (46, 30)], fill="#4DD0E1", width=4, joint="curve")
    return img


def _cloudflared_placement(extra: str = "") -> str:
    """Where to drop cloudflared next to the frozen binary, per platform.

    Windows ships `PcHwMonitor.exe`; on Linux the binary is `PcHwMonitor`
    with no extension. `extra` is appended after the name before the period.
    """
    name = "PcHwMonitor.exe" if sys.platform == "win32" else "PcHwMonitor"
    return f"Place it next to {name}{extra}."


def _run_tray(stop_event: threading.Event, token: str | None, port: int, tunnel: TunnelManager, tls: bool = False) -> None:
    import pystray

    active_token = token or "(restart required)"
    # Set by _show_exit (explicit user exit); the watch thread uses it to
    # distinguish "user closed the app" from "the server died on its own".
    exiting = threading.Event()

    def _connection_payload() -> str:
        return connection_payload(port, active_token, tunnel.url)

    def _copy_payload(icon, item):
        payload = _connection_payload()
        try:
            import subprocess
            import shutil
            if shutil.which("xclip"):
                subprocess.run(
                    ["xclip", "-selection", "clipboard"],
                    input=payload.encode("utf-8"), check=True,
                )
            else:
                subprocess.run(
                    ["clip"], input=payload.encode("utf-16-le"), check=True,
                )
            icon.notify("Connection info copied to clipboard.", "PC HW Monitor")
        except Exception:
            icon.notify("Copy failed. Use 'Show QR' instead.", "PC HW Monitor")

    def _show_qr(icon, item):
        threading.Thread(target=_open_qr_window, args=(_connection_payload(),), daemon=True).start()

    def _open_qr_window(payload: str) -> None:
        import io
        import tkinter as tk
        import qrcode
        try:
            qr = qrcode.QRCode(box_size=6, border=2)
            qr.add_data(payload)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            root = tk.Tk()
            root.title("PC HW Monitor — Scan to connect")
            photo = tk.PhotoImage(data=buf.getvalue())
            tk.Label(root, image=photo).pack(padx=12, pady=(12, 4))
            tk.Label(root, text=payload, wraplength=340, justify="center",
                     fg="#555555").pack(padx=12, pady=4)
            tk.Label(root, text='Scan with the app ("Fill via QR"), then tap Connect.',
                     justify="center").pack(pady=(2, 12))
            root.protocol("WM_DELETE_WINDOW", root.destroy)
            root.eval("tk::PlaceWindow . center")
            root.mainloop()
        except Exception as e:
            logger.exception("QR window failed")

    def _show_info(icon, item):
        info_text = (
            f"Port: {port}\n\n"
            f"Use 'Show QR' or 'Copy connection info'\n"
            f"to get the access key for the Android app.\n\n"
        )
        if tunnel.is_running and tunnel.url:
            info_text += f"\n\nTunnel: {tunnel.url}"
        icon.notify(info_text, "PC HW Monitor")

    # --- Tunnel actions ---
    def _start_quick_tunnel(icon, item):
        if tunnel.is_running:
            icon.notify("Tunnel already running.", "PC HW Monitor")
            return
        if not tunnel.has_cloudflared():
            icon.notify("cloudflared not found (looked next to the executable and in server/vendor).\n" + _cloudflared_placement(), "PC HW Monitor")
            return
        tunnel.start_quick(port, tls=tls)

    def _start_named_tunnel(icon, item):
        if tunnel.is_running:
            icon.notify("Tunnel already running.", "PC HW Monitor")
            return
        if not tunnel.has_cloudflared():
            icon.notify("cloudflared not found (looked next to the executable and in server/vendor).\n" + _cloudflared_placement(" or in vendor/"), "PC HW Monitor")
            return
        # Check if authenticated
        if not _is_cloudflared_authenticated():
            icon.notify("Not authenticated with Cloudflare.\nPlease run 'Cloudflare Login' first.", "PC HW Monitor")
            return
        # Fetch the tunnel list and show the picker off the tray thread so the
        # blocking cloudflared call doesn't freeze the tray UI (BULGU-39).
        threading.Thread(target=_choose_named_tunnel, daemon=True).start()

    def _choose_named_tunnel():
        """Run tunnel.list_tunnels() + picker on a daemon thread (not the tray thread)."""
        try:
            existing = tunnel.list_tunnels()
        except Exception:
            logger.exception("failed to list cloudflare tunnels")
            icon.notify("Tunnel list failed. See logs for details.", "PC HW Monitor")
            return
        if existing:
            _pick_tunnel(existing)
        else:
            _ask_new_tunnel_name()

    def _is_cloudflared_authenticated():
        """Check if cloudflared has a cert.pem (means user has logged in)."""
        cert_path = Path.home() / ".cloudflared" / "cert.pem"
        return cert_path.exists()

    def _resolve_hostname(name: str) -> str | None:
        """Reuse saved hostname for this tunnel, else prompt; blank/None aborts."""
        cfg = tunnel.get_config()
        if cfg.tunnel_name == name and cfg.hostname:
            return cfg.hostname
        import tkinter as tk
        from tkinter import simpledialog
        root = tk.Tk()
        root.withdraw()
        hostname = simpledialog.askstring("Hostname", "Public hostname (e.g. pc.example.com):", parent=root)
        root.destroy()
        if not hostname or not hostname.strip():
            return None
        return hostname.strip()

    def _pick_tunnel(existing):
        """Show dialog to pick existing tunnel or create new one."""
        import tkinter as tk
        from tkinter import simpledialog
        root = tk.Tk()
        root.withdraw()
        # Build choices
        choices = [info.name for info in existing]
        choices.append("+ Create new tunnel")
        # Simple selection dialog
        from tkinter import ttk
        dialog = tk.Toplevel(root)
        dialog.title("Cloudflare Tunnel")
        dialog.geometry("350x200")
        dialog.resizable(False, False)
        tk.Label(dialog, text="Select a tunnel to run:", font=_font("Segoe UI", 10)).pack(padx=10, pady=(10, 5))
        listbox = tk.Listbox(dialog, font=_font("Consolas", 10))
        for c in choices:
            listbox.insert(tk.END, c)
        listbox.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        selected = [None]
        def on_ok(event=None):
            sel = listbox.curselection()
            if sel:
                selected[0] = choices[sel[0]]
            dialog.destroy()
        def on_cancel():
            dialog.destroy()
        btn_frame = tk.Frame(dialog)
        btn_frame.pack(fill=tk.X, padx=10, pady=(0, 10))
        tk.Button(btn_frame, text="Run", width=8, command=on_ok).pack(side=tk.RIGHT, padx=(5, 0))
        tk.Button(btn_frame, text="Cancel", width=8, command=on_cancel).pack(side=tk.RIGHT)
        listbox.bind("<Double-Button-1>", on_ok)
        listbox.focus_set()
        dialog.protocol("WM_DELETE_WINDOW", on_cancel)
        dialog.update_idletasks()
        root.tk.call("tk::PlaceWindow", dialog, "center")
        root.wait_window(dialog)
        root.destroy()
        if selected[0] is None:
            return
        if selected[0] == "+ Create new tunnel":
            threading.Thread(target=_ask_new_tunnel_name, daemon=True).start()
        else:
            # Run existing tunnel
            name = selected[0]
            hostname = _resolve_hostname(name)
            if hostname is None:
                return
            threading.Thread(target=tunnel.start_named, args=(name, hostname, port), kwargs={"tls": tls}, daemon=True).start()

    def _ask_new_tunnel_name():
        """Ask for a new tunnel name + hostname, then start it."""
        import tkinter as tk
        from tkinter import simpledialog
        root = tk.Tk()
        root.withdraw()
        name = simpledialog.askstring("Create Cloudflare Tunnel", "Enter tunnel name:", parent=root)
        root.destroy()
        if not name or not name.strip():
            return
        tunnel_name = name.strip()
        hostname = _resolve_hostname(tunnel_name)
        if hostname is None:
            return
        threading.Thread(target=tunnel.start_named, args=(tunnel_name, hostname, port), kwargs={"tls": tls}, daemon=True).start()

    def _cloudflare_login(icon, item):
        if not tunnel.has_cloudflared():
            icon.notify("cloudflared not found (looked next to the executable and in server/vendor).", "PC HW Monitor")
            return
        icon.notify("Opening Cloudflare login page...\nAuthenticate in your browser.", "PC HW Monitor")
        def _run_login():
            ok = tunnel.login()
            icon.notify(
                "Cloudflare login successful." if ok else "Login failed — check cloudflared output.",
                "PC HW Monitor",
            )
        threading.Thread(target=_run_login, daemon=True).start()

    def _stop_tunnel(icon, item):
        if not tunnel.is_running:
            icon.notify("No tunnel running.", "PC HW Monitor")
            return
        tunnel.stop()
        icon.notify("Tunnel stopped.", "PC HW Monitor")

    def _copy_tunnel_url(icon, item):
        if not tunnel.is_running or not tunnel.url:
            icon.notify("No active tunnel URL to copy.", "PC HW Monitor")
            return
        try:
            import subprocess
            import shutil
            if shutil.which("xclip"):
                subprocess.run(
                    ["xclip", "-selection", "clipboard"],
                    input=tunnel.url.encode("utf-8"), check=True,
                )
            else:
                subprocess.run(
                    ["clip"], input=tunnel.url.encode("utf-16-le"), check=True,
                )
            icon.notify(f"Tunnel URL copied:\n{tunnel.url}", "PC HW Monitor")
        except Exception:
            icon.notify(f"Tunnel URL:\n{tunnel.url}", "PC HW Monitor")

    def _show_tunnel_url(icon, item):
        if not tunnel.is_running or not tunnel.url:
            icon.notify("No active tunnel.", "PC HW Monitor")
            return
        icon.notify(f"Tunnel URL:\n{tunnel.url}", "PC HW Monitor")

    def _show_exit(icon, item):
        exiting.set()
        tunnel.stop()
        stop_event.set()
        icon.stop()

    # Dynamic menu: show tunnel status
    def _tunnel_status_text(item=None):
        if tunnel.state is TunnelState.STARTING:
            return "Tunnel: starting..."
        if tunnel.state is TunnelState.RUNNING:
            return f"Tunnel: {tunnel.url or tunnel.tunnel_name}"
        if tunnel.state is TunnelState.ERROR:
            return f"Tunnel: error — {tunnel.last_error}"
        return "Tunnel: off"

    def _toggle_auto_start(icon, item):
        current = tunnel.get_config().auto_start
        tunnel.set_auto_start(not current)
        enabled = tunnel.get_config().auto_start
        icon.notify(
            f"Auto-start named tunnel {'enabled' if enabled else 'disabled'}.", "PC HW Monitor"
        )

    menu = pystray.Menu(
        pystray.MenuItem("Show QR", _show_qr, default=True),
        pystray.MenuItem("Copy connection info", _copy_payload),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Info", _show_info),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            _tunnel_status_text,
            pystray.Menu(
                pystray.MenuItem("Start Quick Tunnel", _start_quick_tunnel),
                pystray.MenuItem("Start Named Tunnel...", _start_named_tunnel),
                pystray.MenuItem("Stop Tunnel", _stop_tunnel),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Copy Tunnel URL", _copy_tunnel_url),
                pystray.MenuItem("Show Tunnel URL", _show_tunnel_url),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Cloudflare Login", _cloudflare_login),
                pystray.MenuItem(
                    "Auto-start named tunnel",
                    _toggle_auto_start,
                    checked=lambda item: tunnel.get_config().auto_start,
                ),
            ),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Exit", _show_exit),
    )
    icon = pystray.Icon("PcHwMonitor", _tray_image(), "PC HW Monitor", menu)
    tunnel.add_url_listener(lambda u: icon.notify(f"Tunnel ready:\n{u}", "PC HW Monitor"))
    tunnel.add_state_listener(
        lambda s: icon.notify(f"Tunnel error:\n{tunnel.last_error}", "PC HW Monitor")
        if s is TunnelState.ERROR
        else None
    )
    threading.Thread(target=tunnel.apply_auto_start, args=(port, tls), daemon=True).start()

    def _watch_server() -> None:
        stop_event.wait()
        if not exiting.is_set():
            # The server thread died without an explicit exit (e.g. port in
            # use, SIGTERM). Surface it instead of showing a stale QR/icon.
            logger.error("server stopped unexpectedly; is port %d in use?", port)
            try:
                icon.notify(
                    f"Server stopped. Port {port} may be in use by another program.",
                    "PC HW Monitor",
                )
            except Exception:
                logger.exception("tray shutdown notification failed")

    threading.Thread(target=_watch_server, daemon=True).start()
    icon.run()


def _serve_in_thread(
    app: FastAPI,
    port: int,
    stop_event: threading.Event,
    ssl_cert: str | None = None,
    ssl_key: str | None = None,
    control_factory=None,
) -> None:
    try:
        asyncio.run(
            _run_forever(
                app,
                port,
                stop_event,
                ssl_cert=ssl_cert,
                ssl_key=ssl_key,
                control_factory=control_factory,
            )
        )
    except asyncio.CancelledError:
        pass
    finally:
        stop_event.set()


def _run_with_tray(
    app: FastAPI,
    port: int,
    ssl_cert: str | None = None,
    ssl_key: str | None = None,
    tunnel_manager: TunnelManager | None = None,
    stop_event: threading.Event | None = None,
    control_factory=None,
) -> None:
    if stop_event is None:
        stop_event = threading.Event()
    thread = threading.Thread(
        target=_serve_in_thread,
        args=(app, port, stop_event, ssl_cert, ssl_key, control_factory),
        daemon=True,
    )
    thread.start()
    tunnel = tunnel_manager if tunnel_manager is not None else TunnelManager()
    try:
        _run_tray(stop_event, token=app.state.token, port=port, tunnel=tunnel, tls=bool(ssl_cert))
    except Exception:
        # Free the port so the headless fallback in cli.py can bind it again.
        stop_event.set()
        thread.join(timeout=5)
        stop_event.clear()
        raise
    tunnel.stop()
    thread.join(timeout=5)
    if app.state.fps_adapter is not None:
        app.state.fps_adapter.stop()
