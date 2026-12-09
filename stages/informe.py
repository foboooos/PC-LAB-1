import textwrap

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
import pandas as pd


def numero(valor):
    return f"{valor:.4g}" if np.isfinite(valor) else "no estimable"


def escribir_informe(resultado, contexto, figuras):
    exps = resultado.experimentos
    texto = [
        "Laboratorio 2: análisis numérico y modelado de dinámica peatonal",
        "Informe reproducible generado a partir de esta ejecución. La geometría configurada y las condiciones experimentales requieren revisión del equipo.",
        "1. Introducción",
        "Se estudian las relaciones observadas entre rapidez, espacio local, densidad y flujo. Se comparan distribuciones por experimento y modelos lineal y de Weidmann, incluyendo datos reservados. Los resultados describen asociaciones; no establecen causalidad.",
        "2. Datos y metodología",
        f"Se procesaron {len(exps)} experimentos y {sum(len(e.datos) for e in exps):,} observaciones. X e Y están en metros; los FPS se leen de cada encabezado. Z se valida pero no entra en distancias.",
        "La carga y agrupación usan Pandas; las diferencias espaciales, rapidez y aceleración usan NumPy. Se conserva frame cero. Duplicados idénticos se reducen a una fila; las claves conflictivas se excluyen completas. Los descartes se registran con línea y motivo en validacion.json.",
        "No se conectan frames faltantes. Las trayectorias se dividen en tramos continuos. Las observaciones aisladas se conservan, pero no tienen indicadores de movimiento. La aceleración es tangencial: diferencia de rapideces entre tiempos medios de segmentos; no es la aceleración vectorial completa.",
        "La rapidez por segmento se ubica en el tiempo medio del intervalo. Para emparejarla con vecinos, se interpola entre las rapideces de los dos segmentos adyacentes al frame. Los extremos sin dos estimaciones no participan en el ajuste.",
        "Densidad: personas en la región divididas por su área. Las zonas reparten segmentos mediante interpolación lineal. Tiempo de atravesamiento usa visitas completas entre límites opuestos; permanencia incluye visitas parciales. No se atribuye velocidad cero a zonas sin datos.",
    ]
    for e in exps:
        texto.append(f"{e.nombre}: FPS={e.fps:g}, área={e.geometria['area_m2']:.3f} m² ({e.geometria['fuente']}), rechazadas={e.validacion['filas_rechazadas']}, huecos={e.validacion['intervalos_con_huecos']}, trayectorias insuficientes={e.validacion['trayectorias_insuficientes']}.")
    texto += [
        "3. Estadística y visualización",
        "La unidad principal es el segmento válido: trayectorias largas aportan más muestras. Se exportan también estadísticos por peatón y estadísticas de sus velocidades medias; estas distribuciones tienen ponderaciones diferentes. Varianza y desviación son muestrales (ddof=1). Una muestra no permite estimarlas.",
        "Los atípicos se marcan con Q1 - 1,5 IQR y Q3 + 1,5 IQR, sin eliminación automática. Una marca identifica un candidato a revisar, no un error demostrado. Las figuras distinguen ocupación acumulada (conteos de observaciones por celda) de densidad instantánea.",
    ]
    for e in exps:
        r = e.estadisticas.loc[e.estadisticas.unidad.eq("segmento")].iloc[0]
        texto.append(f"{e.nombre}: media={numero(r.media_m_s)}, mediana={numero(r.mediana_m_s)}, DE={numero(r.desviacion_m_s)}, P10={numero(r.p10_m_s)}, P90={numero(r.p90_m_s)} m/s; atípicos={e.validacion['atipicos_iqr']}.")
    texto += [
        f"Media móvil causal por tramo: ventana solicitada {contexto.ventana_suavizado_s:g} s, redondeada por FPS. Se comparan k y 2k muestras. Se requieren ventanas completas: sus bordes iniciales quedan ausentes. Una ventana mayor reduce variación rápida, pero pierde detalle y añade retardo. No se usa el suavizado para entrenar.",
        "Benchmark: distancia con bucle original, NumPy sobre arreglos preparados y NumPy incluyendo conversión. Se usa la trayectoria más larga de cada corrida, calentamiento, repeticiones y mediana. La diferencia absoluta se comprueba con tolerancias 1e-10. Estas mediciones no representan el tiempo total del pipeline.",
    ]
    for e in exps:
        b = pd.DataFrame(e.benchmark).groupby("implementacion").first()
        texto.append(f"{e.nombre}: n={int(b.n_observaciones.iloc[0])}, mediana bucle={b.loc['bucle','mediana_s']:.3g} s; NumPy={b.loc['numpy','mediana_s']:.3g} s; con conversión={b.loc['numpy_con_conversion','mediana_s']:.3g} s.")
    texto += [
        "4. Modelado matemático",
        "s10 es la distancia media a exactamente diez vecinos del mismo frame; se excluye al propio peatón por índice. Con menos de once peatones no se calcula. Se usa distancia euclídea en el corredor rectangular, sin periodicidad ni uniones entre extremos. Si existe una barrera interior, este supuesto debe reemplazarse antes de interpretar vecinos.",
        "Modelos: v(s)=a+b*s y v(s)=v0*(1-exp((ell-s)/(v0*T))). El intercepto lineal es la extrapolación a s=0; la pendiente mide cambio de rapidez por espaciamiento. El lineal puede predecir valores negativos o crecer sin límite. Weidmann tiende a v0 cuando s aumenta; T es tiempo característico y ell tamaño característico.",
        "Ambos modelos se estiman con scipy.optimize.curve_fit, por experimento y sobre las mismas muestras. Weidmann restringe v0 a [0,05;4] m/s, T a [0,05;10] s y ell a [0;min(1,5,min(s_ajuste)*(1-1e-6))] m. Estas restricciones operativas evitan parámetros inválidos; no sustituyen una calibración física. No se recortan predicciones.",
        f"Separación temporal: corte a fracción {contexto.fraccion_ajuste:g}, margen total {contexto.separacion_s:g} s. Ajuste usa peatones cuya trayectoria termina antes del margen; evaluación usa peatones que empiezan después. Se excluyen trayectorias que cruzan la frontera. No hay identidades ni frames compartidos. Se ajusta cada corrida por separado: otra vista de cámara no se trata como experimento independiente de validación.",
        f"Máximo de ajuste por corrida: {contexto.max_ajuste or 'todos'}. Si se limita, se eligen índices equiespaciados únicamente del bloque de ajuste. MSE y RMSE se calculan sobre todos los pares de cada bloque, incluido el reservado; los atípicos siguen presentes. R² queda ausente con respuesta prácticamente constante.",
        "Errores estándar: raíz de diagonal de covarianza; IC aproximados: estimación ± 1,96 SE. No se informa IC utilizable si la covarianza es no finita o mal condicionada, hay avisos o parámetros en límites. Incluso con IC numéricamente válido, dependencia temporal y supuestos de errores limitan su cobertura real.",
    ]
    for e in exps:
        texto.append(f"{e.nombre}: {e.particion['pares_usados_ajuste']} pares usados para ajustar; {e.particion['pares_evaluacion']} reservados.")
        for modelo in e.modelos:
            nombre = modelo["modelo"]
            if modelo["estado"] != "ajustado":
                texto.append(f"  {nombre}: no estimable, {modelo['motivo']}")
                continue
            for p in [p for p in e.parametros if p["modelo"] == nombre]:
                ic = f"[{numero(p['ic95_inferior'])}, {numero(p['ic95_superior'])}]" if p["ic95_utilizable"] else "no utilizable"
                texto.append(f"  {nombre}.{p['parametro']}={numero(p['estimacion'])}, SE={numero(p['error_estandar'])}, IC95={ic}; en límite={p['en_limite']}.")
            for m in [m for m in e.evaluacion if m["modelo"] == nombre]:
                texto.append(f"  {nombre}, {m['conjunto']}: n={m['n']}, MSE={numero(m['mse'])} (m/s)², RMSE={numero(m['rmse'])} m/s, R²={numero(m['r2'])}.")
            r = e.datos.loc[e.datos.conjunto.eq("evaluacion") & e.datos[f"residuo_{nombre}_m_s"].notna()]
            if len(r):
                errores = r[f"residuo_{nombre}_m_s"]
                correlacion = errores.corr(r.s10_m) if errores.std() > 0 and r.s10_m.std() > 0 else np.nan
                mediana = r.s10_m.median()
                abajo = errores.loc[r.s10_m <= mediana].std()
                arriba = errores.loc[r.s10_m > mediana].std()
                texto.append(f"  Residuos reservados {nombre}: media={numero(errores.mean())} m/s, DE={numero(errores.std())}, correlación con s10={numero(correlacion)}; DE bajo/sobre mediana de s10={numero(abajo)}/{numero(arriba)}. Diferencias de dispersión o tendencias sugieren límites del modelo; no son pruebas formales.")
        evaluables = [m for m in e.evaluacion if m["conjunto"] == "evaluacion" and m["n"] and np.isfinite(m["rmse"])]
        if len(evaluables) == 2:
            mejor = min(evaluables, key=lambda m: m["rmse"])
            texto.append(f"Menor RMSE reservado en {e.nombre}: {mejor['modelo']}. Esto compara predicción local; revisar residuos, límites e incertidumbre antes de preferir su interpretación física.")
    texto += [
        "5. Flujo y comparación de experimentos",
        "J cuenta el primer cruce de cada peatón en la dirección configurada, dentro del ancho de la región. Un contacto sin cambio de lado no cuenta. Si permanece sobre la línea, el evento se ubica al abandonar la línea hacia el lado opuesto. No se cuentan cruces a través de huecos.",
        "J=N/duración usa todo el intervalo observado. Se incluyen ventanas sin cruces y se divide la última por su duración efectiva. Un frame totalmente ausente no se interpreta como ocupación cero. La ausencia de detecciones sigue siendo una limitación de los conteos.",
        "q=rho*v usa rapidez centrada y densidad del mismo frame y región. J se expresa en personas/s y q en personas/(m s); no son intercambiables. Dividir J por un ancho permite comparar unidades, pero no garantiza igualdad entre mediciones con soportes diferentes.",
    ]
    for e in exps:
        r = e.resultados_colectivos
        texto.append(f"{e.nombre}: densidad media={numero(r['densidad_media_p_m2'])} personas/m²; J={numero(r['flujo_p_s'])} personas/s; q medio={numero(r['flujo_especifico_medio_p_m_s'])} personas/(m s); s10 medio={numero(r['espaciamiento_medio_m'])} m.")
    texto += [
        "6. Discusión y conclusiones",
        "Las tablas y figuras permiten comparar tendencia central, dispersión, ocupación, variación temporal y capacidad predictiva reservada. Ningún resultado por sí solo demuestra que densidad o espaciamiento causen cambios de rapidez. La selección de trayectorias completas puede alterar la población evaluada y reducir mucho la reserva en corridas con permanencias largas.",
        "Las corridas 08 y 09 tienen cambios de condiciones de salida descritos en el proyecto original. Un ajuste único por corrida mezcla esas condiciones. Sin marcas temporales verificadas no se inventan períodos estables. Las regiones de ocupación más alta pueden indicar permanencia o mayor número de registros; no equivalen automáticamente a mayor densidad instantánea.",
        "Si la geometría figura como estimacion_rectangulo_observado, áreas, zonas, densidad y línea de cruce son aproximaciones. Las dimensiones físicas y eventuales barreras deben verificarse antes de entregar conclusiones geométricas. Las observaciones aisladas y los descartes están disponibles para revisión.",
        "La ejecución reproducible automatiza cálculos y produce evidencia para el informe. El equipo debe revisar la interpretación de las condiciones experimentales y complementar preguntas de investigación propias. La ejecución en el servidor Linux debe verificarse por separado.",
        "7. Referencias",
        "Enunciado Laboratorio 2, Análisis Numérico y Modelado de Dinámica Peatonal, Programación Científica, UCN, 10 de noviembre de 2026. Fuente de los requisitos y de la expresión de Weidmann utilizada.",
        "Datos BaSiGo: https://ped.fz-juelich.de/da/doku.php?id=corridor5 ; DOI 10.34735/ped.2013.6.",
        "SciPy curve_fit: https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.curve_fit.html",
        "SciPy cKDTree: https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.cKDTree.html",
        "NumPy: https://numpy.org/doc/ ; Pandas: https://pandas.pydata.org/docs/ ; Matplotlib: https://matplotlib.org/stable/",
    ]
    reservados = [m for e in exps for m in e.evaluacion if m["conjunto"] == "evaluacion" and np.isfinite(m["r2"])]
    negativos = sum(m["r2"] < 0 for m in reservados)
    conclusion = (f"En {negativos} de {len(reservados)} evaluaciones con R² estimable, R² es negativo: el error cuadrático supera al de predecir la media del propio conjunto reservado. Esto señala capacidad predictiva limitada bajo esta separación temporal; ganar en RMSE frente al otro modelo no implica un buen ajuste absoluto. No se modifica la reserva para mejorar estas cifras.")
    texto.insert(texto.index("6. Discusión y conclusiones") + 1, conclusion)
    maximo = max(e.datos.velocidad_m_s.max() for e in exps)
    texto.insert(texto.index("3. Estadística y visualización") + 1,
                 f"La rapidez máxima de segmento observada es {maximo:.4g} m/s. Los extremos requieren revisar posibles errores de seguimiento o movimientos excepcionales. No se eliminan sin evidencia. Se muestran histogramas de rango completo y detalle hasta P99,5, y escalas symlog rotuladas cuando corresponde, para que los extremos no oculten la distribución principal.")
    salida = contexto.ruta_salida
    (salida / "informe_lab2.txt").write_text("\n\n".join(texto), encoding="utf-8")
    lineas = []
    for parrafo in texto:
        lineas.extend(textwrap.wrap(parrafo, width=100))
        lineas.append("")
    with PdfPages(salida / "informe_lab2.pdf") as pdf:
        for inicio in range(0, len(lineas), 55):
            fig = plt.figure(figsize=(8.27, 11.69))
            fig.text(.07, .95, "Laboratorio 2 | Resultados reproducibles", fontsize=12, va="top")
            fig.text(.07, .91, "\n".join(lineas[inicio:inicio + 55]), fontsize=8.6, family="DejaVu Sans Mono", va="top", linespacing=1.5)
            fig.text(.9, .04, str(inicio // 55 + 1), fontsize=9)
            pdf.savefig(fig)
            plt.close(fig)
        for titulo, archivo in figuras.items():
            fig, ax = plt.subplots(figsize=(11.69, 8.27))
            ax.imshow(plt.imread(salida / "figuras" / archivo))
            ax.axis("off")
            fig.suptitle(titulo.replace("_", " ").capitalize())
            pdf.savefig(fig)
            plt.close(fig)
