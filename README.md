# Pulso Vial Bogotá

Mapa de percepción ciudadana de obras viales. Backend FastAPI + frontend Leaflet.
Tramos: KML de Google My Maps ("Vamos A La Obra"). Respuestas: hojas de Google de cada formulario.

## Correr local
    pip install -r requirements.txt
    uvicorn app.main:app --reload      # http://localhost:8000

## Variables de entorno
- MIN_RESPUESTAS (def. 5): bajo ese número el tramo se marca "muestra pequeña" (no se oculta).
- USE_SAMPLES=true: usa los CSV de data/samples en vez de Google.
- MYMAPS_KML_URL: (opcional) URL pública del KML para leer los tramos en vivo.

## Datos en vivo: "Publicar en la web" (la opción simple)
En cada hoja: Archivo → Compartir → Publicar en la web → pestaña de respuestas + formato CSV → Publicar → copiar el enlace.
Variables (Railway o PowerShell): `CSV_URL_C9294`, `CSV_URL_AV68G2`, `CSV_URL_AV68G8`. No se suben al repo.

## Alternativa: hojas privadas con cuenta de servicio (más compleja)
1. Google Cloud → habilita "Google Sheets API" → IAM → Cuentas de servicio → crear → Claves → JSON.
2. Comparte cada hoja de respuestas (botón Compartir) con el correo de la cuenta de servicio, rol **Lector**.
3. En Railway → Variables: `GOOGLE_SERVICE_ACCOUNT_JSON` = contenido completo del JSON.
4. Proteger el sitio: `APP_USER` y `APP_PASSWORD` (si existen, todo el sitio pide usuario y contraseña).
En Railway nunca se muestran datos de muestra como reales (`ALLOW_SAMPLE_FALLBACK=true` lo permite).
La API solo expone indicadores agregados por tramo/segmento, nunca respuestas individuales.

## Datos en vivo con hojas públicas (alternativa, menos segura)
Cada hoja de respuestas debe compartirse como **"Cualquier persona con el enlace: Lector"**.
Si no es pública, la app muestra los datos de muestra y un aviso. Los ids/gid de las hojas están en `data/frentes.json`
(el gid debe ser el de la pestaña con las respuestas del formulario).

## Índice de conformidad (heurística, validar con quienes diseñaron los formularios)
Cada respuesta puntúa 1 (bueno) a 3 (grave): escalas Buena/Regular/Mala, rangos de tiempo, Sí/No según polaridad.
Índice = 100 − (promedio − 1)/2 × 100. Alto ≥70, Medio ≥45, Bajo <45.
Las preguntas de selección múltiple de obstáculos se cuentan como frecuencia (top 3), no puntúan.

## Railway
1. Subir esta carpeta a un repo de GitHub.
2. Railway → New Project → Deploy from GitHub repo (detecta el Dockerfile y `railway.json`).
3. Settings → Networking → Generate Domain. Healthcheck: `/api/health`.

## Pendiente de datos reales
Localidades, radicado, contratista, valor, plazo y cronograma en `data/frentes.json` son placeholders.

## Cuarto segmento: Montevideo y Puente Aranda
Hoja: `CSV_URL_ZIND` (Publicar en la web → CSV). Una respuesta puede marcar varios tramos de Puente Aranda; cuenta una vez en el
segmento y en cada tramo marcado. Los polígonos "Polígono 6/7" del mapa no tienen nombre ni formulario: salen sin datos.

## Contratos (IDU - VALO) y formularios
`data/frentes.json` guarda contrato, interventoría, metas, fechas y el enlace (`formUrl`) al formulario de cada segmento.

## Fotos
Ver `static/fotos/LEEME.txt`.
