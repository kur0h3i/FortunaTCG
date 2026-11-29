# Fortuna de escritorio para Windows

Fortuna como programa de Windows: doble clic en `Fortuna.exe` y se abre en su propia ventana, con tus datos en tu equipo. No hace falta Docker, ni Python, ni un servidor.

Por dentro es la misma Fortuna de siempre: el programa arranca el servidor solo para este equipo (escucha únicamente en `127.0.0.1`, en un puerto libre que elige al abrirse) y muestra la interfaz en una ventana de Microsoft Edge WebView2. Al cerrar la ventana se apaga el servidor. Sin telemetría: lo único que sale a internet es lo que ya hace Fortuna (precios e imágenes de Scryfall, MTGJSON y las descargas que pidas).

## Descargar

- **Versión publicada:** en la página del repositorio en GitHub, **Releases**, descarga `Fortuna-windows.zip`.
- **Última compilación:** pestaña **Actions**, flujo **Windows**, abre la ejecución más reciente en verde y descarga el artefacto `Fortuna-windows` (hay que haber iniciado sesión en GitHub; se guarda 30 días).

Descomprime el `.zip` donde quieras (por ejemplo, en `Documentos\Fortuna`) y abre `Fortuna\Fortuna.exe`. Deja junto al `.exe` la carpeta `_internal`: el programa la necesita. Para tenerlo a mano, clic derecho en `Fortuna.exe` → **Mostrar más opciones** → **Enviar a → Escritorio (crear acceso directo)**.

El `.zip` viene con un `.sha256` para comprobar que la descarga está entera: `Get-FileHash Fortuna-windows.zip` en PowerShell debe dar el mismo valor.

### Aviso de Windows SmartScreen

El `.exe` no está firmado (un certificado de firma de código cuesta dinero), así que la primera vez Windows puede decir **«Windows protegió su PC»**. Pulsa **Más información → Ejecutar de todas formas**. Si tu antivirus lo bloquea o lo pone en cuarentena, es un falso positivo habitual en programas hechos con PyInstaller: compílalo tú mismo (más abajo) o añade una excepción para la carpeta.

### WebView2

Windows 11 y Windows 10 actualizado ya traen **Microsoft Edge WebView2 Runtime**. Si falta, Fortuna se abre en tu navegador y muestra un aviso; al pulsar **Aceptar** en ese aviso, Fortuna se cierra. Para tener ventana propia, instala «WebView2 Runtime (Evergreen)» desde la web de Microsoft.

Si abres `Fortuna.exe` otra vez mientras ya está abierto, no arranca otra copia: trae al frente la ventana que ya tenías (o vuelve a abrir la pestaña del navegador).

## Dónde están tus datos

Todo está en `%APPDATA%\Fortuna` (escríbelo en la barra de direcciones del Explorador), normalmente `C:\Users\<tu usuario>\AppData\Roaming\Fortuna`:

| Fichero | Qué es |
|---|---|
| `fortuna.db` (y `fortuna.db-wal`, `fortuna.db-shm`) | Tu colección, mazos, compras, deseados… |
| `combos.json`, `meta_*.json`, `nombres_*.json` | Datos descargados desde la app (combos, meta, nombres traducidos) |
| `reportes.jsonl` | Los informes de «Reportar un fallo» |
| `fortuna.log` | Registro del programa, para cuando algo falla |
| `webview\` | Preferencias de la ventana (tema, etc.) |

Actualizar Fortuna (descomprimir un `.zip` nuevo encima o en otra carpeta) no toca estos datos. Desinstalar es borrar la carpeta del programa; tus datos siguen en `%APPDATA%\Fortuna` hasta que la borres tú.

## Copia de seguridad

1. Cierra Fortuna (la ventana).
2. Copia la carpeta `%APPDATA%\Fortuna` entera a otro sitio (un disco USB, OneDrive…).

Para recuperarla, con Fortuna cerrada, vuelve a poner esa carpeta en `%APPDATA%\Fortuna`. Copia siempre con Fortuna cerrada: con ella abierta, `fortuna.db` puede tener cambios aún en `fortuna.db-wal`.

## Limitaciones

- **Sin sincronización:** los datos viven solo en este equipo. Si quieres Fortuna en el móvil o en varios equipos a la vez, usa la versión con Docker en un servidor (ver el README principal).
- **Sin GatheRs:** la versión de escritorio no lee `.env` ni está pensada para conectarse a GatheRs; usa **Importar CSV** para traer tu colección.
- Sin ajustes por variables de entorno (juegos experimentales, moneda…): se usan los valores por defecto (solo Magic, precios en EUR).
- Solo Windows 10/11 de 64 bits.

## Compilar en tu propio Windows

Con [Python 3.13](https://www.python.org/downloads/windows/) instalado (marca «Add python.exe to PATH»), en PowerShell, dentro de la carpeta del repositorio:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r escritorio\requirements-escritorio.txt -c constraints.txt
pyinstaller --noconfirm --clean escritorio\fortuna.spec
```

El resultado queda en `dist\Fortuna\Fortuna.exe` (lleva su carpeta `_internal`). Para probarlo sin compilar: `python -X utf8 escritorio\fortuna_desktop.py`. Con `--servidor` arranca solo el servidor, sin ventana, e imprime la dirección; la variable `FORTUNA_CARPETA` cambia la carpeta de datos (útil para probar sin tocar la tuya).

Las pruebas del lanzador: `python -m pytest escritorio\tests` (con `FORTUNA_EXE=dist\Fortuna\Fortuna.exe` prueban el `.exe` ya construido).
