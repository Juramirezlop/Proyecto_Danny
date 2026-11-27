"""Convierte las respuestas de texto de los formularios en una gravedad de 1 a 3.

IMPORTANTE: esto es una heurística por palabras clave, hecha con las respuestas que existen hoy.
Hay que validarla con quien diseñó los formularios. Todas las reglas están en este archivo.

Escala: 1 = leve, 2 = medio, 3 = severo.
Índice de conformidad (0-100) = 100 - (gravedad_promedio - 1) / 2 * 100
"""
import re
import unicodedata


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


# Las opciones de selección múltiple vienen separadas por ", " seguido de mayúscula.
_MULTI = re.compile(r",\s+(?=[A-ZÁÉÍÓÚÑ])")


def split_multi(respuesta: str) -> list[str]:
    return [p.strip().rstrip(".").strip() for p in _MULTI.split(respuesta or "") if p.strip()]


# Preguntas cuya respuesta es "qué problema ve": no puntúan gravedad, se cuentan como frecuencia.
_OBSTACULO_Q = re.compile(
    r"(que tipo de obstaculo|que condicion|cual es el problema|que problema|que riesgos|que afectacion|"
    r"cuales son los principales obstaculos|principal (afectacion|impacto|molestia)|de que manera|"
    r"como ha (afectado|impactado))"
)
# Preguntas de uso (no miden calidad): no puntúan.
_USO_Q = re.compile(r"^utiliza\b")
# Preguntas del tipo "¿Ha sufrido...?": un "Sí" es malo. En las demás ("¿es suficiente...?") un "Sí" es bueno.
_DANO_Q = re.compile(r"^(se )?(ha|han|he)\b|\b(obligan|perjudic|afecta\b|ha sufrido|han sufrido)")

_ORDINALES = [
    (re.compile(r"^(excelente|muy buena|buena|bueno|adecuada|adecuado|optima|suficiente|efectiva)\b"), 1.0),
    (re.compile(r"^aceptable\b"), 1.5),
    (re.compile(r"^(muy peligros|altamente peligros|peligros)"), 3.0),
    (re.compile(r"^afectacion (alta|severa|critica|grave)"), 3.0),
    (re.compile(r"^afectacion (media|moderada)"), 2.0),
    (re.compile(r"^afectacion (baja|leve|minima)"), 1.0),
    (re.compile(r"^diariamente\b"), 3.0),
    (re.compile(r"^(varias veces|semanalmente|con frecuencia)"), 2.3),
    (re.compile(r"^(ocasionalmente|rara vez|esporadicamente)"), 1.5),
    (re.compile(r"^nunca\b"), 1.0),
    (re.compile(r"^se socializo, pero"), 2.0),
    (re.compile(r"^(regular|parcialmente|moderad[ao])\b"), 2.0),
    (re.compile(r"^(mala|malo|critica|critico|insuficiente|deficiente|pesima|nula|inexistente)\b"), 3.0),
    (re.compile(r"^no (ha|he|hay) (presentado|sufrido|tenido|experimentado|detectado|reportado|incidentes|afectaciones|danos|ningun)"), 1.0),
]


def _puntaje_tiempo(a: str):
    nums = [int(x) for x in re.findall(r"\d+", a)]
    if "mas de" in a and nums:
        return 3.0
    if not nums:
        return None
    mx = nums[0] if "menos de" in a else max(nums)
    for tope, p in ((5, 1.0), (15, 1.5), (30, 2.0), (40, 2.3), (60, 2.7)):
        if mx <= tope:
            return p
    return 3.0


def _puntaje_porcentaje(a: str):
    nums = [int(x) for x in re.findall(r"\d+", a)]
    if not nums:
        return None
    mx = nums[0] if "menos" in a else max(nums)
    for tope, p in ((10, 1.3), (25, 1.8), (50, 2.4)):
        if mx <= tope:
            return p
    return 3.0


def puntaje(pregunta: str, respuesta: str):
    """Gravedad 1-3 de una respuesta, o None si no se puede puntuar."""
    a = norm(respuesta)
    q = norm(pregunta).lstrip("¿ ").strip()
    if not a:
        return None
    if len(split_multi(respuesta)) > 1 or _USO_Q.search(q):
        return None
    if "minuto" in a:
        return _puntaje_tiempo(a)
    if "%" in a or "porcentaje" in q:
        p = _puntaje_porcentaje(a)
        if p is not None:
            return p
    for regla, valor in _ORDINALES:
        if regla.search(a):
            return valor
    si = bool(re.match(r"^(si|yes)\b", a))
    no = bool(re.match(r"^no\b", a))
    if si or no:
        dano = bool(_DANO_Q.search(q))
        if dano:
            return 3.0 if si else 1.0
        return 1.0 if si else 3.0
    return None


def opciones_obstaculo(pregunta: str, respuesta: str) -> list[str]:
    if not _OBSTACULO_Q.search(norm(pregunta)):
        return []
    return split_multi(respuesta)


def si_no(valor: str):
    v = norm(valor)
    if not v:
        return None
    if re.match(r"^(si|yes)\b", v):
        return True
    if re.match(r"^no\b", v):
        return False
    return None
