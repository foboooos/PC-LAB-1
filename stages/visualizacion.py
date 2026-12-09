from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from models.resultado_analisis import ResultadoAnalisis
from pipeline.etapa import EtapaPipeline
from .modelado import lineal, weidmann
from .informe import escribir_informe


def guardar(fig, ruta):
    fig.tight_layout()
    fig.savefig(ruta, dpi=120)
    plt.close(fig)


def muestra(tabla, maximo=5000):
    return tabla.iloc[np.linspace(0, len(tabla) - 1, min(maximo, len(tabla)), dtype=int)] if len(tabla) else tabla


def generar_figuras(resultado, ruta):
    ruta = Path(ruta)
    ruta.mkdir(parents=True, exist_ok=True)
    figuras = {}
    for indice, e in enumerate(resultado.experimentos, start=1):
        sufijo = e.nombre.rsplit("_", 1)[-1]
        corrida = sufijo if sufijo.isdigit() else f"{indice:02d}"
        carpeta = ruta / f"corrida_{corrida}"
        carpeta.mkdir(parents=True, exist_ok=True)
        d = e.datos
        fig, ax = plt.subplots(figsize=(7, 4))
        ids = d.id_peaton.unique()
        for id_peaton in ids[np.linspace(0, len(ids) - 1, min(30, len(ids)), dtype=int)]:
            grupo = d.loc[d.id_peaton.eq(id_peaton)]
            for _, tramo in grupo.groupby("tramo"):
                ax.plot(tramo.x, tramo.y, lw=.6, alpha=.7)
        ax.set(xlabel="X (m)", ylabel="Y (m)", title=f"Trayectorias: {e.nombre} (hasta 30 peatones)", aspect="equal")
        nombre = f"{e.nombre}_trayectorias.png"
        guardar(fig, carpeta / nombre)
        figuras.setdefault("trayectorias", f"{carpeta.name}/{nombre}")

        fig, axs = plt.subplots(1, 2, figsize=(10, 4))
        velocidades = d.velocidad_m_s.dropna()
        limite = velocidades.quantile(.995)
        axs[0].hist(velocidades, bins=60, log=True)
        axs[0].set(xlabel="Rapidez (m/s)", ylabel="Segmentos (escala log)", title="Rango completo")
        detalle = velocidades.loc[velocidades <= limite]
        axs[1].hist(detalle, bins=50)
        axs[1].set(xlabel="Rapidez (m/s)", ylabel="Segmentos", title=f"Detalle hasta P99,5 ({len(velocidades)-len(detalle)} fuera)")
        fig.suptitle(f"Distribución: {e.nombre}; extremos conservados")
        nombre = f"{e.nombre}_histograma.png"
        guardar(fig, carpeta / nombre)
        figuras.setdefault("histograma", f"{carpeta.name}/{nombre}")

        fig, ax = plt.subplots(figsize=(7, 4))
        tramo_id = d.groupby("tramo").velocidad_m_s.count().idxmax()
        s = d.loc[d.tramo.eq(tramo_id)]
        k = e.validacion["ventana_suavizado_muestras"]
        ax.plot(s.tiempo_velocidad_s, s.velocidad_m_s, alpha=.4, label="Original")
        ax.plot(s.tiempo_velocidad_s, s.velocidad_suavizada_m_s, label=f"Media móvil {k} muestras")
        ax.plot(s.tiempo_velocidad_s, s.velocidad_suavizada_doble_m_s, label=f"Media móvil {2*k} muestras")
        ax.set(xlabel="Tiempo (s)", ylabel="Rapidez (m/s)", title=f"Señal temporal: {e.nombre}, peatón {s.id_peaton.iloc[0]}")
        ax.set_yscale("symlog", linthresh=2)
        ax.set_ylabel("Rapidez (m/s; escala symlog)")
        ax.legend(fontsize=8)
        nombre = f"{e.nombre}_temporal.png"
        guardar(fig, carpeta / nombre)
        figuras.setdefault("temporal", f"{carpeta.name}/{nombre}")

        fig, ax = plt.subplots(figsize=(7, 4))
        celdas = e.ocupacion
        xs = np.r_[celdas.x_min.unique(), celdas.x_max.max()]
        ys = np.r_[celdas.y_min.unique(), celdas.y_max.max()]
        h = celdas.n_observaciones.to_numpy().reshape(len(xs) - 1, len(ys) - 1)
        imagen = ax.pcolormesh(xs, ys, h.T, shading="flat")
        fig.colorbar(imagen, ax=ax, label="Observaciones acumuladas")
        ax.set(xlabel="X (m)", ylabel="Y (m)", title=f"Ocupación acumulada: {e.nombre}", aspect="equal")
        nombre = f"{e.nombre}_ocupacion.png"
        guardar(fig, carpeta / nombre)
        figuras.setdefault("ocupacion", f"{carpeta.name}/{nombre}")

        fig, ax = plt.subplots(figsize=(7, 4))
        pares = d.loc[d.par_modelo_valido]
        for conjunto, color in [("ajuste", "tab:blue"), ("evaluacion", "tab:orange")]:
            s = muestra(pares.loc[pares.conjunto.eq(conjunto)])
            ax.scatter(s.s10_m, s.velocidad_frame_m_s, s=2, alpha=.2, color=color, label=conjunto)
        parametros = pd.DataFrame(e.parametros)
        if len(pares):
            xx = np.linspace(pares.s10_m.min(), pares.s10_m.max(), 200)
            for modelo, funcion, nombres in [("lineal", lineal, ["a", "b"]), ("weidmann", weidmann, ["v0", "T", "ell"])]:
                if len(parametros) and modelo in parametros.modelo.values:
                    pp = parametros.loc[parametros.modelo.eq(modelo)].set_index("parametro").estimacion
                    ax.plot(xx, funcion(xx, *pp.loc[nombres]), label=modelo)
        ax.set(xlabel="Espaciamiento medio K=10 (m)", ylabel="Rapidez en frame (m/s)", title=f"Espaciamiento y ajustes: {e.nombre}")
        ax.set_yscale("symlog", linthresh=2)
        ax.set_ylabel("Rapidez (m/s; escala symlog)")
        ax.legend(fontsize=8)
        nombre = f"{e.nombre}_ajustes.png"
        guardar(fig, carpeta / nombre)
        figuras.setdefault("ajustes", f"{carpeta.name}/{nombre}")

        fig, axs = plt.subplots(1, 2, figsize=(9, 4), sharey=True)
        for ax, modelo in zip(axs, ["lineal", "weidmann"]):
            s = muestra(d.loc[d.conjunto.eq("evaluacion") & d[f"residuo_{modelo}_m_s"].notna()])
            ax.scatter(s.s10_m, s[f"residuo_{modelo}_m_s"], s=2, alpha=.25)
            ax.axhline(0, color="black", lw=.8)
            ax.set(xlabel="Espaciamiento K=10 (m)", ylabel="Residuo (m/s)", title=modelo)
        fig.suptitle(f"Residuos en datos reservados: {e.nombre}")
        nombre = f"{e.nombre}_residuos.png"
        guardar(fig, carpeta / nombre)
        figuras.setdefault("residuos", f"{carpeta.name}/{nombre}")

    fig, ax = plt.subplots(figsize=(8, 4))
    grupos = [e.datos.velocidad_m_s.dropna().to_numpy() for e in resultado.experimentos]
    ax.boxplot(grupos, showfliers=True)
    ax.set_xticks(range(1, len(grupos) + 1), [e.nombre[-2:] for e in resultado.experimentos])
    ax.set(xlabel="Experimento", ylabel="Rapidez por segmento (m/s)", title="Distribuciones por experimento")
    ax.set_yscale("symlog", linthresh=2)
    ax.set_ylabel("Rapidez (m/s; escala symlog)")
    guardar(fig, ruta / "cajas_experimentos.png")
    figuras["cajas"] = "cajas_experimentos.png"

    fig, axs = plt.subplots(2, 2, figsize=(10, 7))
    for e in resultado.experimentos:
        densidad = pd.DataFrame(e.serie_densidad)
        flujo = pd.DataFrame(e.serie_flujo)
        etiqueta = e.nombre[-2:]
        axs[0, 0].plot(densidad.tiempo_s, densidad.densidad_p_m2, label=etiqueta, lw=.8)
        axs[0, 1].step(flujo.ventana_inicio_s, flujo.flujo_p_s, where="post", label=etiqueta, lw=.8)
        s = muestra(densidad)
        axs[1, 0].scatter(s.densidad_p_m2, s.velocidad_media_m_s, s=2, alpha=.15)
        axs[1, 1].scatter(s.densidad_p_m2, s.flujo_especifico_p_m_s, s=2, alpha=.15)
    axs[0, 0].set(xlabel="Tiempo (s)", ylabel="Densidad (personas/m²)", title="Densidad temporal")
    axs[0, 1].set(xlabel="Tiempo (s)", ylabel="J (personas/s)", title="Flujo de cruces")
    axs[1, 0].set(xlabel="Densidad (personas/m²)", ylabel="Rapidez (m/s)", title="Relación densidad-rapidez")
    axs[1, 0].set_yscale("symlog", linthresh=2)
    axs[1, 0].set_ylabel("Rapidez (m/s; escala symlog)")
    axs[1, 1].set(xlabel="Densidad (personas/m²)", ylabel="q (personas/(m s))", title="Flujo específico q = ρv")
    axs[0, 0].legend(ncol=3, fontsize=7)
    axs[0, 1].legend(ncol=3, fontsize=7)
    guardar(fig, ruta / "flujo_densidad.png")
    figuras["flujo_densidad"] = "flujo_densidad.png"
    return figuras


class VisualizacionResultados(EtapaPipeline[ResultadoAnalisis, ResultadoAnalisis]):
    def ejecutar(self, entrada, contexto):
        figuras = generar_figuras(entrada, contexto.ruta_salida / "figuras")
        escribir_informe(entrada, contexto, figuras)
        print("  Ocho familias de figuras e informe técnico generados")
        return entrada
