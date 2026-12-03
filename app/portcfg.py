"""Port der App ändern – ohne Konsole.

Der Port steht in <Paketordner>/var/config.env (PF_PORT=…). Das Start-Skript von DSM liest ihn,
ebenso die DSM-Weiterleitung (ui/app.cgi → dsm_proxy.py). Nach dem Speichern startet sich die App
selbst neu (os.execv: gleicher Prozess, gleiche PID – DSM merkt davon nichts) und lauscht dann auf
dem neuen Port.
"""
import os
import re
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from .config import settings

# Ports, die auf einer Synology fast immer belegt oder reserviert sind
RESERVED = {
    20, 21, 22, 23, 25, 53, 80, 110, 137, 138, 139, 143, 161, 443, 445, 515, 548, 873, 993, 995,
    3260, 3261, 3262, 3263, 3306, 5000, 5001, 5005, 5006, 5353, 6690, 9000, 9900, 9901,
}
MIN_PORT = 1025


class PortError(ValueError):
    pass


def port_free(port: int, host: str = "") -> bool:
    """Lässt sich der Port gerade belegen? (kurz öffnen und sofort wieder schließen)"""
    for family, addr in ((socket.AF_INET, host or "0.0.0.0"),):
        s = socket.socket(family, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((addr, port))
        except OSError:
            return False
        finally:
            s.close()
    return True


def check_port(port: int) -> None:
    if not MIN_PORT <= port <= 65535:
        raise PortError(f"Bitte einen Port zwischen {MIN_PORT} und 65535 wählen.")
    if port in RESERVED:
        raise PortError(f"Port {port} ist auf der Synology für andere Dienste reserviert.")
    if port != settings.port and not port_free(port):
        raise PortError(f"Port {port} ist schon belegt – bitte einen anderen wählen.")


def write_config(port: int, path: Optional[Path] = None) -> Path:
    """PF_PORT in config.env setzen (andere Zeilen bleiben unverändert)."""
    path = path or settings.config_file
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        text = "# Postfach – Einstellungen. Nach Änderungen das Paket neu starten.\n"
    line = f"PF_PORT={port}"
    if re.search(r"^PF_PORT=.*$", text, flags=re.M):
        text = re.sub(r"^PF_PORT=.*$", line, text, flags=re.M)
    else:
        text = text.rstrip("\n") + "\n" + line + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return path


def _restart_later(delay: float) -> None:
    time.sleep(delay)  # Antwort an den Browser erst noch ausliefern
    print(f"[postfach] Neustart auf Port {os.environ.get('PF_PORT')}", flush=True)
    sys.stdout.flush()
    sys.stderr.flush()
    os.execv(sys.executable, [sys.executable, "-m", "app.main"])


def apply(port: int) -> None:
    """Neuen Port übernehmen: config.env schreiben, Hilfsdateien fürs DSM-Fenster aktualisieren, neu starten."""
    check_port(port)
    write_config(port)
    os.environ["PF_PORT"] = str(port)
    if settings.self_restart:
        threading.Thread(target=_restart_later, args=(1.5,), name="port-restart", daemon=True).start()


# --- Erreichbarkeit im Netzwerk ------------------------------------------------------------------------

LOCAL_HOST, LAN_HOST = "127.0.0.1", "0.0.0.0"


def lan_access() -> bool:
    """Lauscht die App gerade auf allen Netzwerk-Adressen (http://NAS:Port im LAN)?"""
    return settings.host not in (LOCAL_HOST, "localhost", "::1")


def write_host(host: str, path: Optional[Path] = None) -> Path:
    """PF_HOST in config.env setzen (andere Zeilen bleiben unverändert)."""
    path = path or settings.config_file
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        text = "# Einstellungen. Nach Änderungen das Paket neu starten.\n"
    line = f"PF_HOST={host}"
    if re.search(r"^#?\s*PF_HOST=.*$", text, flags=re.M):
        text = re.sub(r"^#?\s*PF_HOST=.*$", line, text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + "\n" + line + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return path


def apply_lan(lan: bool) -> None:
    """Direkten Zugriff im Netzwerk ein-/ausschalten: config.env schreiben und neu starten.
    Aus = nur noch über die NAS selbst (DSM-Fenster, Reverse Proxy von DSM mit https)."""
    host = LAN_HOST if lan else LOCAL_HOST
    write_host(host)
    os.environ["PF_HOST"] = host
    if settings.self_restart:
        threading.Thread(target=_restart_later, args=(1.5,), name="lan-restart", daemon=True).start()
