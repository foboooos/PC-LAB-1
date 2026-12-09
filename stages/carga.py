"""Etapa de carga de varios experimentos."""

import math
from io import StringIO
from pathlib import Path

import pandas as pd

from models.experimento import Experimento
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline

COLUMNAS = ["id_peaton", "frame", "x", "y", "z"]


class CargaExperimentos(EtapaPipeline[None, list[Experimento]]):
    def ejecutar(self, entrada: None, contexto: ContextoPipeline) -> list[Experimento]:
        ruta = contexto.ruta_entrada
        archivos = sorted(ruta.glob("*.txt")) if ruta.is_dir() else [ruta]
        if not archivos:
            raise ValueError(f"{ruta}: no contiene archivos .txt.")
        experimentos = []
        for archivo in archivos:
            experimento = self._leer_archivo(archivo)
            if experimento.fps is None:
                experimento.fps = contexto.fps
            if experimento.fps is None or not math.isfinite(experimento.fps) or experimento.fps <= 0:
                raise ValueError(f"{archivo}: se requieren FPS finitos y positivos; revisa el encabezado o --fps.")
            experimentos.append(experimento)
        print(f"  Experimentos cargados: {len(experimentos)}")
        return experimentos

    def _leer_archivo(self, ruta: Path) -> Experimento:
        filas = []
        lineas = []
        rechazos = []
        fps = None
        with ruta.open(encoding="utf-8") as archivo:
            for numero, texto in enumerate(archivo, 1):
                texto = texto.strip()
                if not texto:
                    continue
                if texto.startswith("#"):
                    if "framerate" in texto.lower():
                        try:
                            fps = float(texto.split(":", 1)[1].split()[0])
                        except (ValueError, IndexError) as error:
                            raise ValueError(f"{ruta}:{numero}: encabezado de FPS inválido.") from error
                    continue
                if len(texto.split()) != len(COLUMNAS):
                    rechazos.append({"linea": numero, "motivo": "cantidad_campos"})
                    continue
                filas.append(texto)
                lineas.append(numero)
        if not filas:
            raise ValueError(f"{ruta}: no contiene filas con cinco campos.")
        datos = pd.read_csv(StringIO("\n".join(filas)), sep=r"\s+", names=COLUMNAS, dtype=str)
        datos = datos.apply(pd.to_numeric, errors="coerce")
        datos["linea"] = lineas
        return Experimento(
            nombre=ruta.stem, fps=fps, datos=datos,
            validacion={"filas_entrada": len(filas) + len(rechazos), "rechazos": rechazos},
        )
