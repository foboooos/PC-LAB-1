import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from main import main
from models.experimento import Experimento
from models.observacion import Observacion
from models.resultado_analisis import ResultadoAnalisis
from models.trayectoria import Trayectoria
from pipeline.contexto import ContextoPipeline
from stages.carga import CargaExperimentos
from stages.preparacion import PreparacionTrayectorias
from stages.numerico import AnalisisNumerico, aceleracion_tangencial, descriptivos, segmentos_numpy
from stages.espacial import AnalisisEspacial, configurar_geometria, fracciones_rectangulo
from stages.espaciamiento import diez_vecinos
from stages.modelado import ModeladoMatematico, ajustar_modelo, lineal, metricas, separar_bloques, weidmann


class Laboratorio2Tests(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.ruta = Path(self.temporal.name)
        self.contexto = ContextoPipeline(self.ruta / "datos.txt", self.ruta / "results", repeticiones=3)

    def experimento(self, filas, fps=1):
        self.contexto.ruta_entrada.write_text(f"# framerate: {fps} fps\n" + "\n".join(" ".join(map(str, r)) for r in filas), encoding="utf-8")
        lista = CargaExperimentos().ejecutar(None, self.contexto)
        PreparacionTrayectorias().ejecutar(lista, self.contexto)
        AnalisisNumerico().ejecutar(lista, self.contexto)
        return lista[0]

    def test_numpy_intervalos_desiguales_y_aceleracion(self):
        distancia, dt, rapidez = segmentos_numpy([[0, 0], [1, 0], [7, 0]], [0, 1, 3], 1)
        np.testing.assert_allclose(distancia, [1, 6])
        np.testing.assert_allclose(dt, [1, 2])
        np.testing.assert_allclose(rapidez, [1, 3])
        np.testing.assert_allclose(aceleracion_tangencial(rapidez, [.5, 2]), [4 / 3])
        with self.assertRaises(ValueError):
            segmentos_numpy([[0, 0], [1, 0]], [1, 1], 1)

    def test_huecos_suavizado_y_aceleracion_no_mezclan(self):
        self.contexto.ventana_suavizado_s = 2
        e = self.experimento([[1, 0, 0, 0, 0], [1, 1, 1, 0, 0], [1, 2, 3, 0, 0],
                              [1, 5, 100, 0, 0], [1, 6, 101, 0, 0], [1, 7, 102, 0, 0],
                              [2, 0, 0, 2, 0], [2, 1, 10, 2, 0], [2, 2, 20, 2, 0]])
        d = e.datos
        self.assertTrue(np.isnan(d.loc[2, "velocidad_m_s"]))
        self.assertTrue(np.isnan(d.loc[3, "aceleracion_m_s2"]))
        self.assertTrue(np.isnan(d.loc[3, "velocidad_suavizada_m_s"]))
        self.assertAlmostEqual(d.loc[1, "velocidad_suavizada_m_s"], 1.5)
        self.assertAlmostEqual(d.loc[1, "aceleracion_m_s2"], 1)
        self.assertAlmostEqual(d.loc[1, "velocidad_frame_m_s"], 1.5)
        self.assertAlmostEqual(e.trayectorias[0].calcular_distancia_total(), 5)

    def test_estadistica_y_atipicos_conservados(self):
        r = descriptivos([0, 1, 2, 3, 4])
        self.assertEqual(r["mediana_m_s"], 2)
        self.assertEqual(r["varianza_m2_s2"], 2.5)
        self.assertEqual(r["iqr_m_s"], 2)
        filas = [[1, i, float(i if i < 9 else 100), 0, 0] for i in range(10)]
        e = self.experimento(filas)
        self.assertEqual(len(e.datos), 10)
        self.assertEqual(e.validacion["atipicos_iqr"], 1)

    def test_diez_vecinos_excluye_identidad_incluso_coincidencias(self):
        x = np.column_stack([np.arange(12), np.zeros(12)])
        self.assertAlmostEqual(diez_vecinos(x)[0], 5.5)
        x[1] = x[0]
        esperados = np.array([np.mean(np.sort(np.linalg.norm(x - p, axis=1))[1:11]) for p in x])
        np.testing.assert_allclose(diez_vecinos(x), esperados)
        self.assertTrue(np.isnan(diez_vecinos(x[:10])).all())

    def test_bloques_sin_peatones_ni_tiempos_compartidos(self):
        d = pd.DataFrame({"id_peaton": [1, 1, 2, 2, 3, 3], "tiempo_s": [0, 2, 3, 7, 8, 10]})
        etiquetas, _ = separar_bloques(d, .5, 2)
        self.assertEqual(etiquetas.tolist(), ["ajuste", "ajuste", "excluido_frontera", "excluido_frontera", "evaluacion", "evaluacion"])

    def test_modelos_recuperan_parametros_y_residuos(self):
        s = np.linspace(.5, 3, 100)
        for nombre, funcion, esperado in [("lineal", lineal, [.2, .5]), ("weidmann", weidmann, [1.4, .9, .3])]:
            _, parametros, incertidumbre, _ = ajustar_modelo(nombre, s, funcion(s, *esperado))
            np.testing.assert_allclose(parametros, esperado, atol=1e-5)
            self.assertEqual(len(incertidumbre), len(esperado))
        self.assertTrue(np.isnan(metricas([1, 1], [1, 1])["r2"]))
        self.assertAlmostEqual(metricas([1, 3], [2, 2])["rmse"], 1)
        with self.assertRaises(ValueError):
            ajustar_modelo("lineal", [1] * 10, [1] * 10)

    def test_reparto_segmentos_y_zonas_sin_muestras(self):
        a, b = np.array([[0., 1.]]), np.array([[10., 1.]])
        t0, t1 = fracciones_rectangulo(a, b, [[2, 4], [0, 2]])
        np.testing.assert_allclose([t0[0], t1[0]], [.2, .4])
        e = self.experimento([[1, 0, 0, 1, 0], [1, 1, 10, 1, 0]])
        configurar_geometria(e, {"x": [0, 10], "y": [0, 2]})
        zonas = AnalisisEspacial()._analizar_zonas(e)
        for z in zonas.values():
            self.assertAlmostEqual(z["tiempo_medio_paso_s"], .2)
            self.assertEqual(z["n_peatones"], 1)
            self.assertAlmostEqual(z["velocidad_media_m_s"], 10)

    def test_modelos_sin_pares_se_declaran_no_estimables(self):
        e = Experimento("insuficiente", datos=pd.DataFrame({"id_peaton": [1, 1], "tiempo_s": [0, 1],
                           "par_modelo_valido": [False, False], "s10_m": [np.nan, np.nan], "velocidad_frame_m_s": [np.nan, np.nan]}))
        ModeladoMatematico().ejecutar(ResultadoAnalisis([e], {}), self.contexto)
        self.assertEqual([m["estado"] for m in e.modelos], ["no_estimable", "no_estimable"])
        self.assertTrue(all(m["n"] == 0 for m in e.evaluacion))

    def test_flujo_un_cruce_ventana_parcial_y_contacto(self):
        e = self.experimento([[1, 0, -1, 1, 0], [1, 1, 1, 1, 0], [1, 2, 2, 1, 0],
                              [2, 0, -1, 1, 0], [2, 1, 0, 1, 0], [2, 2, -1, 1, 0]])
        configurar_geometria(e, {"x": [-2, 3], "y": [0, 2], "linea": 0, "direccion": 1})
        r = AnalisisEspacial()._calcular_flujo(e, 1.5)
        self.assertEqual(r["n_cruces"], 1)
        self.assertEqual(r["flujo_p_s"], .5)
        self.assertEqual(len(e.serie_flujo), 2)
        self.assertEqual(e.serie_flujo[1]["n_cruces"], 0)
        self.assertEqual(e.serie_flujo[1]["duracion_s"], .5)

    def test_densidad_region_no_confundir_frame_ausente(self):
        e = self.experimento([[1, 0, 1, 1, 0], [1, 1, 2, 1, 0], [1, 3, 8, 1, 0], [1, 4, 9, 1, 0]])
        configurar_geometria(e, {"x": [0, 4], "y": [0, 2]})
        e.datos["en_region"] = e.datos.x.between(0, 4)
        AnalisisEspacial()._calcular_densidad(e)
        self.assertEqual(e.serie_densidad[0]["densidad_p_m2"], .125)
        self.assertTrue(np.isnan(e.serie_densidad[2]["densidad_p_m2"]))
        self.assertEqual(e.serie_densidad[3]["densidad_p_m2"], 0)

    def test_pipeline_completo_tablas_ocho_figuras_e_informe(self):
        filas = []
        for bloque, inicio in enumerate([0, 50]):
            for id_local in range(12):
                for frame in range(inicio, inicio + 20):
                    x = (frame - inicio) * (.1 + id_local * .003)
                    filas.append([1 + id_local + bloque * 12, frame, x, id_local * .4, 0])
        self.contexto.ruta_entrada.write_text("# framerate: 10 fps\n" + "\n".join(" ".join(map(str, r)) for r in filas))
        codigo = main(["--input", str(self.contexto.ruta_entrada), "--output", str(self.contexto.ruta_salida),
                       "--fraccion-ajuste", ".5", "--separacion", ".2", "--repeticiones", "3"])
        self.assertEqual(codigo, 0)
        salida = self.contexto.ruta_salida
        self.assertEqual(len(list((salida / "figuras").glob("*.png"))), 2)
        self.assertEqual(len(list((salida / "figuras" / "corrida_01").glob("*.png"))), 6)
        for archivo in ["estadisticas.csv", "ocupacion.csv", "benchmark.csv", "parametros_modelos.csv", "evaluacion_modelos.csv", "configuracion.json", "informe_lab2.pdf"]:
            self.assertGreater((salida / archivo).stat().st_size, 0)
        metricas_csv = pd.read_csv(salida / "evaluacion_modelos.csv")
        self.assertEqual(set(metricas_csv.modelo), {"lineal", "weidmann"})
        self.assertTrue(metricas_csv.n.gt(0).all())
        config = json.loads((salida / "configuracion.json").read_text(encoding="utf-8"))
        self.assertGreater(config["experimentos"]["datos"]["particion"]["pares_evaluacion"], 0)
        from graficos import cargar_resultados
        from stages.informe import escribir_informe
        recuperado, contexto = cargar_resultados(salida)
        self.assertEqual(len(recuperado.experimentos[0].datos), len(filas))
        escribir_informe(recuperado, contexto, {"cajas": "cajas_experimentos.png"})


if __name__ == "__main__":
    unittest.main()
