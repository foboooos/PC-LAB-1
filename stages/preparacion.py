"""Etapa de preparación de observaciones y trayectorias."""

import numpy as np
import pandas as pd

from models.experimento import Experimento
from models.observacion import Observacion
from models.trayectoria import Trayectoria
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline
from .carga import COLUMNAS


class PreparacionTrayectorias(EtapaPipeline[list[Experimento], list[Experimento]]):
    def ejecutar(
        self, entrada: list[Experimento], contexto: ContextoPipeline,
    ) -> list[Experimento]:
        for experimento in entrada:
            datos = experimento.datos.copy()
            if datos.empty:
                raise ValueError(f"{experimento.nombre}: no hay datos para preparar.")
            validacion = experimento.validacion
            rechazos = validacion.setdefault("rechazos", [])
            finitos = np.isfinite(datos[COLUMNAS].to_numpy()).all(axis=1)
            enteros = (
                datos[["id_peaton", "frame"]].ge(0).all(axis=1)
                & datos[["id_peaton", "frame"]].lt(2**63).all(axis=1)
                & datos[["id_peaton", "frame"]].mod(1).eq(0).all(axis=1)
            )
            validas = finitos & enteros
            rechazos.extend(
                {"linea": int(linea), "motivo": "valor_invalido"}
                for linea in datos.loc[~validas, "linea"]
            )
            datos = datos.loc[validas].copy()
            datos[["id_peaton", "frame"]] = datos[["id_peaton", "frame"]].astype("int64")
            cambios = datos.groupby("id_peaton", sort=False)["frame"].diff()
            validacion["retrocesos_orden_original"] = int(cambios.lt(0).sum())
            claves = ["id_peaton", "frame"]
            duplicadas = datos.duplicated(claves, keep="first")
            variaciones = datos.groupby(claves, sort=False)[["x", "y", "z"]].transform("nunique")
            conflictivas = variaciones.gt(1).any(axis=1)
            validacion["claves_conflictivas"] = int(datos.loc[conflictivas, claves].drop_duplicates().shape[0])
            descartadas = conflictivas | duplicadas
            rechazos.extend(
                {"linea": int(linea), "motivo": "duplicado_conflictivo" if conflicto else "duplicado_identico"}
                for linea, conflicto in zip(datos.loc[descartadas, "linea"], conflictivas.loc[descartadas])
            )
            datos = datos.loc[~descartadas].sort_values(claves, kind="stable").reset_index(drop=True)
            if datos.empty:
                raise ValueError(f"{experimento.nombre}: no quedan observaciones válidas.")
            diferencias = datos.groupby("id_peaton", sort=False)["frame"].diff()
            huecos = diferencias.gt(1)
            datos["salto_frames"] = huecos
            validacion["intervalos_con_huecos"] = int(huecos.sum())
            validacion["frames_faltantes"] = int((diferencias.loc[huecos] - 1).sum())
            validacion["filas_validas"] = len(datos)
            validacion["filas_rechazadas"] = len(rechazos)
            cantidades = datos.groupby("id_peaton").size()
            validacion["trayectorias_insuficientes"] = int(cantidades.lt(2).sum())
            if not cantidades.ge(2).any():
                raise ValueError(f"{experimento.nombre}: ninguna trayectoria tiene dos observaciones.")
            datos["tiempo_s"] = (datos["frame"] - datos["frame"].min()) / experimento.fps
            experimento.datos = datos
            observaciones = [Observacion(*fila) for fila in datos[COLUMNAS].itertuples(index=False, name=None)]
            experimento.observaciones = observaciones
            grupos = pd.Series(observaciones).groupby(datos["id_peaton"], sort=False)
            experimento.trayectorias = [Trayectoria(int(id_peaton), list(grupo)) for id_peaton, grupo in grupos]
            print(f"  {experimento.nombre}: {len(datos)} válidas, {len(rechazos)} rechazadas, {int(huecos.sum())} huecos")
        return entrada
