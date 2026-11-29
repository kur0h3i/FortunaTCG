# PyInstaller: Fortuna de escritorio en una carpeta (--onedir): dist/Fortuna/Fortuna.exe + dist/Fortuna/_internal/
# Construir, desde la raíz del repo:   pyinstaller --noconfirm --clean escritorio/fortuna.spec
# --onedir y no --onefile: el generador de mazos se lanza como subproceso del mismo .exe con un entorno mínimo (sin TEMP),
# y un --onefile tendría que descomprimirse en cada trabajo (lento, y sin TEMP no sabe dónde).
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

RAIZ = Path(SPECPATH).parent
GEN = RAIZ / "generador"

a = Analysis(
    [str(RAIZ / "escritorio" / "fortuna_desktop.py")],
    pathex=[str(RAIZ), str(GEN)],
    # junto a fortuna/ como en el repo: el código las busca con Path(__file__).parent.parent (db.RAIZ, main.RAIZ, mazos.GENERADOR)
    datas=[
        (str(RAIZ / "static"), "static"),
        (str(RAIZ / "datos"), "datos"),
        (str(RAIZ / "generador"), "generador"),   # run.py se ejecuta desde disco; trabajos.huella lee sus .py
        (str(RAIZ / "fortuna" / "schema.sql"), "fortuna"),
        (str(RAIZ / "LICENSE"), "."),
        (str(RAIZ / "ATRIBUCIONES.md"), "."),
    ],
    # el generador importa sus módulos por nombre desde run.py: así entran también las librerías estándar que usan
    hiddenimports=collect_submodules("fortuna") + collect_submodules("uvicorn") + sorted(p.stem for p in GEN.glob("*.py")),
    excludes=["tkinter", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [("X utf8", None, "OPTION")],   # modo UTF-8: el código abre ficheros sin encoding= y en Windows sería cp1252
    exclude_binaries=True,
    name="Fortuna",
    console=False,   # sin ventana negra; el registro va a %APPDATA%\Fortuna\fortuna.log
    upx=False,       # UPX dispara más falsos positivos de antivirus
)
coll = COLLECT(exe, a.binaries, a.datas, name="Fortuna", upx=False)
