import json
import tempfile
import unittest
import pandas as pd
from pathlib import Path

from models.resultado_analisis import ResultadoAnalisis
from pipeline.contexto import ContextoPipeline
from stages.carga import CargaExperimentos
from stages.exportacion import ExportacionResultados
from stages.preparacion import PreparacionTrayectorias


class CargaPreparacionTests(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.ruta = Path(self.temporal.name)
        self.contexto = ContextoPipeline(self.ruta / "datos.txt", self.ruta / "salida")

    def cargar(self, texto, preparar=True):
        self.contexto.ruta_entrada.write_text(texto, encoding="utf-8")
        experimentos = CargaExperimentos().ejecutar(None, self.contexto)
        if preparar:
            PreparacionTrayectorias().ejecutar(experimentos, self.contexto)
        return experimentos[0]

    def test_frame_cero_orden_tiempo_y_compatibilidad(self):
        e = self.cargar("# framerate: 16 fps\n1 1 1 1 0\n1 0 0 0 0\n")
        self.assertEqual(e.datos.frame.tolist(), [0, 1])
        self.assertEqual([o.frame for o in e.trayectorias[0].observaciones], [0, 1])
        self.assertEqual(e.datos.tiempo_s.tolist(), [0, 1 / 16])
        self.assertEqual(e.validacion["retrocesos_orden_original"], 1)
        self.assertEqual(e.validacion["filas_rechazadas"], 0)

    def test_rechazos_y_duplicados_sin_elegir_coordenadas_conflictivas(self):
        e = self.cargar(
            "# framerate: 16 fps\n"
            "1 0 0 0 0\n1 0 0 0 0\n1 1 1 0 0\n1 1 9 0 0\n1 2 2 1 0\n"
            "1 3 error 1 0\n1 4 nan 1 0\n1 -1 0 0 0\n1 5 0 0 inf\n"
            "1 6 0 0\n1 7 0 0 0 extra\n1 1.5 0 0 0\n"
        )
        self.assertEqual(e.datos.frame.tolist(), [0, 2])
        motivos = [r["motivo"] for r in e.validacion["rechazos"]]
        self.assertEqual(motivos.count("duplicado_conflictivo"), 2)
        self.assertEqual(motivos.count("duplicado_identico"), 1)
        self.assertEqual(motivos.count("cantidad_campos"), 2)
        self.assertEqual(motivos.count("valor_invalido"), 5)
        self.assertEqual(e.validacion["filas_entrada"], 12)
        self.assertEqual(e.validacion["filas_validas"] + e.validacion["filas_rechazadas"], 12)
        self.assertEqual(e.validacion["frames_faltantes"], 1)

    def test_huecos_no_cruzan_peatones_y_no_se_interpolan(self):
        e = self.cargar("# framerate: 16 fps\n1 0 0 0 0\n1 3 3 1 0\n2 0 0 0 0\n")
        self.assertEqual(e.validacion["intervalos_con_huecos"], 1)
        self.assertEqual(e.validacion["frames_faltantes"], 2)
        self.assertEqual(e.validacion["trayectorias_insuficientes"], 1)
        self.assertEqual(len(e.datos), 3)

    def test_fps_respaldo_y_prioridad_encabezado(self):
        self.contexto.fps = 8
        self.assertEqual(self.cargar("1 0 0 0 0\n1 1 1 1 0\n").fps, 8)
        self.assertEqual(self.cargar("# framerate: 25 fps\n1 0 0 0 0\n1 1 1 1 0\n").fps, 25)

    def test_fps_invalido_o_ausente(self):
        for cabecera in ["", "# framerate: 0 fps\n", "# framerate: -1 fps\n", "# framerate: nan fps\n", "# framerate: inf fps\n", "# framerate: error\n"]:
            with self.subTest(cabecera=cabecera), self.assertRaises(ValueError):
                self.cargar(cabecera + "1 0 0 0 0\n1 1 1 1 0\n")

    def test_entradas_vacias_y_trayectorias_insuficientes(self):
        for texto in ["", "# framerate: 16 fps\n", "# framerate: 16 fps\n1 0 0 0 0\n", "# framerate: 16 fps\n1 0 nan 0 0\n"]:
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                self.cargar(texto)
        self.contexto.ruta_entrada = self.ruta / "vacia"
        self.contexto.ruta_entrada.mkdir()
        with self.assertRaises(ValueError):
            CargaExperimentos().ejecutar(None, self.contexto)

    def test_exporta_datos_y_diagnostico(self):
        e = self.cargar("# framerate: 16 fps\n1 0 0 0 0\n1 1 1 1 0\n")
        ExportacionResultados().ejecutar(ResultadoAnalisis([e], {}), self.contexto)
        diagnostico = json.loads((self.contexto.ruta_salida / "validacion.json").read_text(encoding="utf-8"))
        self.assertEqual(diagnostico["datos"]["filas_validas"], 2)
        self.assertIn("salto_frames", pd.read_csv(self.contexto.ruta_salida / "datos_procesados.csv.gz").columns)


if __name__ == "__main__":
    unittest.main()
