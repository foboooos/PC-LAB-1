"""Entidad que agrupa los datos y resultados de un experimento."""

from dataclasses import dataclass, field

import pandas as pd

from .observacion import Observacion
from .trayectoria import Trayectoria


@dataclass
class Experimento:
    """Representa un conjunto de observaciones y sus análisis."""

    nombre: str
    observaciones: list[Observacion] = field(default_factory=list)
    trayectorias: list[Trayectoria] = field(default_factory=list)
    resultados_individuales: dict[int, dict[str, float]] = field(default_factory=dict)
    resultados_colectivos: dict[str, float] = field(default_factory=dict)
    fps: float | None = None
    resultados_zonas: dict[str, dict[str, float]] = field(default_factory=dict)
    serie_densidad: list[dict[str, float]] = field(default_factory=list)
    serie_flujo: list[dict[str, float]] = field(default_factory=list)
    datos: pd.DataFrame = field(default_factory=pd.DataFrame, repr=False)
    validacion: dict = field(default_factory=dict)
    geometria: dict = field(default_factory=dict)
    estadisticas: pd.DataFrame = field(default_factory=pd.DataFrame, repr=False)
    ocupacion: pd.DataFrame = field(default_factory=pd.DataFrame, repr=False)
    benchmark: list[dict] = field(default_factory=list)
    modelos: list[dict] = field(default_factory=list)
    parametros: list[dict] = field(default_factory=list)
    evaluacion: list[dict] = field(default_factory=list)
    particion: dict = field(default_factory=dict)
