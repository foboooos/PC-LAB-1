"""Punto de entrada"""

import argparse
from pathlib import Path
from typing import Sequence

from pipeline.contexto import ContextoPipeline
from pipeline.pipeline import Pipeline
from stages import (
    AnalisisEspacial,
    AnalisisIndividual,
    CargaExperimentos,
    ComparacionExperimentos,
    ExportacionResultados,
    PreparacionTrayectorias,
)
from stages.numerico import AnalisisNumerico
from stages.espaciamiento import EspaciamientoLocal
from stages.modelado import ModeladoMatematico
from stages.visualizacion import VisualizacionResultados


def crear_parser() -> argparse.ArgumentParser:
    """Crea el analizador de argumentos de línea de comandos."""
    parser = argparse.ArgumentParser(
        description="Laboratorio 2: análisis numérico y modelado de dinámica peatonal."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("./data"),
        help="Archivo o directorio de entrada (por defecto: ./data).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("./results"),
        help="Directorio de salida (por defecto: ./results).",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=None,
        help="Frecuencia de muestreo del experimento, en cuadros por segundo.",
    )
    parser.add_argument("--geometria", type=Path, help="JSON con regiones rectangulares por experimento.")
    parser.add_argument("--ventana-suavizado", type=float, default=0.5, help="Ventana de media móvil en segundos.")
    parser.add_argument("--ventana-flujo", type=float, default=10.0, help="Ventana de conteo de cruces en segundos.")
    parser.add_argument("--fraccion-ajuste", type=float, default=0.7)
    parser.add_argument("--separacion", type=float, default=2.0, help="Separación entre bloques de ajuste y evaluación, en segundos.")
    parser.add_argument("--max-ajuste", type=int, default=20000, help="Máximo de filas de ajuste por corrida, 0 usa todas.")
    parser.add_argument("--repeticiones", type=int, default=7, help="Repeticiones del benchmark, mínimo 3.")
    parser.add_argument("--celdas", type=int, default=30, help="Celdas por eje del mapa de ocupación.")
    return parser


def main(argumentos: Sequence[str] | None = None) -> int:
    """Configura y ejecuta las etapas del pipeline."""
    configuracion = crear_parser().parse_args(argumentos)
    contexto = ContextoPipeline(
        ruta_entrada=configuracion.input,
        ruta_salida=configuracion.output,
        fps=configuracion.fps,
        geometria=configuracion.geometria,
        ventana_suavizado_s=configuracion.ventana_suavizado,
        ventana_flujo_s=configuracion.ventana_flujo,
        fraccion_ajuste=configuracion.fraccion_ajuste,
        separacion_s=configuracion.separacion,
        max_ajuste=configuracion.max_ajuste,
        repeticiones=configuracion.repeticiones,
        celdas=configuracion.celdas,
    )
    import math
    if not all(math.isfinite(v) and v > 0 for v in [contexto.ventana_suavizado_s, contexto.ventana_flujo_s]):
        raise ValueError("Las ventanas deben ser finitas y positivas.")
    if not 0 < contexto.fraccion_ajuste < 1 or not math.isfinite(contexto.separacion_s) or contexto.separacion_s < 0:
        raise ValueError("Fracción de ajuste entre 0 y 1; separación finita no negativa.")
    if contexto.max_ajuste < 0 or contexto.repeticiones < 3 or contexto.celdas < 2:
        raise ValueError("Máximo de ajuste no negativo, al menos 3 repeticiones y 2 celdas.")
    etapas = [
        CargaExperimentos(),
        PreparacionTrayectorias(),
        AnalisisNumerico(),
        AnalisisIndividual(),
        AnalisisEspacial(),
        EspaciamientoLocal(),
        ComparacionExperimentos(),
        ModeladoMatematico(),
        ExportacionResultados(),
        VisualizacionResultados(),
    ]
    pipeline = Pipeline(etapas)

    print("Configuración seleccionada:")
    print(f"  Entrada: {contexto.ruta_entrada}")
    print(f"  Salida: {contexto.ruta_salida}")
    frecuencia = str(contexto.fps) if contexto.fps is not None else "no especificada"
    print(f"  Frecuencia (fps): {frecuencia}")

    return 0 if pipeline.ejecutar(contexto) else 1


if __name__ == "__main__":
    raise SystemExit(main())
