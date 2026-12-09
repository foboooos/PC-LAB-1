# Laboratorio 2: dinámica peatonal

Extensión del pipeline del Laboratorio 1 para procesar trayectorias con Pandas y NumPy, calcular estadísticas, estudiar espaciamiento local y ajustar modelos lineal y de Weidmann con SciPy. Una ejecución de `main.py` produce tablas, ocho familias de figuras e informe técnico en `results/`.

## Instalación

Python 3.10 o superior, con NumPy, Pandas, Matplotlib y SciPy. Desde la raíz del proyecto:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py --input .\data --output .\results
```

En Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py --input ./data --output ./results
```

Si un entorno fue copiado desde otro equipo o su Python de origen no existe, recrearlo con un intérprete disponible. No se necesita activar el entorno si se invoca directamente su ejecutable. Las figuras se generan sin interfaz gráfica.

## Datos

Archivos `data/uni_corr_500_01.txt` a `uni_corr_500_09.txt`, con cinco columnas `id frame x/m y/m z/m`. Los cálculos espaciales usan X e Y en metros; Z se valida pero no entra en distancias.

La frecuencia se obtiene del encabezado: 25 FPS en la corrida 02 y 16 FPS en las demás. La 02 corresponde a otra vista de cámara según la descripción del Laboratorio 1; no se usa como reserva independiente de otra corrida. Las corridas 08 y 09 tienen cambios de condiciones de salida; sin instantes verificados se analizan como condiciones mixtas.

Fuente: [BaSiGo, corredor unidireccional](https://ped.fz-juelich.de/da/doku.php?id=corridor5), DOI [10.34735/ped.2013.6](https://doi.org/10.34735/ped.2013.6).

## Pipeline existente ampliado

`main.py` coordina carga, preparación, análisis numérico, indicadores individuales, análisis espacial, espaciamiento, comparación, modelado, exportación y visualización. `models/` mantiene las entidades del Laboratorio 1 y `stages/` distribuye las responsabilidades nuevas. No se necesita un segundo comando. Opcionalmente, `python graficos.py --results ./results` regenera figuras e informe desde los resultados guardados, sin repetir los cálculos ni los ajustes.

| Argumento | Valor por defecto | Uso |
|---|---|---|
| `--input` | `./data` | Archivo TXT o directorio con TXT |
| `--output` | `./results` | Salida de tablas, figuras e informe |
| `--fps` | Ninguno | Respaldo si falta frecuencia en encabezado |
| `--geometria` | Ninguno | JSON de regiones rectangulares por experimento |
| `--ventana-suavizado` | `0.5` | Segundos de media móvil, convertidos a muestras |
| `--ventana-flujo` | `10` | Segundos por ventana de cruces |
| `--fraccion-ajuste` | `0.7` | Posición relativa del corte temporal |
| `--separacion` | `2` | Segundos de margen entre ajuste y evaluación |
| `--max-ajuste` | `20000` | Máximo de pares de ajuste por corrida; `0` usa todos |
| `--repeticiones` | `7` | Repeticiones del benchmark; mínimo 3 |
| `--celdas` | `30` | Celdas por eje del mapa de ocupación |

Para una corrida, conservando la misma carpeta de salida:

```powershell
python main.py --input .\data\uni_corr_500_01.txt --output .\results
```

Los archivos de los experimentos procesados se sobrescriben. Ejecutar las nueve corridas para obtener una comparación conjunta actualizada. Archivos de otras ejecuciones pueden permanecer en la carpeta; `configuracion.json` identifica los experimentos de la ejecución actual.

## Metodología

Se conserva frame cero. Se rechazan registros no finitos y claves con coordenadas conflictivas; se conserva una copia de duplicados idénticos. Identificadores y frames deben ser enteros no negativos. Los diagnósticos guardan línea y motivo. No se interpolan huecos ni se calculan segmentos a través de ellos. Las observaciones aisladas se conservan, pero no permiten indicadores de movimiento.

La rapidez de cada segmento se asocia a su tiempo medio. La aceleración tangencial usa diferencias de rapidez y de esos tiempos. Para unir rapidez con vecinos se interpola entre los dos segmentos adyacentes al frame; los extremos quedan sin estimación centrada. Suavizado y diferencias se separan por peatón y tramo continuo.

Las estadísticas principales usan segmentos válidos; se incluyen estadísticas por peatón y de las velocidades medias individuales. La varianza es muestral, `ddof=1`. El criterio IQR marca atípicos sin eliminarlos. La media móvil exige ventana completa y se compara con una ventana doble; no se usa para entrenar modelos.

El espaciamiento es la media de diez vecinos del mismo frame y de la región configurada, excluyendo identidad. Con menos de once personas dentro de la región no se calcula s10. Se usa un corredor rectangular sin periodicidad. La geometría con barreras interiores requiere adaptar el cálculo antes de interpretar los resultados.

### Geometría y flujo

El JSON opcional es un objeto cuyas claves son nombres de experimento o `default`. Cada entrada contiene `x: [mínimo, máximo]`, `y: [mínimo, máximo]` en metros y, opcionalmente, `eje: "x"` o `"y"`, `linea` y `direccion: -1` o `1`. Los límites deben provenir de información experimental verificada.

Sin configuración se utiliza el rectángulo observado, identificado como `estimacion_rectangulo_observado`. Es una aproximación; no se presenta como geometría física verificada. `configuracion.json` guarda límites, fuente, área, dirección y línea usados.

Las zonas reparten segmentos al cruzar límites. Se distingue permanencia de atravesamiento completo. El mapa espacial cuenta observaciones acumuladas. La densidad divide personas presentes en la región por su área; frames totalmente ausentes se marcan sin dato.

El flujo J cuenta el primer cruce por persona en la dirección seleccionada. Tocar la línea sin cambiar de lado no cuenta. Las ventanas incluyen ceros y la última usa duración efectiva. El resumen usa todo el período observado. El flujo específico q se obtiene como `rho*v` en el mismo frame y región: sus unidades son personas/(m s), diferentes de J en personas/s.

### Modelos y reserva

Cada corrida se ajusta por separado con `scipy.optimize.curve_fit`:

- Lineal: `v(s) = a + b*s`.
- Weidmann: `v(s) = v0*(1-exp((ell-s)/(v0*T)))`.

Las restricciones de Weidmann son `0.05 <= v0 <= 4`, `0.05 <= T <= 10` y `0 <= ell <= min(1.5, min(s_ajuste)*(1-1e-6))`. Los valores iniciales y covarianzas se guardan en configuración. No se recortan predicciones.

El ajuste usa trayectorias que terminan antes del corte y su margen; la reserva usa trayectorias que empiezan después. Se excluyen las que cruzan la frontera. Ambos modelos usan idénticos pares y partición. Si se limita el tamaño de ajuste, se eligen índices equiespaciados del bloque de entrenamiento; la evaluación usa todos los pares reservados.

Se exportan MSE, RMSE, R² cuando existe variabilidad, predicciones y residuos. También se compara el error con una referencia constante igual a la rapidez media de las filas usadas para ajustar; `skill_vs_baseline` positivo indica que el modelo supera esa referencia en el conjunto correspondiente. Los errores estándar provienen de la covarianza. Los IC95 aproximados se marcan como no utilizables con covarianza deficiente, parámetros en límites o avisos de ajuste. La dependencia temporal limita su interpretación incluso si son numéricamente calculables. Si no hay datos suficientes no se fabrica un ajuste ni una evaluación.

El benchmark compara distancia total con bucle, NumPy y NumPy incluyendo conversión, sobre la trayectoria más larga de cada corrida. Registra todas las repeticiones, mediana, IQR y error numérico. No representa el tiempo total del pipeline.

## Resultados en `results/`

| Archivo | Contenido |
|---|---|
| `*_procesados.csv.gz` | CSV comprimidos: datos limpios, segmentos, aceleración, suavizado, atípicos, s10, partición, predicciones y residuos |
| `validacion.json` | Descartes, huecos, trayectorias insuficientes y criterios usados |
| `individuales.csv` | Indicadores individuales del Laboratorio 1 ampliados |
| `resumen_experimentos.csv` | Comparación de indicadores, espaciamiento y flujo específico |
| `estadisticas.csv` | Media, mediana, extremos, varianza, DE, cuartiles, IQR, P10 y P90 |
| `zonas.csv` | Velocidad, permanencia y pasos completos por zona |
| `ocupacion.csv` | Cuadrícula y observaciones acumuladas |
| `densidad.csv`, `flujo.csv` | Series de densidad, rapidez, q y conteos de cruce |
| `benchmark.csv` | Tiempos repetidos y consistencia numérica |
| `parametros_modelos.csv` | Parámetros, errores estándar e IC95 cuando corresponden |
| `evaluacion_modelos.csv` | Métricas de ajuste y reserva, incluida la referencia media del bloque usado para ajustar |
| `comparacion.json` | Correlaciones entre promedios de corridas |
| `configuracion.json` | Argumentos, entorno, geometría, particiones, ajustes y fallos |
| `figuras/corrida_NN/` | Seis gráficos individuales por experimento: trayectorias, histograma, señal temporal, ocupación, ajustes y residuos |
| `figuras/` | Gráficos comparativos entre corridas: cajas, densidad y flujo |
| `informe_lab2.pdf`, `informe_lab2.txt` | Metodología, resultados, comparación, limitaciones y referencias de la ejecución |
| `informe_lab2_formato_lab1.pdf` | Informe académico con la estructura y presentación del Laboratorio 1 |

Las predicciones y residuos están en los CSV procesados, unidos por peatón y frame. Se usa gzip por su volumen; Pandas los abre directamente con `pd.read_csv(ruta)`. Los datos ausentes se representan vacíos en CSV y como `null` en JSON. Los gráficos muestran una muestra determinista de hasta 5.000 puntos por conjunto; el muestreo visual no cambia métricas ni ajuste.

## Verificación

```powershell
python -m unittest discover -s tests -v
```

Las pruebas incluyen fórmulas conocidas, huecos, atípicos, vecinos coincidentes, separación sin identidades compartidas, recuperación de parámetros sintéticos, densidad regional, cruces, zonas y ejecución completa con ocho familias de figuras e informe.

En la ejecución previa a los cambios recientes, 18 pruebas pasaron; las nueve corridas procesaron 2.648.951 observaciones, produjeron 18 ajustes, 361.727 pares reservados y 56 figuras. Esa verificación no incluye el nuevo filtro espacial de vecinos ni las métricas contra la referencia del bloque de ajuste.

En 17 de las 18 evaluaciones reservadas el R² es negativo. Los ajustes se completaron, pero su capacidad predictiva en esa reserva es limitada; las métricas y el informe conservan ese resultado.

El informe generado requiere revisión científica del equipo: verificar geometría, condiciones de salida y alcance de conclusiones. No constituye evidencia de ejecución en el servidor Linux; esa comprobación sigue pendiente.

Referencias de implementación: [SciPy curve_fit](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.curve_fit.html) y [cKDTree.query](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.cKDTree.query.html). El enunciado del Laboratorio 2 define los modelos y criterios solicitados. La correspondencia por requisito está en [README_Lab2_avance.md](README_Lab2_avance.md).
