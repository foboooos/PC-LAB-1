"""Regenera figuras e informe del Laboratorio 2 desde los resultados guardados."""

import argparse
import json
from pathlib import Path

import pandas as pd

from models.experimento import Experimento
from models.resultado_analisis import ResultadoAnalisis
from pipeline.contexto import ContextoPipeline
from stages.visualizacion import VisualizacionResultados


def cargar_resultados(ruta):
    configuracion = json.loads((ruta / "configuracion.json").read_text(encoding="utf-8"))
    validacion = json.loads((ruta / "validacion.json").read_text(encoding="utf-8"))
    tablas = {}
    for nombre in ["estadisticas", "ocupacion", "benchmark", "parametros_modelos", "evaluacion_modelos", "resumen_experimentos", "densidad", "flujo"]:
        try:
            tablas[nombre] = pd.read_csv(ruta / f"{nombre}.csv")
        except pd.errors.EmptyDataError:
            tablas[nombre] = pd.DataFrame(columns=["experimento"])
    columnas = ["id_peaton", "tramo", "x", "y", "velocidad_m_s", "tiempo_velocidad_s", "velocidad_frame_m_s",
                "velocidad_suavizada_m_s", "velocidad_suavizada_doble_m_s", "s10_m", "par_modelo_valido", "conjunto",
                "residuo_lineal_m_s", "residuo_weidmann_m_s"]
    experimentos = []
    for nombre, config in configuracion["experimentos"].items():
        e = Experimento(nombre, fps=config["fps"], geometria=config["geometria"], particion=config["particion"],
                        modelos=config["modelos"], validacion=validacion[nombre])
        e.datos = pd.read_csv(ruta / f"{nombre}_procesados.csv.gz", usecols=columnas)
        for archivo, atributo in [("estadisticas", "estadisticas"), ("ocupacion", "ocupacion"), ("benchmark", "benchmark"),
                                  ("parametros_modelos", "parametros"), ("evaluacion_modelos", "evaluacion"),
                                  ("densidad", "serie_densidad"), ("flujo", "serie_flujo")]:
            tabla = tablas[archivo].loc[tablas[archivo].experimento.eq(nombre)].drop(columns="experimento")
            setattr(e, atributo, tabla if atributo in ["estadisticas", "ocupacion"] else tabla.to_dict("records"))
        e.resultados_colectivos = tablas["resumen_experimentos"].set_index("experimento").loc[nombre].to_dict()
        experimentos.append(e)
    opciones = configuracion["opciones"]
    opciones["ruta_entrada"] = Path(opciones["ruta_entrada"])
    opciones["ruta_salida"] = ruta
    opciones["geometria"] = Path(opciones["geometria"]) if opciones["geometria"] else None
    return ResultadoAnalisis(experimentos, {}), ContextoPipeline(**opciones)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("./results"))
    resultado, contexto = cargar_resultados(parser.parse_args().results)
    VisualizacionResultados().ejecutar(resultado, contexto)


if __name__ == "__main__":
    main()
