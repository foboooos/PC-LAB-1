# Laboratorio 2: implementación por requisito

| Sección del enunciado | Implementación | Evidencia generada |
|---|---|---|
| 4.1 Continuidad | `main.py`, modelos y etapas originales ampliados | CLI original conservada |
| 4.2 Validación | `carga.py`, `preparacion.py` | `validacion.json`, línea de origen y huecos en procesados |
| 5.1 Pandas | Carga, máscaras, ordenamiento, groupby, agregación y exportación | DataFrames por experimento |
| 5.2 NumPy | `numerico.py`, `trayectoria.py` | Distancias, tiempos, rapidez y aceleración tangencial |
| 5.3 Comparación | `medir_benchmark` | `benchmark.csv`, repeticiones, mediana, IQR y errores |
| 5.4 Estadística | `descriptivos`, `colectivo.py` | `estadisticas.csv`, tres unidades de análisis |
| 5.5 Atípicos | Límites de 1,5 IQR sin borrado automático | `atipico_iqr`, límites y cantidades |
| 5.6 Suavizado | Media móvil de k y 2k por tramo | Dos señales y gráfico temporal |
| 6 Visualización | `visualizacion.py` integrado al pipeline | Gráficos individuales en `results/figuras/corrida_NN/`; comparaciones en `results/figuras/` |
| 6.1 Ocupación | `np.histogram2d` en `espacial.py` | `ocupacion.csv` y mapa de conteos |
| 7.1 Vecinos | `espaciamiento.py`, `cKDTree` por frame | s10, número de vecinos y pares válidos |
| 7.2 Lineal | `modelado.py`, `curve_fit` | a, b, predicciones y errores |
| 7.3 Weidmann | `modelado.py`, `curve_fit` con límites | v0, T, ell y diagnóstico |
| 7.4 Métricas | MSE, RMSE y R² condicional | `evaluacion_modelos.csv` |
| 7.5 Residuos | Observado menos predicción | Columnas de procesados, gráficos y diagnóstico en informe |
| 7.6 Incertidumbre | Covarianza, SE e IC95 condicional | `parametros_modelos.csv`, covarianzas en configuración |
| 7.7 Reserva | Bloques temporales con trayectorias completas | Etiqueta de conjunto y partición documentada |
| 8 Densidad y flujo | Región, zonas interpoladas, ventanas completas y q=rho*v | `zonas.csv`, `densidad.csv`, `flujo.csv` |
| 9 Comparación | Estadísticas, series y modelos por experimento | Resumen, figuras e informe |
| 10 Arquitectura y CLI | Etapas separadas sobre el coordinador original | `main.py --help`, dependencias declaradas |
| 11 Exportación | `exportacion.py` | Tablas, configuración y diagnóstico |
| 12-13 Informe | `informe.py` | PDF y TXT con metodología, resultados y limitaciones |
| 14-17 Entrega | Documentación e informe generados | Falta revisión del equipo, publicación y prueba en servidor |

## Decisiones que deben acompañar la interpretación

- Los registros en frame cero se conservan. En los nueve archivos originales hay ocho observaciones aisladas recuperadas; no alcanzan para calcular movimiento de esos peatones.
- Los intervalos con frames faltantes no se conectan. Suavizado, aceleración y cruces no atraviesan huecos.
- Las rapideces de segmento se ubican en tiempos medios; la usada con s10 se interpola al frame entre segmentos adyacentes. No se usan velocidades suavizadas para ajustar.
- El mismo conjunto válido se usa para ambos modelos. Atípicos permanecen en los datos.
- Cada corrida tiene su propio ajuste y reserva temporal. No se mezcla otra vista de cámara como validación independiente.
- La frontera elimina peatones que la atraviesan. Esto evita solapamiento y puede reducir o sesgar la reserva; sus tamaños se exportan.
- Las condiciones de salida de 08 y 09 son mixtas. Sin tiempos verificados no se inventan subexperimentos.
- Geometría explícita disponible mediante `--geometria`. Sin dimensiones verificadas se conserva una estimación marcada como tal; no hay certificación del área física.
- El espaciamiento supone corredor rectangular sin barreras interiores ni periodicidad. Una geometría diferente requiere revisar este supuesto.
- El flujo usa primer cruce por peatón en una dirección. Permanencia y atravesamiento completo se distinguen.
- Los IC95 son aproximados y no corrigen dependencia temporal. Parámetros en límites o covarianzas deficientes se señalan.
- El informe automatizado presenta resultados de la ejecución; el equipo debe revisar sus conclusiones y condiciones experimentales.

## Uso

```powershell
python -m unittest discover -s tests -v
python main.py --input .\data --output .\results
```

`main.py` genera las tablas, gráficos e informe. No se necesita un segundo flujo ni carpetas de salida alternativas. `README.md` documenta todos los parámetros y las salidas.
