import warnings

import numpy as np
from scipy.optimize import OptimizeWarning, curve_fit

from models.resultado_analisis import ResultadoAnalisis
from pipeline.etapa import EtapaPipeline


def lineal(s, a, b):
    return a + b * np.asarray(s)


def weidmann(s, v0, T, ell):
    return -v0 * np.expm1((ell - np.asarray(s)) / (v0 * T))


def metricas(observado, predicho, baseline=None):
    y, p = np.asarray(observado, dtype=float), np.asarray(predicho, dtype=float)
    if not len(y):
        return {"n": 0, "mse": np.nan, "rmse": np.nan, "r2": np.nan,
                "rmse_baseline_entrenamiento": np.nan, "skill_vs_baseline": np.nan,
                "fraccion_predicciones_negativas": np.nan}
    mse = float(np.mean((y - p) ** 2))
    sst = float(np.sum((y - y.mean()) ** 2))
    if baseline is None:
        baseline = float(y.mean())
    mse_baseline = float(np.mean((y - baseline) ** 2))
    return {"n": len(y), "mse": mse, "rmse": np.sqrt(mse),
            "r2": 1 - np.sum((y - p) ** 2) / sst if sst > np.finfo(float).eps * max(1., float(np.sum(y**2))) else np.nan,
            "rmse_baseline_entrenamiento": np.sqrt(mse_baseline),
            "skill_vs_baseline": 1 - mse / mse_baseline if mse_baseline > 0 else np.nan,
            "fraccion_predicciones_negativas": float(np.mean(p < 0))}


def separar_bloques(datos, fraccion, separacion):
    limites = datos.groupby("id_peaton").tiempo_s.agg(["min", "max"])
    corte = float(datos.tiempo_s.min() + fraccion * np.ptp(datos.tiempo_s))
    ids_ajuste = limites.index[limites["max"] < corte - separacion / 2]
    ids_evaluacion = limites.index[limites["min"] > corte + separacion / 2]
    etiquetas = np.full(len(datos), "excluido_frontera", dtype=object)
    etiquetas[datos.id_peaton.isin(ids_ajuste)] = "ajuste"
    etiquetas[datos.id_peaton.isin(ids_evaluacion)] = "evaluacion"
    return etiquetas, {"corte_s": corte, "separacion_s": separacion,
                       "n_peatones_ajuste": len(ids_ajuste), "n_peatones_evaluacion": len(ids_evaluacion),
                       "estrategia": "bloques temporales con trayectorias completas, por experimento"}


def ajustar_modelo(nombre, s, v):
    s, v = np.asarray(s, dtype=float), np.asarray(v, dtype=float)
    if len(s) < 8 or np.ptp(s) <= 1e-10 or not np.isfinite(s).all() or not np.isfinite(v).all():
        raise ValueError("Se requieren al menos ocho pares finitos y variación de espaciamiento.")
    if nombre == "lineal":
        funcion, nombres = lineal, ["a", "b"]
        pendiente, intercepto = np.polyfit(s, v, 1)
        p0, limites = [intercepto, pendiente], ([-np.inf, -np.inf], [np.inf, np.inf])
    else:
        funcion, nombres = weidmann, ["v0", "T", "ell"]
        ell_max = min(1.5, float(s.min()) * (1 - 1e-6))
        if ell_max <= 0:
            raise ValueError("Weidmann requiere espaciamientos positivos.")
        p0 = [float(np.clip(np.percentile(v, 95), 0.2, 3.5)), 1., min(.2, ell_max / 2)]
        limites = ([.05, .05, 0.], [4., 10., ell_max])
    with warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always", OptimizeWarning)
        parametros, cov = curve_fit(funcion, s, v, p0=p0, bounds=limites, maxfev=10000)
    condicion = float(np.linalg.cond(cov)) if np.isfinite(cov).all() else np.inf
    en_limite = np.isclose(parametros, limites[0], atol=1e-5) | np.isclose(parametros, limites[1], atol=1e-5)
    incertidumbre = np.isfinite(cov).all() and np.all(np.diag(cov) >= 0) and condicion < 1e12 and not en_limite.any() and not avisos
    errores = np.sqrt(np.maximum(np.diag(cov), 0)) if np.isfinite(cov).all() else np.full(len(parametros), np.nan)
    filas = []
    for i, (nombre_parametro, valor, error) in enumerate(zip(nombres, parametros, errores)):
        filas.append({"parametro": nombre_parametro, "estimacion": valor, "error_estandar": error,
                      "ic95_inferior": valor - 1.96 * error if incertidumbre else np.nan,
                      "ic95_superior": valor + 1.96 * error if incertidumbre else np.nan,
                      "ic95_utilizable": bool(incertidumbre), "en_limite": bool(en_limite[i]),
                      "limite_inferior": limites[0][i], "limite_superior": limites[1][i]})
    return funcion, parametros, filas, {"condicion_covarianza": condicion, "covarianza": cov.tolist(),
                                       "valores_iniciales": p0, "advertencias": [str(a.message) for a in avisos]}


class ModeladoMatematico(EtapaPipeline[ResultadoAnalisis, ResultadoAnalisis]):
    def ejecutar(self, entrada, contexto):
        for e in entrada.experimentos:
            d = e.datos
            d["conjunto"], e.particion = separar_bloques(d, contexto.fraccion_ajuste, contexto.separacion_s)
            validos = d.par_modelo_valido & d.s10_m.gt(0)
            ajuste = d.loc[validos & d.conjunto.eq("ajuste")]
            evaluacion = d.loc[validos & d.conjunto.eq("evaluacion")]
            seleccion = ajuste
            if contexto.max_ajuste and len(ajuste) > contexto.max_ajuste:
                seleccion = ajuste.iloc[np.linspace(0, len(ajuste) - 1, contexto.max_ajuste, dtype=int)]
            baseline = float(seleccion.velocidad_frame_m_s.mean()) if len(seleccion) else np.nan
            d["usado_ajuste"] = d.index.isin(seleccion.index)
            e.particion.update({"pares_ajuste": len(ajuste), "pares_evaluacion": len(evaluacion),
                                "pares_usados_ajuste": len(seleccion), "seleccion": "índices equiespaciados en orden peatón/frame; sin datos reservados"})
            for nombre in ["lineal", "weidmann"]:
                prediccion = f"prediccion_{nombre}_m_s"
                residuo = f"residuo_{nombre}_m_s"
                d[prediccion], d[residuo] = np.nan, np.nan
                try:
                    funcion, parametros, filas, diagnostico = ajustar_modelo(nombre, seleccion.s10_m, seleccion.velocidad_frame_m_s)
                    d.loc[validos, prediccion] = funcion(d.loc[validos, "s10_m"].to_numpy(), *parametros)
                    d.loc[validos, residuo] = d.loc[validos, "velocidad_frame_m_s"] - d.loc[validos, prediccion]
                    e.parametros.extend({"modelo": nombre, **fila} for fila in filas)
                    e.modelos.append({"modelo": nombre, "estado": "ajustado", **diagnostico})
                    for conjunto, tabla in [("ajuste", ajuste), ("evaluacion", evaluacion)]:
                        m = metricas(tabla.velocidad_frame_m_s, d.loc[tabla.index, prediccion], baseline)
                        e.evaluacion.append({"modelo": nombre, "conjunto": conjunto, **m})
                except (RuntimeError, ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
                    e.modelos.append({"modelo": nombre, "estado": "no_estimable", "motivo": str(error)})
                    for conjunto in ["ajuste", "evaluacion"]:
                        e.evaluacion.append({"modelo": nombre, "conjunto": conjunto, **metricas([], [], baseline)})
            print(f"  {e.nombre}: modelos {[m['estado'] for m in e.modelos]}, reserva {len(evaluacion)} pares")
        return entrada
