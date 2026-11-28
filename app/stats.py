"""Cálculo de indicadores por tramo (y por rol) a partir de las filas normalizadas."""
from collections import Counter


def indicadores(filas: list[dict], meses: list[str], min_n: int) -> dict:
    sel = [f for f in filas if not meses or f["mes"] in meses]
    n = len(sel)
    out = {"n": n, "confiable": n >= min_n, "indice": None, "pqrPct": None, "efPct": None,
           "sevDist": None, "obst": []}
    if n == 0:
        return out

    sev = [f["sev"] for f in sel if f["sev"] is not None]
    if sev:
        promedio = sum(sev) / len(sev)
        out["indice"] = round(100 - (promedio - 1) / 2 * 100)
        bajo = sum(1 for s in sev if s < 1.67)
        medio = sum(1 for s in sev if 1.67 <= s < 2.34)
        alto = len(sev) - bajo - medio
        out["sevDist"] = [
            {"label": "Bajo", "pct": round(bajo / len(sev) * 100), "key": "good"},
            {"label": "Medio", "pct": round(medio / len(sev) * 100), "key": "warn"},
            {"label": "Alto", "pct": round(alto / len(sev) * 100), "key": "crit"},
        ]

    con_pqr = [f for f in sel if f["pqr"] is not None]
    if con_pqr:
        presentaron = [f for f in con_pqr if f["pqr"]]
        out["pqrPct"] = round(len(presentaron) / len(con_pqr) * 100)
        con_sol = [f for f in presentaron if f["sol"] is not None]
        if con_sol:
            out["efPct"] = round(sum(1 for f in con_sol if f["sol"]) / len(con_sol) * 100)

    conteo = Counter()
    encuestados = 0
    for f in sel:
        if f["obst"]:
            encuestados += 1
            conteo.update(set(f["obst"]))
    if encuestados:
        out["obst"] = [{"text": t, "pct": round(c / encuestados * 100), "n": c}
                       for t, c in conteo.most_common(3)]
    return out


def por_rol(filas: list[dict], meses: list[str], min_n: int) -> dict:
    res = {"todos": indicadores(filas, meses, min_n)}
    for rol in sorted({f["rol"] for f in filas if f["rol"]}):
        res[rol] = indicadores([f for f in filas if f["rol"] == rol], meses, min_n)
    return res


def obstaculos_todos(filas: list[dict], meses: list[str]) -> list[dict]:
    """Todos los problemas mencionados (no solo el top 3), con menciones y % de encuestados que respondieron esa pregunta."""
    sel = [f for f in filas if not meses or f["mes"] in meses]
    conteo, encuestados = Counter(), 0
    for f in sel:
        if f["obst"]:
            encuestados += 1
            conteo.update(set(f["obst"]))
    return [{"text": t, "n": c, "pct": round(c / encuestados * 100)} for t, c in conteo.most_common()]
