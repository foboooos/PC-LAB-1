"""Modelo básico de una trayectoria peatonal."""

import math
import numpy as np
from dataclasses import dataclass, field

from .observacion import Observacion


@dataclass
class Trayectoria:
    """Representa las observaciones y cálculos propios de un peatón."""

    id_peaton: int
    observaciones: list[Observacion] = field(default_factory=list)

    def calcular_distancia_total(self) -> float:
        """Suma de las distancias entre posiciones consecutivas."""
        if len(self.observaciones) < 2:
            return 0.0
        posiciones = np.asarray([(o.x, o.y) for o in self.observaciones])
        frames = np.asarray([o.frame for o in self.observaciones])
        return float(np.linalg.norm(np.diff(posiciones, axis=0), axis=1)[np.diff(frames) == 1].sum())

    def calcular_desplazamiento(self) -> float:
        """Distancia en línea recta entre la primera y la última posición."""
        if len(self.observaciones) < 2:
            return 0.0
        inicio, fin = self.observaciones[0], self.observaciones[-1]
        return math.hypot(fin.x - inicio.x, fin.y - inicio.y)

    def calcular_velocidad_media(self, fps: float) -> float:
        """Distancia total dividida por el tiempo total observado (m/s)."""
        if len(self.observaciones) < 2:
            return 0.0
        frames = np.diff([o.frame for o in self.observaciones])
        tiempo = float(frames[frames == 1].sum()) / fps
        return self.calcular_distancia_total() / tiempo if tiempo > 0 else 0.0

    def calcular_segmentos(
            self, fps: float
        ) -> list[tuple[Observacion, Observacion, float]]:
            """Tramos entre observaciones consecutivas: (inicio, fin, velocidad en m/s)."""
            if not math.isfinite(fps) or fps <= 0:
                raise ValueError("FPS debe ser finito y positivo.")
            if len(self.observaciones) < 2:
                return []
            posiciones = np.asarray([(o.x, o.y) for o in self.observaciones])
            frames = np.diff([o.frame for o in self.observaciones])
            distancias = np.linalg.norm(np.diff(posiciones, axis=0), axis=1)
            indices = np.flatnonzero(frames == 1)
            return [(self.observaciones[i], self.observaciones[i + 1], float(distancias[i] * fps)) for i in indices]
