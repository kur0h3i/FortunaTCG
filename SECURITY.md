# Seguridad

## Modelo de amenazas

Fortuna es una aplicación **de un solo usuario, sin autenticación**, pensada para una red de confianza (tu casa, tu LAN o una red privada tipo Tailscale/WireGuard).

- **No la expongas a internet** ni a redes compartidas. Cualquiera que alcance el puerto puede leer y modificar tu colección y tus mazos, importar ficheros y lanzar trabajos de generación (CPU).
- Si necesitas acceso remoto, usa una VPN o un proxy inverso con autenticación delante.
- `compose.yaml` publica el puerto solo en `127.0.0.1` por defecto.

## Defensas incluidas

- Cabecera `Host` restringida (IP, `localhost`, nombres de red local o `FORTUNA_HOSTS`) contra DNS rebinding.
- Las rutas que escriben exigen `Content-Type: application/json` (o `text/csv`) y rechazan un `Origin` distinto del `Host` (CSRF desde otras webs).
- CSP `default-src 'self'`; la interfaz pinta con `textContent`. Las fórmulas de CSV exportado se neutralizan.
- Ninguna URL de servicio externo se acepta desde la web (sin SSRF); `GATHERS_URL` solo viene del entorno.
- Límites de tamaño y filas en las importaciones CSV; todo o nada.
- La escritura en GatheRs está apagada por defecto, limitada a una colección «Precons» y a tres rutas, y un test estructural comprueba que ningún otro módulo hace peticiones que no sean GET. Es un freno contra errores, no contra código hostil.
- Contenedor sin root, solo lectura, `cap_drop: ALL`, `no-new-privileges`, límites de memoria/CPU/procesos.

## Privacidad

Con `FORTUNA_IMAGENES=1` el navegador pide las imágenes de cartas a los CDN de los proveedores (Scryfall, TCGdex…), que ven tu IP. Con `FORTUNA_IMAGENES=0` no se pide ninguna. Fortuna no envía telemetría.

## Avisar de una vulnerabilidad

No abras un issue público con detalles explotables. Usa el aviso privado de vulnerabilidades del repositorio (GitHub/Codeberg «Report a vulnerability») e incluye versión, pasos para reproducirlo e impacto. Solo se da soporte a la última versión de la rama principal.
