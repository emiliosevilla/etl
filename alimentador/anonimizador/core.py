"""Motor de anonimización 100% offline (regex + NER opcional).

Derivado del ``anonimizar.py`` del vault cerebro
(``cerebro/referencias/metodologias/anonimizacion/anonimizar.py``), versionado
aquí como librería standalone para que el .exe no dependa del vault en runtime.

- Regex (siempre activo): DNI/NIE, teléfonos, emails, IBAN, matrículas, CP.
- NER (opcional, si onnxruntime + modelo ONNX local en ``models/piily-large``):
  detecta PERSON/ORG/LOC/ADDRESS/DATE en texto libre.
- Fail-closed: ``count_residual_pii`` permite bloquear la salida si quedan PII.
- Nunca envía nada a la red.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ---------- 1. REGEX (PII estructurado, en orden de prioridad) ----------

PATTERNS = [
    ("IBAN", re.compile(r"\b[A-Za-z]{2}[0-9]{2}(?:[\s-]?[0-9]{4}){4,5}(?:[\s-]?[0-9]{1,4})?\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    (
        "TEL",
        re.compile(
            r"(?<!\d)(?:\(?\+34\)?[\s.-]?)?(?:"
            r"[6789][0-9]{2}[\s.-]?[0-9]{3}[\s.-]?[0-9]{3}|"
            r"[6789][0-9]{2}[\s.-]?[0-9]{2}[\s.-]?[0-9]{2}[\s.-]?[0-9]{2}|"
            r"[89][0-9][\s.-]?[0-9]{3}[\s.-]?[0-9]{2}[\s.-]?[0-9]{2}"
            r")(?!\d)"
        ),
    ),
    ("DNI", re.compile(r"\b(?:[0-9]{2}\.?[0-9]{3}\.?[0-9]{3}|[XYZxyz]-?[0-9]{7})-?[A-Za-z]\b")),
    ("MATRICULA", re.compile(r"\b[0-9]{4}[\s-]?[BCDFGHJKLMNPRSTVWXYZ]{3}\b")),
    ("CP", re.compile(r"\b[0-5][0-9]{4}\b")),  # 5 dígitos; desactivable con include_cp=False
]

PLACEHOLDER_RE = re.compile(r"\[[A-Za-z_]+-\d+\]")

# ---------- 2. NER opcional (piily-large ONNX via onnxruntime, offline) ----------

NER_MODEL_DIR = Path(__file__).resolve().parent / "models" / "piily-large"


def load_ner(model_dir: Path | None = None):
    """Carga el modelo NER ONNX local si está disponible; devuelve None si falta."""
    model_dir = Path(model_dir) if model_dir else NER_MODEL_DIR
    onnx_file = None
    for cand in ("onnx/model_int8.onnx", "onnx/model.onnx"):
        if (model_dir / cand).is_file():
            onnx_file = cand
            break
    if onnx_file is None:
        return None
    try:
        if str(model_dir) not in sys.path:
            sys.path.insert(0, str(model_dir))
        from piily_onnx import PiiLy

        return PiiLy(str(model_dir), onnx_file=onnx_file)
    except Exception:
        return None


def ner_detect(text: str, ner) -> list[tuple[str, str, int, int]]:
    """Detecta entidades en texto libre usando el detector NER opcional."""
    spans = ner.detect(text)
    kind_map = {
        "PERSON_NAME": "PERSONA",
        "ORGANIZATION": "ENTIDAD",
        "ORGANISATION": "ENTIDAD",
        "LOCATION": "LUGAR",
        "ADDRESS": "DIRECCION",
        "DATE_TIME": "FECHA",
    }
    return [(text[s:e], kind_map[typ], s, e) for s, e, typ in spans if typ in kind_map]


# ---------- 3. Mapa y reemplazo ----------

class Mapa:
    """Tabla bidireccional determinista entre valores reales y placeholders."""

    def __init__(self):
        self.map: dict[str, str] = {}  # real -> placeholder
        self.counts: dict[str, int] = {}

    def placeholder(self, kind: str, real: str) -> str:
        if real in self.map:
            return self.map[real]
        self.counts[kind] = self.counts.get(kind, 0) + 1
        ph = f"[{kind}-{self.counts[kind]}]"
        self.map[real] = ph
        return ph


def _overlaps_any(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(start < e and s < end for s, e in spans)


def _collect_regex_spans(
    text: str,
    include_cp: bool = True,
    blocked_spans: list[tuple[int, int]] | None = None,
) -> list[tuple[int, int, str]]:
    """Recopila spans regex no solapados en orden de prioridad sobre `text`."""
    accepted: list[tuple[int, int, str]] = []
    occupied: list[tuple[int, int]] = list(blocked_spans or [])
    for kind, rx in PATTERNS:
        if kind == "CP" and not include_cp:
            continue
        for m in rx.finditer(text):
            s, e = m.span()
            if s == e or _overlaps_any(s, e, occupied):
                continue
            accepted.append((s, e, kind))
            occupied.append((s, e))
    accepted.sort(key=lambda item: item[0])
    return accepted


def _apply_spans(text: str, spans: list[tuple[int, int, str]], mapa: Mapa) -> str:
    """Sustituye spans no solapados y ordenados por sus placeholders en una sola pasada."""
    if not spans:
        return text
    parts: list[str] = []
    pos = 0
    for s, e, kind in spans:
        parts.append(text[pos:s])
        parts.append(mapa.placeholder(kind, text[s:e]))
        pos = e
    parts.append(text[pos:])
    return "".join(parts)


def anonymize(text: str, ner=None, include_cp: bool = True) -> tuple[str, Mapa]:
    """Anonimiza PII estructurado (regex) y opcionalmente entidades NER sin colisiones."""
    mapa = Mapa()
    regex_spans = _collect_regex_spans(text, include_cp=include_cp)
    out = _apply_spans(text, regex_spans, mapa)

    if ner:
        placeholder_spans = [m.span() for m in PLACEHOLDER_RE.finditer(out)]
        ner_kind_fallback = {
            "PERSON": "PERSONA",
            "ORG": "ENTIDAD",
            "LOCATION": "LUGAR",
            "ADDRESS": "DIRECCION",
        }
        ner_spans: list[tuple[int, int, str]] = []
        occupied = list(placeholder_spans)
        raw_ner = sorted(ner_detect(out, ner), key=lambda item: (item[2], -(item[3] - item[2])))
        for real, typ, s, e in raw_ner:
            if s >= e or not real.strip() or _overlaps_any(s, e, occupied):
                continue
            kind = ner_kind_fallback.get(typ, typ)
            ner_spans.append((s, e, kind))
            occupied.append((s, e))
        ner_spans.sort(key=lambda item: item[0])
        out = _apply_spans(out, ner_spans, mapa)

    return out, mapa


def count_residual_pii(text: str, include_cp: bool = True) -> int:
    """Cuenta coincidencias de PII regex restantes fuera de placeholders `[KIND-N]`."""
    placeholder_spans = [m.span() for m in PLACEHOLDER_RE.finditer(text)]
    return len(_collect_regex_spans(text, include_cp=include_cp, blocked_spans=placeholder_spans))


# ---------- 4. API de alto nivel usada por el ETL ----------

@dataclass
class ResultadoAnonimizacion:
    texto_anonimizado: str
    residuales: int
    entidades: int
    mapa: Mapa = field(repr=False)


def analizar_texto(texto: str, ner=None, include_cp: bool = True) -> ResultadoAnonimizacion:
    """Anonimiza y devuelve el texto resultante junto al recuento de PII residuales."""
    out, mapa = anonymize(texto, ner=ner, include_cp=include_cp)
    resid = count_residual_pii(out, include_cp=include_cp)
    return ResultadoAnonimizacion(
        texto_anonimizado=out,
        residuales=resid,
        entidades=len(mapa.map),
        mapa=mapa,
    )
