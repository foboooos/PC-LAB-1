import math
from statistics import median
from time import perf_counter

import numpy as np
import pandas as pd

from models.experimento import Experimento
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline


def segmentos_numpy(posiciones, frames, fps):
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("FPS debe ser finito y positivo.")
    dt = np.diff(np.asarray(frames, dtype=float)) / fps
    if np.any(dt <= 0):
        raise ValueError("Los frames deben ser estrictamente crecientes.")
    distancia = np.linalg.norm(np.diff(np.asarray(posiciones, dtype=float), axis=0), axis=1)
    return distancia, dt, distancia / dt


def aceleracion_tangencial(velocidades, tiempos_medios):
    dt = np.diff(tiempos_medios)
    if np.any(dt <= 0):
        raise ValueError("Los tiempos de rapidez deben ser crecientes.")
    return np.diff(velocidades) / dt


def descriptivos(valores):
    v = pd.Series(valores, dtype=float).dropna()
    q = v.quantile([0.1, 0.25, 0.5, 0.75, 0.9])
    return {"n": len(v), "media_m_s": v.mean(), "mediana_m_s": q[0.5],
            "min_m_s": v.min(), "max_m_s": v.max(), "varianza_m2_s2": v.var(ddof=1),
            "desviacion_m_s": v.std(ddof=1), "q1_m_s": q[0.25], "q3_m_s": q[0.75],
            "iqr_m_s": q[0.75] - q[0.25], "p10_m_s": q[0.1], "p90_m_s": q[0.9]}


def medir_benchmark(trayectoria, fps, repeticiones):
    obs = trayectoria.observaciones
    pares = [(o.x, o.y) for o in obs]
    posiciones = np.asarray(pares)

    def original():
        return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pares, pares[1:]))

    def vectorizado():
        return np.linalg.norm(np.diff(posiciones, axis=0), axis=1).sum()

    def con_conversion():
        return np.linalg.norm(np.diff(np.asarray(pares), axis=0), axis=1).sum()

    esperado = original()
    assert np.isclose(esperado, vectorizado(), rtol=1e-10, atol=1e-10)
    filas = []
    for nombre, funcion in [("bucle", original), ("numpy", vectorizado), ("numpy_con_conversion", con_conversion)]:
        funcion()
        tiempos = []
        for repeticion in range(repeticiones):
            inicio = perf_counter()
            valor = funcion()
            tiempos.append(perf_counter() - inicio)
            filas.append({"implementacion": nombre, "repeticion": repeticion + 1,
                          "n_observaciones": len(obs), "tiempo_s": tiempos[-1],
                          "distancia_m": valor, "error_absoluto_m": abs(valor - esperado)})
        for fila in filas[-repeticiones:]:
            fila["mediana_s"] = median(tiempos)
            fila["iqr_tiempo_s"] = float(np.percentile(tiempos, 75) - np.percentile(tiempos, 25))
    return filas


class AnalisisNumerico(EtapaPipeline[list[Experimento], list[Experimento]]):
    def ejecutar(self, entrada, contexto: ContextoPipeline):
        for e in entrada:
            d = e.datos
            siguientes = d.groupby("id_peaton", sort=False)[["x", "y", "frame", "tiempo_s"]].shift(-1)
            df = siguientes["frame"] - d["frame"]
            continuo = df.eq(1)
            d["tramo"] = ((d.id_peaton != d.id_peaton.shift()) | d.salto_frames).cumsum()
            d["dt_segmento_s"] = (df / e.fps).where(continuo)
            d["distancia_segmento_m"] = np.hypot(siguientes.x - d.x, siguientes.y - d.y).where(continuo)
            d["velocidad_m_s"] = d.distancia_segmento_m / d.dt_segmento_s
            d["tiempo_velocidad_s"] = (d.tiempo_s + siguientes.tiempo_s).div(2).where(continuo)
            anterior = d.groupby("tramo", sort=False)[["velocidad_m_s", "tiempo_velocidad_s", "dt_segmento_s"]].shift()
            d["aceleracion_m_s2"] = (d.velocidad_m_s - anterior.velocidad_m_s) / (d.tiempo_velocidad_s - anterior.tiempo_velocidad_s)
            d["tiempo_aceleracion_s"] = (d.tiempo_velocidad_s + anterior.tiempo_velocidad_s).div(2).where(d.aceleracion_m_s2.notna())
            d["velocidad_frame_m_s"] = (anterior.velocidad_m_s * d.dt_segmento_s + d.velocidad_m_s * anterior.dt_segmento_s) / (anterior.dt_segmento_s + d.dt_segmento_s)
            k = max(1, round(contexto.ventana_suavizado_s * e.fps))
            d["velocidad_suavizada_m_s"] = d.groupby("tramo", sort=False).velocidad_m_s.transform(lambda x: x.rolling(k, min_periods=k).mean())
            d["velocidad_suavizada_doble_m_s"] = d.groupby("tramo", sort=False).velocidad_m_s.transform(lambda x: x.rolling(2 * k, min_periods=2 * k).mean())
            resumen = descriptivos(d.velocidad_m_s)
            limite_inferior = resumen["q1_m_s"] - 1.5 * resumen["iqr_m_s"]
            limite_superior = resumen["q3_m_s"] + 1.5 * resumen["iqr_m_s"]
            d["atipico_iqr"] = (d.velocidad_m_s < limite_inferior) | (d.velocidad_m_s > limite_superior)
            filas = [{"unidad": "segmento", "id_peaton": None, **resumen}]
            for id_peaton, grupo in d.groupby("id_peaton", sort=False):
                filas.append({"unidad": "segmento_por_peaton", "id_peaton": id_peaton, **descriptivos(grupo.velocidad_m_s)})
            e.estadisticas = pd.DataFrame(filas)
            e.validacion.update({"ventana_suavizado_muestras": k, "ventana_suavizado_efectiva_s": k / e.fps,
                                 "atipicos_iqr": int(d.atipico_iqr.sum()), "limite_iqr_inferior": limite_inferior,
                                 "limite_iqr_superior": limite_superior, "politica_huecos": "no conectar frames faltantes"})
            t = max(e.trayectorias, key=lambda t: len(t.observaciones))
            e.benchmark = medir_benchmark(t, e.fps, contexto.repeticiones)
            print(f"  {e.nombre}: NumPy, estadística, suavizado y benchmark listos")
        return entrada
