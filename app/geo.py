"""Lee el KML de Google My Maps ("Vamos A La Obra") y lo convierte en una lista de tramos.

Cada tramo es un polígono. Reglas para identificarlo:
- La carpeta del KML dice a qué frente pertenece.
- En "Calle 92 y 94" el color del polígono separa las dos calles:
  naranja (F57C00) = Calle 92, morado (9C27B0) = Calle 94.
- El número del tramo sale del nombre ("TRAMO 3 (KR 13-KR 15)" -> 3). Con (frente, calle, número)
  se une cada respuesta de los formularios con su polígono.
"""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {"k": "http://www.opengis.net/kml/2.2"}
KML_LOCAL = Path(__file__).resolve().parent.parent / "data" / "Vamos_A_La_Obra.kml"

FOLDER_TO_FRENTE = {
    "calle 92 y 94": "c9294",
    "troncal avenida 68 grupo 2": "av68g2",
    "troncal avenida 68 grupo 8": "av68g8",
}
COLOR_TO_CALLE = {"F57C00": "92", "9C27B0": "94"}


def _frente_de_carpeta(nombre: str):
    n = nombre.strip().lower()
    if n in FOLDER_TO_FRENTE:
        return FOLDER_TO_FRENTE[n]
    if "zonas industriales" in n or "montevideo" in n:
        return "zind"
    return None


def _slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", texto.lower()).strip("-")


def norm_n(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _limpiar(nombre: str) -> str:
    return re.sub(r"\s+", " ", nombre).strip()


def parse_kml(texto: str) -> list[dict]:
    root = ET.fromstring(texto)
    tramos = []
    for folder in root.iter("{%s}Folder" % NS["k"]):
        nombre_carpeta = folder.findtext("k:name", default="", namespaces=NS)
        frente = _frente_de_carpeta(nombre_carpeta)
        if not frente:
            continue
        for pm in folder.findall("k:Placemark", NS):
            nombre = _limpiar(pm.findtext("k:name", default="", namespaces=NS))
            coords_el = pm.find(".//k:coordinates", NS)
            if coords_el is None or not nombre:
                continue
            anillo = []
            for c in coords_el.text.split():
                lng, lat, *_ = c.split(",")
                anillo.append([float(lat), float(lng)])
            style = pm.findtext("k:styleUrl", default="", namespaces=NS)
            m_color = re.search(r"poly-([0-9A-Fa-f]{6})", style)
            color = m_color.group(1).upper() if m_color else None
            m_num = re.search(r"tramo\s*(\d+)", nombre, re.I)
            numero = int(m_num.group(1)) if m_num else None
            calle = COLOR_TO_CALLE.get(color) if frente == "c9294" else None
            if frente == "c9294" and calle and numero:
                tid = f"c9294-c{calle}-t{numero}"
                corto = f"Calle {calle} · T{numero}"
            elif frente in ("av68g2", "av68g8") and numero:
                tid = f"{frente}-t{numero}"
                corto = f"Av 68 {'G2' if frente == 'av68g2' else 'G8'} · T{numero}"
            elif frente == "zind":
                n = norm_n(nombre)
                sector = "m" if "montevideo" in n else "pa"  # lo que no dice Montevideo es Puente Aranda (p. ej. "TRAMO 9 KR 63")
                calle = sector
                if sector == "m" and not numero and "68a" in n:
                    numero = 6  # el formulario lo llama "TRAMO 6 CL 20 (KR 68A -KR 68B)"
                etiqueta = "Montevideo" if sector == "m" else "P. Aranda"
                if sector and numero:
                    tid, corto = f"zind-{sector}-t{numero}", f"{etiqueta} · T{numero}"
                else:
                    tid, corto = f"zind-{_slug(nombre)}", nombre
            else:
                tid = f"{frente}-{_slug(nombre)}"
                corto = nombre.title()[:28]
            tramos.append({
                "id": tid,
                "frente": frente,
                "nombre": nombre,
                "corto": corto,
                "calle": calle,
                "numero": numero,
                "ref_contrato": (pm.findtext("k:description", default="", namespaces=NS) or "").strip() or None,
                "anillo": anillo,
            })
    tramos.sort(key=lambda t: (t["frente"], t["calle"] or "", t["numero"] or 99, t["nombre"]))
    return tramos


def cargar_tramos() -> list[dict]:
    """Usa el KML local. Si se define MYMAPS_KML_URL y el mapa es público, intenta traerlo en vivo."""
    import os

    url = os.getenv("MYMAPS_KML_URL")
    if url:
        try:
            import httpx

            r = httpx.get(url, follow_redirects=True, timeout=15)
            if r.status_code == 200 and r.text.lstrip().startswith("<?xml"):
                tramos = parse_kml(r.text)
                if tramos:
                    return tramos
        except Exception:
            pass
    return parse_kml(KML_LOCAL.read_text(encoding="utf-8"))
