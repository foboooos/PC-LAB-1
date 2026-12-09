"""Configuración de una ejecución del pipeline."""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class ContextoPipeline:
    """Contiene únicamente las opciones de ejecución del programa."""

    ruta_entrada: Path
    ruta_salida: Path
    fps: float | None = None
    geometria: Path | None = None
    ventana_suavizado_s: float = 0.5
    ventana_flujo_s: float = 10.0
    fraccion_ajuste: float = 0.7
    separacion_s: float = 2.0
    max_ajuste: int = 20000
    repeticiones: int = 7
    celdas: int = 30
