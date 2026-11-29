"""Fortuna de escritorio (Windows): arranca el servidor en 127.0.0.1 en un puerto libre y abre la app en una ventana nativa
(pywebview + WebView2) o, si no hay WebView2, en el navegador. Los datos van en %APPDATA%\\Fortuna (FORTUNA_CARPETA lo cambia).

  Fortuna.exe                 ventana (o navegador si falta WebView2)
  Fortuna.exe --servidor      sin ventana: solo el servidor (pruebas, CI); se cierra con Ctrl+C o enviando «salir» al control
  Fortuna.exe --generador …   uso interno: el subproceso del generador de mazos (generador/run.py) dentro del .exe

Un solo ejemplar: fortuna.lock en la carpeta de datos; el segundo arranque avisa al primero por un socket de control local
(127.0.0.1, puerto en instancia.json) para que enfoque su ventana, y termina. Sin telemetría."""
import os, sys

if len(sys.argv) > 1 and sys.argv[1] == "--generador":   # antes de importar nada más: el hijo debe arrancar ligero
    import runpy
    sys.argv = ["run.py", *sys.argv[2:]]; sys.path.insert(0, os.getcwd())   # el Gestor lo lanza con cwd=generador/
    runpy.run_path("run.py", run_name="__main__"); sys.exit(0)

import argparse, json, logging, logging.handlers, signal, socket, threading, time, urllib.request, webbrowser
from pathlib import Path

CONGELADO = getattr(sys, "frozen", False)
if not CONGELADO:   # desde el repo: python escritorio/fortuna_desktop.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
TITULO = "Fortuna"
SIN_DIALOGOS = bool({"--servidor", "--sin-ventana"} & set(sys.argv))   # en CI un cuadro de diálogo se quedaría esperando
WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"   # clave documentada del runtime Evergreen
log = logging.getLogger("fortuna.escritorio")


def carpeta_datos() -> Path:
    """FORTUNA_CARPETA (pruebas) > %APPDATA%\\Fortuna > ~/.local/share/Fortuna (fuera de Windows)."""
    if os.environ.get("FORTUNA_CARPETA"): return Path(os.environ["FORTUNA_CARPETA"])
    return Path(os.environ.get("APPDATA") or Path.home() / ".local" / "share") / "Fortuna"


def socket_libre() -> socket.socket:
    """Socket ya enlazado a 127.0.0.1 en un puerto que elige el sistema: se le pasa tal cual a uvicorn (sin carrera entre elegir y usar)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0)); return s


class Ejemplar:
    """Candado de un solo ejemplar sobre fortuna.lock; el sistema lo suelta solo si el proceso muere."""
    def __init__(self, carpeta: Path):
        self.f = open(carpeta / "fortuna.lock", "a+")

    def tomar(self) -> bool:
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0); msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False


def avisar_al_otro(carpeta: Path, orden=b"enfocar", espera=15.0) -> bool:
    """Manda una orden al ejemplar que ya corre; espera un poco por si aún está arrancando y no ha escrito instancia.json."""
    fin = time.monotonic() + espera
    while time.monotonic() < fin:
        try:
            control = json.loads((carpeta / "instancia.json").read_text(encoding="utf-8"))["control"]
            with socket.create_connection(("127.0.0.1", int(control)), timeout=3) as s: s.sendall(orden + b"\n")
            return True
        except (OSError, ValueError, KeyError):
            time.sleep(0.3)
    return False


def escuchar_control(alertas) -> int:
    """Hilo en 127.0.0.1:<libre> que entiende «enfocar» y «salir» (una línea); cualquier otra cosa se ignora."""
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(4)

    def bucle():
        while True:
            try: cli, _ = srv.accept()
            except OSError: return
            with cli:
                cli.settimeout(2)
                try: orden = cli.recv(16).strip().decode("ascii", "replace")
                except OSError: continue
            if orden in alertas: alertas[orden]()
    threading.Thread(target=bucle, daemon=True, name="control").start()
    return srv.getsockname()[1]


def comando_generador(formato, entrada, salida):
    """El Gestor lanza el generador con este mismo programa (el .exe no trae un python.exe aparte)."""
    yo = [sys.executable] if CONGELADO else [sys.executable, "-X", "utf8", str(Path(__file__).resolve())]
    return [*yo, "--generador", "--formato", formato, "--entrada", str(entrada), "--salida", str(salida)]


def preparar_servidor(carpeta: Path, sock: socket.socket):
    os.environ["FORTUNA_DB"] = str(carpeta / "fortuna.db")   # combos/meta/nombres/reportes van junto a la BD
    import uvicorn
    from fortuna import main, trabajos as tr
    app = main.crear_app(gestor=tr.Gestor(os.environ["FORTUNA_DB"], carpeta / "trabajos", cmd=comando_generador))
    srv = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, lifespan="on"))
    hilo = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True, name="servidor")
    return srv, hilo


def esperar_salud(url, segundos=60.0, hilo=None) -> bool:
    abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open   # nunca por un proxy del sistema
    fin = time.monotonic() + segundos
    while time.monotonic() < fin and (hilo is None or hilo.is_alive()):
        try:
            with abrir(url + "/api/salud", timeout=2) as r:
                if r.status == 200 and json.load(r).get("ok"): return True
        except (OSError, ValueError):
            pass
        time.sleep(0.2)
    return False


def hay_webview2() -> bool:
    if os.name != "nt": return True   # fuera de Windows decide pywebview (GTK/Qt)
    import winreg
    for raiz, pre in ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\"), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\"), (winreg.HKEY_CURRENT_USER, "Software\\")):
        try:
            with winreg.OpenKey(raiz, pre + WEBVIEW2) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"): return True
        except OSError:
            pass
    return False


def mensaje(texto, error=False):
    """Cuadro de diálogo nativo en Windows (el .exe no tiene consola); fuera de Windows, al log y a stderr."""
    (log.error if error else log.info)(texto)
    if os.name == "nt" and not SIN_DIALOGOS:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, texto, TITULO, 0x10 if error else 0x40)
    elif sys.stderr: print(texto, file=sys.stderr)


def configurar_log(carpeta: Path):
    h = logging.handlers.RotatingFileHandler(carpeta / "fortuna.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[h], format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)
    if sys.stdout is None or sys.stderr is None:   # .exe sin consola: lo que se escriba ahí va al log, no a None
        flujo = open(carpeta / "fortuna-salida.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or flujo; sys.stderr = sys.stderr or flujo


def con_ventana(url, alertas, carpeta) -> bool:
    """True si la ventana se abrió y el usuario la cerró; False si no se pudo abrir (sin WebView2 o pywebview roto)."""
    if not hay_webview2():
        log.warning("WebView2 no está instalado"); return False
    try:
        import webview
        webview.settings["ALLOW_DOWNLOADS"] = True   # «Exportar CSV» y demás descargas
        w = webview.create_window(TITULO, url, width=1280, height=860, min_size=(900, 600))

        def enfocar():
            w.restore(); w.show(); w.on_top = True; w.on_top = False   # traer al frente sin dejarla fija encima
        alertas["enfocar"] = enfocar
        alertas["salir"] = w.destroy
        webview.start(gui="edgechromium" if os.name == "nt" else None, private_mode=False, storage_path=str(carpeta / "webview"))
        return True
    except Exception:
        log.exception("no se pudo abrir la ventana")
        return False


def en_navegador(url, alertas, salir: threading.Event):
    alertas["enfocar"] = lambda: webbrowser.open(url)
    webbrowser.open(url)
    if os.name == "nt":   # el aviso hace de «ventana»: al aceptarlo, Fortuna se cierra
        mensaje(f"Fortuna está abierta en tu navegador:\n{url}\n\nNo se encontró Microsoft Edge WebView2, así que no hay ventana propia "
                "(puedes instalar «WebView2 Runtime» de Microsoft).\n\nPulsa Aceptar para cerrar Fortuna.")
    else:
        salir.wait()


def principal(argv=None) -> int:
    p = argparse.ArgumentParser(prog="Fortuna", description="Fortuna de escritorio")
    p.add_argument("--servidor", "--sin-ventana", action="store_true", help="solo el servidor, sin ventana ni navegador")
    a = p.parse_args(argv)
    carpeta = carpeta_datos(); carpeta.mkdir(parents=True, exist_ok=True)
    configurar_log(carpeta)
    ejemplar = Ejemplar(carpeta)
    if not ejemplar.tomar():
        log.info("ya hay un Fortuna abierto: se le pide que se enfoque")
        if not avisar_al_otro(carpeta): mensaje("Fortuna ya está abierta, pero no responde. Ciérrala desde el Administrador de tareas y vuelve a abrirla.", error=True)
        return 0
    if CONGELADO and not sys.flags.utf8_mode: log.warning("el .exe no está en modo UTF-8 (revisa la opción X utf8 de fortuna.spec)")
    sock = socket_libre(); url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    srv, hilo = preparar_servidor(carpeta, sock)
    salir = threading.Event()
    alertas = {"enfocar": lambda: log.info("otro arranque pidió enfocar"), "salir": salir.set}
    control = escuchar_control(alertas)
    if hasattr(signal, "SIGTERM"): signal.signal(signal.SIGTERM, lambda *_: salir.set())   # --servidor: terminar = cerrar limpio
    hilo.start()
    try:
        if not esperar_salud(url, hilo=hilo):
            mensaje(f"Fortuna no ha podido arrancar. Mira el registro en:\n{carpeta / 'fortuna.log'}", error=True); return 1
        (carpeta / "instancia.json").write_text(json.dumps({"url": url, "control": control, "pid": os.getpid()}), encoding="utf-8")
        log.info("Fortuna en %s, datos en %s", url, carpeta)
        if a.servidor:
            if sys.stdout: print(url, flush=True)
            try: salir.wait()
            except KeyboardInterrupt: pass
        elif not con_ventana(url, alertas, carpeta):
            en_navegador(url, alertas, salir)
        return 0
    finally:   # cierre limpio: uvicorn termina sus peticiones y el lifespan; el candado se suelta al salir el proceso
        srv.should_exit = True; hilo.join(10)
        try: (carpeta / "instancia.json").unlink()
        except OSError: pass
        log.info("Fortuna cerrada")


if __name__ == "__main__":
    try:
        sys.exit(principal())
    except Exception as e:
        log.exception("error al arrancar")
        mensaje(f"Fortuna ha fallado al arrancar: {e}\nMira el registro en {carpeta_datos() / 'fortuna.log'}", error=True)
        sys.exit(1)
