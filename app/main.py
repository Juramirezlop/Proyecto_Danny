"""Pulso Vial Bogotá: API + sitio estático. Lee tramos del mapa (KML) y respuestas de las hojas de Google."""
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import base64
import logging
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from . import sources
from .geo import cargar_tramos
from .stats import por_rol

BASE = Path(__file__).resolve().parent.parent
MIN_RESPUESTAS = int(os.getenv("MIN_RESPUESTAS", "5"))

FRENTES = json.loads((BASE / "data" / "frentes.json").read_text(encoding="utf-8"))
TRAMOS = cargar_tramos()

app = FastAPI(title="Pulso Vial Bogotá")
log = logging.getLogger("pulso")

# Acceso con usuario y contraseña (opcional): si APP_USER y APP_PASSWORD existen, todo el sitio las exige.
APP_USER, APP_PASSWORD = os.getenv("APP_USER"), os.getenv("APP_PASSWORD")


@app.middleware("http")
async def proteger(request: Request, call_next):
    if APP_USER and APP_PASSWORD and request.url.path != "/api/health":
        ok = False
        h = request.headers.get("authorization", "")
        if h.lower().startswith("basic "):
            try:
                u, _, p = base64.b64decode(h[6:]).decode().partition(":")
                ok = secrets.compare_digest(u, APP_USER) and secrets.compare_digest(p, APP_PASSWORD)
            except Exception:
                ok = False
        if not ok:
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Pulso Vial"'})
    return await call_next(request)


def _ids_por_frente() -> dict:
    d = defaultdict(dict)
    for t in TRAMOS:
        d[t["frente"]][(t["calle"], t["numero"])] = t["id"]
    return d


IDS = _ids_por_frente()


@app.get("/api/health")
def health():
    return {"ok": True, "tramos": len(TRAMOS)}


@app.get("/api/data")
def data(meses: str = "", fresh: bool = False):
    """Todo lo que necesita el mapa: polígonos, indicadores por tramo y por rol, y metadatos.

    - meses: "2026-10,2026-11" (vacío = todo el periodo)
    - fresh: true vuelve a leer las hojas (con un mínimo de 10 s entre lecturas)
    """
    lista_meses = [m for m in meses.split(",") if m]
    filas_por_tramo = defaultdict(list)
    filas_por_frente = defaultdict(list)
    fuentes, avisos, meses_disp = {}, [], set()

    for frente in FRENTES:
        res = sources.cargar(frente, IDS[frente["id"]], forzar=fresh)
        fuentes[frente["id"]] = res["fuente"]
        if res["error"]:
            log.warning("%s: %s (fuente: %s)", frente["nombre"], res["error"], res["fuente"])
        if res["sin_tramo"]:
            log.warning("%s: %s respuesta(s) no se pudieron ubicar en un tramo", frente["nombre"], res["sin_tramo"])
        for f in res["filas"]:
            filas_por_tramo[f["tramo"]].append(f)
            filas_por_frente[frente["id"]].append(f)
            if f["mes"]:
                meses_disp.add(f["mes"])

    frentes_por_id = {f["id"]: f for f in FRENTES}
    tramos_out, roles_vistos = [], set()
    for t in TRAMOS:
        fr = frentes_por_id[t["frente"]]
        filas = filas_por_tramo.get(t["id"], [])
        roles_vistos.update(f["rol"] for f in filas if f["rol"])
        contrato = dict(fr["contrato"])
        if t["ref_contrato"] and not contrato.get("radicado"):
            contrato["radicado"] = t["ref_contrato"]
        tramos_out.append({
            "id": t["id"], "frente": t["frente"], "frenteNombre": fr["nombre"],
            "localidad": fr["localidad"], "activo": fr["activo"],
            "nombre": t["nombre"], "corto": t["corto"], "anillo": t["anillo"],
            "contrato": contrato,
            "stats": por_rol(filas, lista_meses, MIN_RESPUESTAS) if fr["activo"] else None,
        })

    return {
        "actualizado": datetime.now(timezone.utc).isoformat(),
        "minRespuestas": MIN_RESPUESTAS,
        "meses": sorted(meses_disp),
        "roles": [{"id": r, "label": sources.ROLES[r]} for r in sources.ROLES if r in roles_vistos],
        "frentes": [{"id": f["id"], "nombre": f["nombre"], "localidad": f["localidad"], "activo": f["activo"],
                     "fuente": fuentes.get(f["id"]),
                     "stats": por_rol(filas_por_frente[f["id"]], lista_meses, MIN_RESPUESTAS) if f["activo"] else None}
                    for f in FRENTES],
        "avisos": avisos,
        "tramos": tramos_out,
    }


# El frontend se sirve desde la raíz (debe ir después de las rutas /api).
app.mount("/", StaticFiles(directory=BASE / "static", html=True), name="static")
