"""Trae las respuestas de las hojas de Google (una por formulario) y las convierte en filas normalizadas."""
import csv
import io
import os
import re
import time
from datetime import datetime
from pathlib import Path

import httpx

from .scoring import norm, opciones_obstaculo, puntaje, si_no

DATA = Path(__file__).resolve().parent.parent / "data"
USAR_MUESTRAS = os.getenv("USE_SAMPLES", "").lower() in ("1", "true", "si")
# En Railway nunca se muestran datos de muestra como si fueran reales (salvo que se pida explícitamente).
_pf = os.getenv("ALLOW_SAMPLE_FALLBACK")
PERMITIR_MUESTRA = (_pf.lower() in ("1", "true", "si")) if _pf is not None else not os.getenv("RAILWAY_ENVIRONMENT")
SA_JSON = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")
_cred = {"c": None}


def _token() -> str:
    """Token de la cuenta de servicio (solo lectura). Las hojas se comparten con su correo, no con el público."""
    import json
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account
    c = _cred["c"]
    if c is None:
        c = service_account.Credentials.from_service_account_info(
            json.loads(SA_JSON), scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
        _cred["c"] = c
    if not c.valid:
        c.refresh(Request())
    return c.token


def _descargar_api(hoja: dict) -> str:
    h = {"Authorization": f"Bearer {_token()}"}
    base = f"https://sheets.googleapis.com/v4/spreadsheets/{hoja['id']}"
    meta = httpx.get(base, params={"fields": "sheets.properties(sheetId,title)"}, headers=h, timeout=20)
    if meta.status_code != 200:
        raise RuntimeError(f"Sheets API HTTP {meta.status_code} (¿la hoja está compartida con la cuenta de servicio?)")
    titulo = next((x["properties"]["title"] for x in meta.json()["sheets"]
                   if str(x["properties"]["sheetId"]) == str(hoja["gid"])), None)
    if titulo is None:
        raise RuntimeError(f"No existe la pestaña con gid {hoja['gid']}")
    r = httpx.get(f"{base}/values/{titulo}", params={"valueRenderOption": "FORMATTED_VALUE"}, headers=h, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Sheets API HTTP {r.status_code}")
    out = io.StringIO()
    csv.writer(out).writerows(r.json().get("values", []))
    return out.getvalue()

ROLES = {
    "ciclista": "Ciclista",
    "peaton": "Peatón / Pasajero TP",
    "comerciante": "Comerciante",
    "residente": "Residente",
    "conductor": "Conductor",
    "carga": "Transportador de carga",
}

_cache: dict[str, dict] = {}


def _descargar(hoja: dict, frente_id: str = "") -> str:
    # 1) enlace "Publicar en la web" (CSV), guardado en una variable de entorno CSV_URL_<FRENTE>
    url = os.getenv(f"CSV_URL_{frente_id.upper()}")
    if not url:
        if SA_JSON:
            return _descargar_api(hoja)
        url = f"https://docs.google.com/spreadsheets/d/{hoja['id']}/export?format=csv&gid={hoja['gid']}"
    r = httpx.get(url, follow_redirects=True, timeout=20)
    texto = r.content.decode("utf-8-sig")
    es_csv = r.status_code == 200 and not texto.lstrip().lower().startswith(("<!doctype", "<html"))
    if not es_csv:
        raise RuntimeError(f"La hoja no es pública o no responde (HTTP {r.status_code})")
    return texto


def _fecha(valor: str):
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M:%S"):
        try:
            return datetime.strptime(valor.strip(), fmt)
        except ValueError:
            continue
    return None


def _rol(valor: str):
    v = norm(valor)
    for clave in ("ciclista", "peaton", "comerciante", "residente", "conductor", "carga"):
        if clave in v:
            return clave
    return None


def _numero(valor: str):
    m = re.search(r"tramo\s*(\d+)", valor or "", re.I)
    return int(m.group(1)) if m else None


def _normalizar(frente_id: str, texto: str, ids_tramo: dict) -> tuple[list[dict], int]:
    """Devuelve (filas, sin_tramo). ids_tramo: {(calle|None, numero): tramo_id} del frente."""
    lector = csv.reader(io.StringIO(texto))
    try:
        encabezados = [h.strip() for h in next(lector)]
    except StopIteration:
        return [], 0
    nh = [norm(h) for h in encabezados]

    def col(*claves):
        for i, h in enumerate(nh):
            if any(c in h for c in claves):
                return i
        return None

    i_ts = 0
    i_tramo = col("en cual tramo de la obra")
    i_rol = col("rol del encuestado")
    i_pqr = col("reclamo o pqr formal")
    i_sol = col("obtuvo solucion efectiva")
    i_c92 = col("tramo de la calle 92")
    i_c94 = col("tramo de la calle 94")
    i_sector = col("en cual sector")
    i_tmont = col("tramo de montevideo")
    i_tpa = col("tramo de puente aranda")
    meta = {i for i in (i_ts, i_tramo, i_rol, i_pqr, i_sol, i_c92, i_c94, i_sector, i_tmont, i_tpa) if i is not None}

    filas, sin_tramo = [], 0
    for fila in lector:
        if not any(c.strip() for c in fila):
            continue
        fila = fila + [""] * (len(encabezados) - len(fila))
        fecha = _fecha(fila[i_ts]) if fila[i_ts] else None
        calle, numero = None, None
        claves = []  # (calle|sector, numero) de cada tramo al que aplica la respuesta
        if frente_id == "zind":
            sector = "m" if "montevideo" in norm(fila[i_sector]) else "pa" if "puente" in norm(fila[i_sector]) else None
            texto_tramos = fila[i_tmont] if sector == "m" else fila[i_tpa] if sector == "pa" else ""
            # varios tramos separados por ", TRAMO ..." (selección múltiple)
            for op in re.split(r",\s+(?=TRAMO\b)", texto_tramos, flags=re.I):
                n = _numero(op)
                if n:
                    claves.append((sector, n))
        elif frente_id == "c9294":
            calle = "94" if "calle 94" in norm(fila[i_tramo]) else "92"
            sub = fila[i_c94] if calle == "94" else fila[i_c92]
            numero = _numero(sub)
        else:
            numero = _numero(fila[i_tramo]) if i_tramo is not None else None
        if frente_id != "zind":
            claves = [(calle, numero)]
        if frente_id == "c9294" and calle == "94" and numero == 1:
            claves = [("94", 5)]  # en el formulario KR 9-KR 11 es "Tramo 1"; en el mapa es el T5
        tramos_ids = [ids_tramo[k] for k in claves if k in ids_tramo]
        tramo_id = tramos_ids[0] if tramos_ids else None
        if not tramo_id:
            sin_tramo += 1
            continue

        severidades, obstaculos = [], []
        for i, (h, v) in enumerate(zip(encabezados, fila)):
            if i in meta or not v.strip():
                continue
            p = puntaje(h, v)
            if p is not None:
                severidades.append(p)
            obstaculos.extend(opciones_obstaculo(h, v))
        filas.append({
            "tramo": tramo_id,
            "tramos": tramos_ids,
            "mes": fecha.strftime("%Y-%m") if fecha else None,
            "fecha": fecha.strftime("%Y-%m-%d") if fecha else None,
            "rol": _rol(fila[i_rol]) if i_rol is not None else None,
            "sev": sum(severidades) / len(severidades) if severidades else None,
            "obst": obstaculos,
            "pqr": si_no(fila[i_pqr]) if i_pqr is not None else None,
            "sol": si_no(fila[i_sol]) if i_sol is not None else None,
        })
    return filas, sin_tramo


def cargar(frente: dict, ids_tramo: dict, forzar: bool = False, max_edad: int = 60) -> dict:
    """Respuestas normalizadas del frente. Cache en memoria; `forzar` vuelve a descargar (mín. 10 s entre descargas)."""
    clave = frente["id"]
    ahora = time.time()
    c = _cache.get(clave)
    if c:
        edad = ahora - c["t"]
        if edad < (10 if forzar else max_edad):
            return c

    hoja = frente.get("hoja")
    if not hoja:
        res = {"t": ahora, "filas": [], "fuente": "sin formulario", "sin_tramo": 0, "error": None}
        _cache[clave] = res
        return res

    texto, fuente, error = None, "hoja de Google", None
    if not USAR_MUESTRAS:
        try:
            texto = _descargar(hoja, clave)
        except Exception as e:  # sin red, hoja privada, etc.
            error = str(e)
    if texto is None and not (USAR_MUESTRAS or PERMITIR_MUESTRA):
        texto, fuente = "", "sin conexión"
    if texto is None:
        muestra = DATA / "samples" / hoja["muestra"]
        if muestra.exists():
            texto = muestra.read_text(encoding="utf-8-sig")
            fuente = "muestra local"
        else:
            texto, fuente = "", "sin datos"
    filas, sin_tramo = _normalizar(clave, texto, ids_tramo)
    res = {"t": ahora, "filas": filas, "fuente": fuente, "sin_tramo": sin_tramo, "error": error}
    _cache[clave] = res
    return res
