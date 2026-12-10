"""Motor de anonimización offline (regex + NER opcional)."""
from .core import Mapa, anonymize, analizar_texto, count_residual_pii, load_ner

__all__ = ["Mapa", "anonymize", "analizar_texto", "count_residual_pii", "load_ner"]
