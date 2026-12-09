import json

import numpy as np
import pandas as pd

from models.experimento import Experimento
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline

N_ZONAS = 5           # el corredor se divide en 5 franjas iguales
VENTANA_FLUJO_S = 10  # el flujo se mide en ventanas de 10 s


def configurar_geometria(e, configuracion):
    g = dict(configuracion)
    if not g:
        g = {"x": [float(e.datos.x.min()), float(e.datos.x.max())],
             "y": [float(e.datos.y.min()), float(e.datos.y.max())],
             "fuente": "estimacion_rectangulo_observado"}
    g.setdefault("fuente", "configuracion_usuario")
    for eje in ["x", "y"]:
        limites = np.asarray(g.get(eje, []), dtype=float)
        if limites.shape != (2,) or not np.isfinite(limites).all() or limites[1] <= limites[0]:
            raise ValueError(f"{e.nombre}: geometría {eje} requiere dos límites finitos crecientes.")
        g[eje] = limites.tolist()
    g.setdefault("eje", "x" if np.ptp(g["x"]) >= np.ptp(g["y"]) else "y")
    if g["eje"] not in ["x", "y"]:
        raise ValueError("El eje del corredor debe ser x o y.")
    eje = g["eje"]
    g.setdefault("linea", float(np.mean(g[eje])))
    desplazamientos = e.datos.groupby("id_peaton")[eje].agg(["first", "last"])
    g.setdefault("direccion", 1 if (desplazamientos["last"] - desplazamientos["first"]).median() >= 0 else -1)
    if g["direccion"] not in [-1, 1] or not g[eje][0] < g["linea"] < g[eje][1]:
        raise ValueError("La línea debe estar dentro del corredor y la dirección debe ser -1 o 1.")
    g["area_m2"] = float(np.ptp(g["x"]) * np.ptp(g["y"]))
    e.geometria = g


def fracciones_rectangulo(a, b, limites):
    entrada = np.zeros(len(a))
    salida = np.ones(len(a))
    for j, (lo, hi) in enumerate(limites):
        delta = b[:, j] - a[:, j]
        quietos = delta == 0
        t0 = np.divide(lo - a[:, j], delta, out=np.full(len(a), -np.inf), where=~quietos)
        t1 = np.divide(hi - a[:, j], delta, out=np.full(len(a), np.inf), where=~quietos)
        entrada = np.maximum(entrada, np.minimum(t0, t1))
        salida = np.minimum(salida, np.maximum(t0, t1))
        salida[quietos & ((a[:, j] < lo) | (a[:, j] > hi))] = -1
    return entrada, salida


class AnalisisEspacial(EtapaPipeline[list[Experimento], list[Experimento]]):
    def ejecutar(self, entrada, contexto: ContextoPipeline):
        configuracion = json.loads(contexto.geometria.read_text(encoding="utf-8")) if contexto.geometria else {}
        for e in entrada:
            configurar_geometria(e, configuracion.get(e.nombre, configuracion.get("default", {})))
            d = e.datos
            g = e.geometria
            d["en_region"] = d.x.between(*g["x"]) & d.y.between(*g["y"])
            e.resultados_zonas = self._analizar_zonas(e)
            e.resultados_colectivos.update(self._calcular_densidad(e))
            e.resultados_colectivos.update(self._calcular_flujo(e, contexto.ventana_flujo_s))
            h, xs, ys = np.histogram2d(d.loc[d.en_region, "x"], d.loc[d.en_region, "y"],
                                      bins=contexto.celdas, range=[g["x"], g["y"]])
            ix, iy = np.indices(h.shape)
            e.ocupacion = pd.DataFrame({"x_min": xs[ix.ravel()], "x_max": xs[ix.ravel() + 1],
                                       "y_min": ys[iy.ravel()], "y_max": ys[iy.ravel() + 1],
                                       "n_observaciones": h.ravel().astype(int)})
            e.validacion["fuente_geometria"] = g["fuente"]
            e.validacion["observaciones_fuera_region"] = int((~d.en_region).sum())
            print(f"  {e.nombre}: zonas, ocupación, densidad y flujo; área {g['fuente']}")
        return entrada

    def _analizar_zonas(self, e):
        d, g = e.datos, e.geometria
        siguiente = d.groupby("id_peaton")[["x", "y", "tiempo_s"]].shift(-1)
        validos = d.velocidad_m_s.notna()
        a = d.loc[validos, ["x", "y"]].to_numpy()
        b = siguiente.loc[validos, ["x", "y"]].to_numpy()
        base = d.loc[validos]
        eje = ["x", "y"].index(g["eje"])
        bordes = np.linspace(*g[g["eje"]], N_ZONAS + 1)
        resultados = {}
        for z in range(N_ZONAS):
            limites = [list(g["x"]), list(g["y"])]
            limites[eje] = [bordes[z], bordes[z + 1]]
            t0, t1 = fracciones_rectangulo(a, b, limites)
            mascara = t1 > t0
            estacionario = a[:, eje] == b[:, eje]
            if z < N_ZONAS - 1:
                mascara &= ~(estacionario & (a[:, eje] == bordes[z + 1]))
            r = base.loc[mascara, ["id_peaton", "tiempo_s", "dt_segmento_s", "distancia_segmento_m"]].copy()
            f0, f1 = t0[mascara], t1[mascara]
            r["inicio"] = r.tiempo_s + f0 * r.dt_segmento_s
            r["fin"] = r.tiempo_s + f1 * r.dt_segmento_s
            r["dt"] = (f1 - f0) * r.dt_segmento_s
            r["distancia"] = (f1 - f0) * r.distancia_segmento_m
            r["p0"] = a[mascara, eje] + f0 * (b[mascara, eje] - a[mascara, eje])
            r["p1"] = a[mascara, eje] + f1 * (b[mascara, eje] - a[mascara, eje])
            nueva = r.id_peaton.ne(r.id_peaton.shift()) | ((r.inicio - r.fin.shift()).abs() > 1e-8)
            visitas = r.groupby(nueva.cumsum()).agg(dt=("dt", "sum"), p0=("p0", "first"), p1=("p1", "last"))
            completas = ((np.isclose(visitas.p0, bordes[z]) & np.isclose(visitas.p1, bordes[z + 1]))
                         | (np.isclose(visitas.p1, bordes[z]) & np.isclose(visitas.p0, bordes[z + 1])))
            resultados[f"zona_{z + 1}"] = {
                "inicio_m": bordes[z], "fin_m": bordes[z + 1], "n_peatones": int(r.id_peaton.nunique()),
                "velocidad_media_m_s": r.distancia.sum() / r.dt.sum() if r.dt.sum() else np.nan,
                "tiempo_medio_paso_s": visitas.loc[completas, "dt"].mean(),
                "n_pasos_completos": int(completas.sum()),
                "tiempo_medio_permanencia_s": r.groupby("id_peaton").dt.sum().mean(),
                "exposicion_s": r.dt.sum(), "distancia_m": r.distancia.sum(),
            }
        tiempo = sum(r["exposicion_s"] for r in resultados.values())
        global_v = sum(r["distancia_m"] for r in resultados.values()) / tiempo if tiempo else np.nan
        for r in resultados.values():
            r["velocidad_relativa"] = r["velocidad_media_m_s"] / global_v if global_v > 0 else np.nan
        return resultados

    def _calcular_densidad(self, e):
        d, g = e.datos, e.geometria
        presentes = d.loc[d.en_region].groupby("frame").agg(n_peatones=("id_peaton", "nunique"), velocidad_media_m_s=("velocidad_frame_m_s", "mean"))
        frames = pd.Index(np.arange(d.frame.min(), d.frame.max() + 1), name="frame")
        serie = presentes.reindex(frames)
        observados = frames.isin(d.frame)
        serie["frame_observado"] = observados
        serie.loc[observados, "n_peatones"] = serie.loc[observados, "n_peatones"].fillna(0)
        serie["densidad_p_m2"] = serie.n_peatones / g["area_m2"]
        serie["flujo_especifico_p_m_s"] = serie.densidad_p_m2 * serie.velocidad_media_m_s
        serie["tiempo_s"] = (frames.to_numpy() - frames.min()) / e.fps
        e.serie_densidad = serie.reset_index().to_dict("records")
        return {"area_m2": g["area_m2"], "densidad_media_p_m2": serie.densidad_p_m2.mean(),
                "flujo_especifico_medio_p_m_s": serie.flujo_especifico_p_m_s.mean()}

    def _calcular_flujo(self, e, ventana):
        d, g = e.datos, e.geometria
        eje = g["eje"]
        transversal = "y" if eje == "x" else "x"
        lateral = g[transversal]
        signo = np.sign(d[eje] - g["linea"])
        lado = signo.replace(0, np.nan).groupby(d.tramo).ffill()
        previo_lado = lado.groupby(d.tramo).shift()
        previo = d.groupby("tramo")[[eje, transversal, "tiempo_s"]].shift()
        cambios = signo.eq(g["direccion"]) & previo_lado.eq(-g["direccion"])
        alpha = (g["linea"] - previo[eje]) / (d[eje] - previo[eje]).replace(0, np.nan)
        coordenada = previo[transversal] + alpha * (d[transversal] - previo[transversal])
        cruces = pd.DataFrame({"id": d.id_peaton, "t": previo.tiempo_s + alpha * (d.tiempo_s - previo.tiempo_s)})
        cruces = cruces.loc[cambios & coordenada.between(*lateral)].drop_duplicates("id")
        duracion = float(d.tiempo_s.max())
        if duracion <= 0:
            raise ValueError(f"{e.nombre}: duración de observación nula.")
        bordes = np.append(np.arange(0, duracion, ventana), duracion)
        conteos, _ = np.histogram(cruces.t, bins=bordes)
        e.serie_flujo = [{"ventana_inicio_s": float(a), "ventana_fin_s": float(b),
                          "duracion_s": float(b - a), "n_cruces": int(n), "flujo_p_s": n / (b - a)}
                         for a, b, n in zip(bordes[:-1], bordes[1:], conteos)]
        return {"linea_cruce_m": g["linea"], "n_cruces": len(cruces), "duracion_medicion_s": duracion,
                "flujo_p_s": len(cruces) / duracion}
