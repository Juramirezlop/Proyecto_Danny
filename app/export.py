"""Excel estadístico por segmento o por tramo: contrato, indicadores, problemas y respuestas normalizadas."""
import io
import os
from datetime import datetime

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .stats import indicadores, obstaculos_todos, por_rol

INCLUIR_RESPUESTAS = os.getenv("EXPORT_RESPUESTAS", "true").lower() not in ("0", "false", "no")
AZUL, GRIS = "1F4E5F", "F2F4F5"
VERDE, AMBAR, ROJO = "C6E8D0", "FBE5B5", "F4C5BC"
ROLES = {"ciclista": "Ciclista", "peaton": "Peatón / Pasajero TP", "comerciante": "Comerciante",
         "residente": "Residente", "conductor": "Conductor", "carga": "Transportador de carga"}


def _nivel(idx):
    return "Sin datos" if idx is None else "Alto" if idx >= 70 else "Medio" if idx >= 45 else "Bajo"


def _color(idx):
    return None if idx is None else VERDE if idx >= 70 else AMBAR if idx >= 45 else ROJO


def _cabecera(ws, fila, titulos):
    for i, t in enumerate(titulos, 1):
        c = ws.cell(row=fila, column=i, value=t)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=AZUL)
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = ws.cell(row=fila + 1, column=1)


def _anchos(ws, anchos):
    for i, a in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(i)].width = a


def _pintar_indice(ws, fila, col, idx):
    col_hex = _color(idx)
    if col_hex:
        ws.cell(row=fila, column=col).fill = PatternFill("solid", fgColor=col_hex)


def _fila_ind(nivel, nombre, s):
    sev = {d["label"]: d["pct"] for d in (s["sevDist"] or [])}
    return [nivel, nombre, s["n"], "Sí" if s["confiable"] else "No (muestra pequeña)" if s["n"] else "—",
            s["indice"], _nivel(s["indice"]), sev.get("Bajo"), sev.get("Medio"), sev.get("Alto"), s["pqrPct"], s["efPct"]]


def construir(frente: dict, tramos: list[dict], tramo_sel: dict | None, filas_frente: list[dict],
              filas_por_tramo: dict, meses: list[str], min_n: int, fuente: str, form_url: str) -> bytes:
    wb = Workbook()
    contrato = frente["contrato"]
    i = contrato.get("interventoria") or {}
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
    periodo = ", ".join(sorted(meses)) if meses else "Todo el periodo"
    objetivo = tramo_sel or None

    # ---- Resumen
    ws = wb.active
    ws.title = "Resumen"
    ws["A1"] = "Pulso Vial Bogotá · " + (f"{frente['nombre']} · {objetivo['nombre']}" if objetivo else frente["nombre"])
    ws["A1"].font = Font(bold=True, size=14, color=AZUL)
    filas = [
        ("Alcance del reporte", "Tramo " + objetivo["corto"] if objetivo else "Segmento completo (todos los tramos)"),
        ("Localidad", frente["localidad"]), ("Periodo de respuestas", periodo), ("Generado", ahora),
        ("Fuente de las respuestas", fuente), ("Mínimo de respuestas para considerar fiable", min_n),
        ("Encuesta ciudadana", form_url), (None, None),
        ("INFORMACIÓN DEL CONTRATO (IDU - VALO)", None),
        ("Proyecto", contrato.get("proyecto")), ("Alcance", contrato.get("objeto")),
        ("Contrato de obra", contrato.get("radicado")), ("Tipo", contrato.get("tipo")),
        ("Contratista", contrato.get("contratista")), ("Valor del contrato (COP)", contrato.get("valor")),
        ("Fecha de inicio", contrato.get("inicio")), ("Fecha de finalización", contrato.get("fin")),
        ("Empleos generados", contrato.get("empleos")),
        ("Interventoría", i.get("radicado")), ("Contratista de interventoría", i.get("contratista")),
        ("Valor interventoría (COP)", i.get("valor")),
    ]
    r = 3
    for k, v in filas:
        if k:
            ws.cell(row=r, column=1, value=k).font = Font(bold=True)
            c = ws.cell(row=r, column=2, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if isinstance(v, (int, float)) and "COP" in k:
                c.number_format = '"$" #,##0'
        r += 1
    r += 1
    if contrato.get("metas"):
        ws.cell(row=r, column=1, value="METAS FÍSICAS").font = Font(bold=True)
        r += 1
        for m in contrato["metas"]:
            ws.cell(row=r, column=1, value=m["nombre"])
            ws.cell(row=r, column=2, value=m["cantidad"])
            r += 1
    _anchos(ws, [44, 80])

    # ---- Indicadores
    wi = wb.create_sheet("Indicadores")
    _cabecera(wi, 1, ["Nivel", "Nombre", "Respuestas", "Muestra fiable", "Índice de conformidad (0-100)", "Nivel del índice",
                      "% severidad baja", "% severidad media", "% severidad alta", "% presentó PQR", "% PQR con solución efectiva"])
    s_front = indicadores(filas_frente, meses, min_n)
    lineas = [_fila_ind("Segmento", frente["nombre"], s_front)]
    objetivos = [objetivo] if objetivo else tramos
    for t in objetivos:
        lineas.append(_fila_ind("Tramo", t["nombre"].strip(), indicadores(filas_por_tramo.get(t["id"], []), meses, min_n)))
    for k, ln in enumerate(lineas, 2):
        for j, v in enumerate(ln, 1):
            wi.cell(row=k, column=j, value=v)
        _pintar_indice(wi, k, 5, ln[4])
    _anchos(wi, [11, 52, 12, 20, 18, 14, 14, 14, 14, 14, 18])
    wi.row_dimensions[1].height = 42
    if not objetivo and len(lineas) > 2:
        ch = BarChart()
        ch.type, ch.title, ch.style = "bar", "Índice de conformidad por tramo", 10
        ch.y_axis.title, ch.height, ch.width = "Índice (0-100)", 9 + len(lineas) * 0.5, 22
        ch.add_data(Reference(wi, min_col=5, min_row=1, max_row=len(lineas) + 1), titles_from_data=True)
        ch.set_categories(Reference(wi, min_col=2, min_row=3, max_row=len(lineas) + 1))
        ch.legend = None
        wi.add_chart(ch, f"A{len(lineas) + 4}")

    # ---- Por rol
    wr = wb.create_sheet("Por rol")
    _cabecera(wr, 1, ["Nivel", "Nombre", "Rol", "Respuestas", "Índice de conformidad", "% presentó PQR", "% PQR con solución efectiva"])
    k = 2
    bloques = [("Segmento", frente["nombre"], filas_frente)] + [("Tramo", t["nombre"].strip(), filas_por_tramo.get(t["id"], [])) for t in objetivos]
    for nivel, nombre, fl in bloques:
        for rol, s in por_rol(fl, meses, min_n).items():
            if rol == "todos" or not s["n"]:
                continue
            for j, v in enumerate([nivel, nombre, ROLES.get(rol, rol), s["n"], s["indice"], s["pqrPct"], s["efPct"]], 1):
                wr.cell(row=k, column=j, value=v)
            _pintar_indice(wr, k, 5, s["indice"])
            k += 1
    _anchos(wr, [11, 52, 24, 12, 18, 14, 18])

    # ---- Problemas
    wp = wb.create_sheet("Problemas")
    _cabecera(wp, 1, ["Nivel", "Nombre", "Problema o riesgo mencionado", "Menciones", "% de quienes respondieron"])
    k = 2
    for nivel, nombre, fl in bloques:
        for o in obstaculos_todos(fl, meses):
            for j, v in enumerate([nivel, nombre, o["text"], o["n"], o["pct"] / 100], 1):
                wp.cell(row=k, column=j, value=v)
            wp.cell(row=k, column=5).number_format = "0%"
            k += 1
    _anchos(wp, [11, 52, 90, 11, 16])

    # ---- Respuestas (normalizadas, sin texto libre)
    if INCLUIR_RESPUESTAS:
        wa = wb.create_sheet("Respuestas")
        _cabecera(wa, 1, ["Fecha", "Tramo(s) marcados", "Rol", "Severidad promedio (1 bueno - 3 grave)", "Presentó PQR",
                          "Solución efectiva", "Problemas mencionados"])
        nombres = {t["id"]: t["corto"] for t in tramos}
        fuente_filas = filas_por_tramo.get(objetivo["id"], []) if objetivo else filas_frente
        k = 2
        for f in sorted((x for x in fuente_filas if not meses or x["mes"] in meses), key=lambda x: x.get("fecha") or ""):
            sev = None if f["sev"] is None else round(f["sev"], 2)
            sn = lambda v: None if v is None else "Sí" if v else "No"
            vals = [f.get("fecha") or f["mes"], ", ".join(nombres.get(t, t) for t in f["tramos"]),
                    ROLES.get(f["rol"], f["rol"]), sev, sn(f["pqr"]), sn(f["sol"]), " | ".join(f["obst"])]
            for j, v in enumerate(vals, 1):
                wa.cell(row=k, column=j, value=v)
            k += 1
        _anchos(wa, [12, 34, 24, 20, 12, 16, 110])

    # ---- Notas
    wn = wb.create_sheet("Notas")
    notas = ["Cómo leer este reporte",
             "Índice de conformidad = 100 - (severidad promedio - 1) / 2 × 100. Cada respuesta puntúa de 1 (bueno) a 3 (grave).",
             "Alto ≥ 70, Medio ≥ 45, Bajo < 45. Es una heurística: debe validarse con quienes diseñaron los formularios.",
             f"Muestra fiable: al menos {min_n} respuestas. Con menos, tómalo como indicio, no como resultado.",
             "Una respuesta puede marcar varios tramos: cuenta una vez en el segmento y una vez en cada tramo marcado.",
             "Los problemas se cuentan como frecuencia (selección múltiple) y no entran al índice.",
             "Información del contrato: IDU - VALO (información pública).",
             "La hoja Respuestas contiene datos normalizados, sin texto libre ni datos personales."]
    for n_, t in enumerate(notas, 1):
        wn.cell(row=n_, column=1, value=t).alignment = Alignment(wrap_text=True)
    wn["A1"].font = Font(bold=True, size=13, color=AZUL)
    _anchos(wn, [120])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
