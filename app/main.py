"""Pulso Vial Bogotá: API + sitio estático. Lee tramos del mapa (KML) y respuestas de las hojas de Google."""
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import base64
import logging
import secrets

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import sources
from .geo import cargar_tramos
from .stats import por_rol
from . import export as xl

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
    resp = await call_next(request)
    if not request.url.path.startswith(("/img/", "/api/")):
        resp.headers["Cache-Control"] = "no-cache"  # el navegador revalida siempre: los cambios se ven al recargar
    return resp


def _ids_por_frente() -> dict:
    d = defaultdict(dict)
    for t in TRAMOS:
        if t["calle"] is not None or t["numero"] is not None:
            d[t["frente"]][(t["calle"], t["numero"])] = t["id"]
    return d


IDS = _ids_por_frente()


IMAGENES = BASE / "images"
CACHE = Path(os.getenv("THUMBS_DIR", "/tmp/pulso_thumbs"))
_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def _lista_fotos(frente_id: str) -> list[Path]:
    """Fotos generales del proyecto: todo lo que haya en images/<fotosDir>/ (orden alfabético = cronológico)."""
    fr = next((f for f in FRENTES if f["id"] == frente_id), None)
    d = IMAGENES / fr["fotosDir"] if fr and fr.get("fotosDir") else None
    if not d or not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.suffix.lower() in _EXT)


def _fotos(frente_id: str) -> list[dict]:
    n = len(_lista_fotos(frente_id))
    return [{"thumb": f"/img/{frente_id}/{i}?w=480", "full": f"/img/{frente_id}/{i}?w=1600"} for i in range(n)]


@app.get("/img/{frente_id}/{i}")
def imagen(frente_id: str, i: int, w: int = 480):
    """Foto redimensionada (y cacheada en disco) para no mandar los originales de varios MB."""
    fotos = _lista_fotos(frente_id)
    if not 0 <= i < len(fotos):
        raise HTTPException(404)
    w = max(160, min(w, 2400))
    destino = CACHE / f"{frente_id}-{i}-{w}.jpg"
    if not destino.exists():
        from PIL import Image, ImageOps
        CACHE.mkdir(parents=True, exist_ok=True)
        with Image.open(fotos[i]) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((w, w * 2))
            im.save(destino, "JPEG", quality=80, optimize=True)
    return FileResponse(destino, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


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
    filas_por_tramo, filas_por_frente, fuentes, meses_disp = _recoger(fresh)
    return _armar(lista_meses, filas_por_tramo, filas_por_frente, fuentes, meses_disp)


def _recoger(fresh: bool):
    filas_por_tramo = defaultdict(list)
    filas_por_frente = defaultdict(list)
    fuentes, meses_disp = {}, set()

    for frente in FRENTES:
        res = sources.cargar(frente, IDS[frente["id"]], forzar=fresh)
        fuentes[frente["id"]] = res["fuente"]
        if res["error"]:
            log.warning("%s: %s (fuente: %s)", frente["nombre"], res["error"], res["fuente"])
        if res["sin_tramo"]:
            log.warning("%s: %s respuesta(s) no se pudieron ubicar en un tramo", frente["nombre"], res["sin_tramo"])
        for f in res["filas"]:
            for tid in f["tramos"]:  # una respuesta puede aplicar a varios tramos
                filas_por_tramo[tid].append(f)
            filas_por_frente[frente["id"]].append(f)
            if f["mes"]:
                meses_disp.add(f["mes"])
    return filas_por_tramo, filas_por_frente, fuentes, meses_disp


def _armar(lista_meses, filas_por_tramo, filas_por_frente, fuentes, meses_disp):
    avisos = []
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
                     "formUrl": f.get("formUrl"), "prefill": f.get("prefill", {}), "contrato": f["contrato"], "fotos": _fotos(f["id"]),
                     "fuente": fuentes.get(f["id"]),
                     "stats": por_rol(filas_por_frente[f["id"]], lista_meses, MIN_RESPUESTAS) if f["activo"] else None}
                    for f in FRENTES],
        "avisos": avisos,
        "tramos": tramos_out,
    }


@app.get("/api/export")
def exportar(frente: str, tramo: str = "", meses: str = ""):
    """Excel estadístico de un segmento (todos sus tramos) o de un solo tramo."""
    fr = next((f for f in FRENTES if f["id"] == frente), None)
    if not fr:
        raise HTTPException(404, "Segmento no encontrado")
    lista_meses = [m for m in meses.split(",") if m]
    por_tramo, por_frente, fuentes, _ = _recoger(False)
    tramos = [t for t in TRAMOS if t["frente"] == frente]
    sel = None
    if tramo:
        sel = next((t for t in tramos if t["id"] == tramo), None)
        if not sel:
            raise HTTPException(404, "Tramo no encontrado")
    contrato = dict(fr["contrato"])
    if sel and sel["ref_contrato"] and not contrato.get("radicado"):
        contrato["radicado"] = sel["ref_contrato"]
    fr_x = {**fr, "contrato": contrato}
    datos = xl.construir(fr_x, tramos, sel, por_frente[frente], por_tramo, lista_meses, MIN_RESPUESTAS,
                         fuentes.get(frente) or "", fr.get("formUrl") or "")
    nombre = f"pulso-vial_{frente}" + (f"_{tramo}" if tramo else "") + f"_{datetime.now():%Y%m%d}.xlsx"
    return Response(datos, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


# El frontend se sirve desde la raíz (debe ir después de las rutas /api).
app.mount("/", StaticFiles(directory=BASE / "static", html=True), name="static")
