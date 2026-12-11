"""ETL — alimentador local del vault cerebro (flujo E-T-L human-in-the-loop)."""

__version__ = "0.1.0"

try:
    from ._build import BUILD as __build__  # generado por scripts/build_sidecar.py
        # (gitignored)
except ImportError:
    __build__ = "dev"
