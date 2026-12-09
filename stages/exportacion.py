"""Etapa de exportación de resultados."""

import csv
import json
import math
import platform
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import matplotlib

from models.resultado_analisis import ResultadoAnalisis
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline


def _escribir_csv(ruta: Path, filas: list[dict]) -> None:
    """Escribe una lista de diccionarios como CSV (columnas = claves de la primera fila)."""
    if not filas:
        ruta.write_text("", encoding="utf-8")
        return
    with open(ruta, "w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=list(filas[0].keys()))
        escritor.writeheader()
        escritor.writerows(filas)


def json_seguro(valor):
    if isinstance(valor, dict):
        return {str(k): json_seguro(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [json_seguro(v) for v in valor]
    if isinstance(valor, np.generic):
        return json_seguro(valor.item())
    if isinstance(valor, float) and not math.isfinite(valor):
        return None
    if isinstance(valor, Path):
        return str(valor)
    return valor


class ExportacionResultados(EtapaPipeline[ResultadoAnalisis, ResultadoAnalisis]):
    """Exporta los resultados de los experimentos y su comparación."""

    def ejecutar(
        self,
        entrada: ResultadoAnalisis,
        contexto: ContextoPipeline,
    ) -> ResultadoAnalisis:
        """Guarda los resultados en la ruta de salida configurada."""
        contexto.ruta_salida.mkdir(parents=True, exist_ok=True)
        self._exportar(entrada, contexto.ruta_salida)
        configuracion = {"opciones": asdict(contexto), "python": sys.version, "plataforma": platform.platform(),
                         "versiones": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__, "matplotlib": matplotlib.__version__},
                         "experimentos": {e.nombre: {"fps": e.fps, "geometria": e.geometria, "particion": e.particion, "modelos": e.modelos} for e in entrada.experimentos}}
        (contexto.ruta_salida / "configuracion.json").write_text(json.dumps(json_seguro(configuracion), indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        print(f"  Resultados guardados en {contexto.ruta_salida}")
        return entrada

    def _exportar(self, resultados: ResultadoAnalisis, ruta_salida: Path) -> None:
        """Exporta los resultados a la ruta indicada."""
        exps = resultados.experimentos

        for experimento in exps:
            experimento.datos.to_csv(ruta_salida / f"{experimento.nombre}_procesados.csv.gz", index=False,
                                      float_format="%.10g", compression={"method": "gzip", "compresslevel": 1, "mtime": 0})
        with open(ruta_salida / "validacion.json", "w", encoding="utf-8") as archivo:
            json.dump(json_seguro({e.nombre: e.validacion for e in exps}), archivo, indent=2, ensure_ascii=False, allow_nan=False)

        for nombre, atributo in [("estadisticas", "estadisticas"), ("ocupacion", "ocupacion")]:
            tablas = [getattr(e, atributo).assign(experimento=e.nombre) for e in exps if not getattr(e, atributo).empty]
            if tablas:
                pd.concat(tablas, ignore_index=True).to_csv(ruta_salida / f"{nombre}.csv", index=False, float_format="%.10g")
        for nombre, atributo in [("benchmark", "benchmark"), ("parametros_modelos", "parametros"), ("evaluacion_modelos", "evaluacion")]:
            _escribir_csv(ruta_salida / f"{nombre}.csv", [{"experimento": e.nombre, **r} for e in exps for r in getattr(e, atributo)])

        individuales = [
            {"experimento": e.nombre, "id_peaton": id_peaton, **r}
            for e in exps
            for id_peaton, r in e.resultados_individuales.items()
        ]
        resumen = [{"experimento": e.nombre, **e.resultados_colectivos} for e in exps]
        zonas = [
            {"experimento": e.nombre, "zona": zona, **datos}
            for e in exps
            for zona, datos in e.resultados_zonas.items()
        ]
        densidad = [{"experimento": e.nombre, **f} for e in exps for f in e.serie_densidad]
        flujo = [{"experimento": e.nombre, **f} for e in exps for f in e.serie_flujo]

        _escribir_csv(ruta_salida / "individuales.csv", individuales)
        _escribir_csv(ruta_salida / "resumen_experimentos.csv", resumen)
        _escribir_csv(ruta_salida / "zonas.csv", zonas)
        _escribir_csv(ruta_salida / "densidad.csv", densidad)
        _escribir_csv(ruta_salida / "flujo.csv", flujo)
        with open(ruta_salida / "comparacion.json", "w", encoding="utf-8") as archivo:
            json.dump(json_seguro(resultados.comparacion), archivo, indent=2, allow_nan=False)
