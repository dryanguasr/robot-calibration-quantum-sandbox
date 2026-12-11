# Calibración clásica de seis offsets articulares

En los cinco robots sintéticos L2 del piloto, soft-L1 redujo el RMSE medio de posición de **4,435 a 2,548 mm** al predecir poses de prueba. Al ejecutar las trayectorias completas en simulación, redujo el RMSE de **4,631 a 2,872 mm** en régimen asentado y de **35,949 a 35,567 mm** en régimen dinámico. Un único paso lineal por SVD obtuvo resultados similares.

## Pregunta y diseño

¿Cuánto mejora la exactitud absoluta de un manipulador 6R de bajo costo al estimar seis ceros articulares con metrología externa de pose completa? El piloto contrasta la hipótesis de una reducción del error de predicción en trayectorias reservadas y evalúa por separado la compensación al ejecutar comandos. Los cinco robots son realizaciones sintéticas L2. Las longitudes de los eslabones, la base y la herramienta permanecen fijas en el estimador. Los offsets ajustados pueden absorber errores de geometría, de registro o de transmisión.

## Modelo identificable y ajuste

La pose predicha es $T_i=FK(q_{enc,i}+b)$, donde $b$ contiene seis offsets en radianes. Se apilan la diferencia cartesiana en metros y el vector de rotación principal de $R_iR_{med,i}^{T}$ en radianes. Ambos están expresados en el marco de base. Una factorización de Cholesky blanquea los residuos. La covarianza de lectura del instrumento se suma a un suelo diagonal de incertidumbre de 1 mm y 0,25° por componente. Estos suelos son supuestos del modelo ante efectos de transmisión y geometría omitidos.

El Jacobiano de los residuos ponderados se evalúa en el punto nominal por diferencias centrales de $10^{-6}$ rad. Se exige rango seis con corte relativo $10^{-8}$. Los valores singulares y las correlaciones derivadas de $(J^TJ)^{-1}$ se guardan por robot. Esta prueba caracteriza la identificación local con modelo de seis offsets y base y herramienta fijas. Las libertades adicionales de un modelo DH con transformaciones libres exigirían un nuevo análisis. La relación entre selección de configuraciones, ruido y observabilidad se ha estudiado experimentalmente en calibración de robots. [Borm y Meng, 1991](https://doi.org/10.1177/027836499101000106)

Se comparan el modelo nominal, un paso lineal mediante SVD, Gauss–Newton con búsqueda de paso, Levenberg–Marquardt, TRF acotado, las pérdidas robustas Huber y soft-L1 y TRF con tres inicializaciones. SVD y Gauss–Newton usan `lstsq`. LM y los métodos TRF usan `scipy.optimize.least_squares` con tolerancias $10^{-9}$ y hasta 120 evaluaciones internas por inicialización. Los métodos TRF usan límites de ±8°. Los recuentos registrados incluyen las llamadas para formar diferencias finitas. Huber y soft-L1 operan por componente blanqueada. Soft-L1 se fijó de antemano como método de exportación para el piloto de seguridad. [Documentación de SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html)

## Evaluación y reproducibilidad

Se cargaron los cinco pares de archivos L2 de las semillas 20261–20265 y se cotejaron sus huellas SHA-256 con el manifiesto de simulación. Las particiones se asignaron por trayectoria. Cada estimador recibió las mismas 96 lecturas espaciadas por índice de entrenamiento por robot, junto con su covarianza instrumental. Se reservaron 96 lecturas por robot para calcular el error frente a metrología en validación. Para la predicción de prueba se usaron las 990 lecturas válidas de los cinco robots y se calculó el error frente a la pose física archivada.

Para un objetivo $FK(q_*)$, la solución inversa en la misma rama del modelo ajustado es $q_*-b$. El simulador ejecutó las 204 consignas por robot y método en el orden original, incluidas las de instantes con pérdidas de adquisición. Se conservó el régimen asentado o dinámico, la carga y el período de cada trayectoria. La planta arrancó en reposo en la primera consigna de cada grupo y mantuvo el estado a lo largo de la secuencia. El error de compensación se calculó entre la pose física alcanzada y la pose objetivo. La ejecución nominal reprodujo las matrices físicas archivadas en las 990 lecturas válidas. Todas las consignas compensadas quedaron dentro de los límites articulares.

La sensibilidad al presupuesto se mide repitiendo TRF y soft-L1 con la mitad del entrenamiento. En otra comparación se conservan todas las observaciones y se suma un desplazamiento de 10 mm en el eje X a una de cada diez lecturas de entrenamiento. Ambas comparaciones utilizan el mismo conjunto de prueba original. Las diferencias nominal menos soft-L1 se agregan por robot, con un intervalo bootstrap percentil de 5.000 remuestreos pareados por realización.

```bash
OPENBLAS_NUM_THREADS=1 PYTHONPATH=src python3 -m robot_testbed.calibration --profile pilot \
  --simulation-dir results/simulation --out runs/calibration-trajectory-pilot
PYTHONPATH=src python3 -m pytest -q tests/test_calibration*.py tests/test_simulation*.py
```

Los resultados incluyen RMSE, media de la norma del error, mediana, P95, máximo, errores angulares, tiempos de ajuste e inferencia, evaluaciones y paradas. También registran las métricas por trayectoria y régimen. Pasaron 60 pruebas de calibración y simulación. Una prueba altera las lecturas de validación y prueba y confirma que todos los offsets estimados son idénticos. Las huellas del entrenamiento coinciden con las de la [ejecución preliminar cuasiestática](../results/calibration/manifest.json). [Datos por robot](../results/calibration_trajectory_pilot/runs.json) · [Resumen pareado](../results/calibration_trajectory_pilot/summary.json) · [Offsets en radianes](../results/calibration_trajectory_pilot/offsets.json) · [Manifiesto](../results/calibration_trajectory_pilot/manifest.json) · [Pruebas](../results/calibration_trajectory_pilot/tests.xml)

## Resultados

Cada celda es la media de cinco RMSE, uno por robot. Para predecir se usaron 193 a 201 observaciones de prueba por robot. Para compensar se ejecutaron 140 consignas asentadas y 64 dinámicas por robot y método, distribuidas en ocho trayectorias.

| Método | Predicción (mm) | Predicción (°) | Compensación asentada (mm) | Compensación dinámica (mm) | Compensación total (mm) | Compensación total (°) |
|---|---:|---:|---:|---:|---:|---:|
| Nominal | 4,435 | 0,961 | 4,631 | 35,949 | 20,511 | 5,648 |
| SVD | 2,532 | 0,524 | 2,861 | 35,567 | 20,062 | 5,568 |
| Gauss–Newton | 2,532 | 0,524 | 2,861 | 35,566 | 20,062 | 5,568 |
| Levenberg–Marquardt | 2,532 | 0,524 | 2,861 | 35,566 | 20,062 | 5,568 |
| TRF | 2,532 | 0,524 | 2,861 | 35,566 | 20,062 | 5,568 |
| Huber | 2,553 | 0,525 | 2,875 | 35,567 | 20,064 | 5,568 |
| Soft-L1 | 2,548 | 0,524 | 2,872 | 35,567 | 20,063 | 5,568 |
| Multistart | 2,532 | 0,524 | 2,861 | 35,566 | 20,062 | 5,568 |

![Resultados pareados por realización del robot, con escala vertical propia para cada panel](../results/calibration_trajectory_pilot/comparison.png)

Los cinco robots mejoraron con soft-L1 frente al nominal tanto en predicción como en compensación de posición. La reducción media pareada fue de 1,887 mm en predicción, con un intervalo bootstrap exploratorio del 95 % de 1,005 a 3,129 mm. Al ejecutar comandos, la reducción fue de 1,759 mm en régimen asentado, con intervalo de 1,017 a 2,724 mm, y de 0,382 mm en régimen dinámico, con intervalo de 0,173 a 0,696 mm. Los jacobianos tuvieron rango seis y números de condición entre 6,22 y 6,62. Los seis solvers iterativos convergieron en los cinco robots. Soft-L1 requirió entre 42 y 56 evaluaciones de residuos.

En la comparación con errores añadidos de 10 mm, el RMSE medio de prueba fue de 2,56 mm para TRF y 2,55 mm para soft-L1. Reduciendo a 48 observaciones de entrenamiento se obtuvieron 2,54 y 2,55 mm respectivamente. El desplazamiento introducido en una coordenada tuvo un efecto limitado sobre la media de los cinco robots. El radio RMS de repetibilidad osciló entre 1,99 y 2,25 mm para cuatro configuraciones repetidas por realización. Ese resultado incorpora historial de aproximación y deriva de la planta simulada.

## Diseño experimental de las poses

Un panel de doce consignas distintas, elegidas entre las observaciones de entrenamiento disponibles de cada realización, permite enumerar las 220 combinaciones de tres poses y las 792 combinaciones de cinco. Para puntuar cada candidatura se usa la sensibilidad nominal en la consigna y la covarianza instrumental especificada. El valor medido de la pose solo entra cuando se ajusta soft-L1 sobre el subconjunto ya elegido. Los criterios son maximizar el logaritmo del determinante (D), minimizar la traza de la inversa (A) o maximizar el menor autovalor (E). Se aplica un prior isotrópico de regularización proporcional a la traza de la información del panel. La referencia de cobertura uniforme usa distancias maximin entre consignas normalizadas. El hipercubo latino se empareja con candidaturas distintas mediante asignación de coste mínimo.

| Selección | RMSE con 3 poses, mm | RMSE con 5 poses, mm |
|---|---:|---:|
| Aleatoria | 2,99 | 2,65 |
| Cobertura maximin | 2,78 | 2,82 |
| Hipercubo latino | 3,31 | 2,78 |
| Greedy A | 2,88 | 2,73 |
| Greedy D | 2,89 | 2,77 |
| Greedy E | 2,94 | 2,84 |
| Intercambio D | 2,89 | 2,72 |
| Enumeración D | 2,89 | 2,72 |

Todos los ajustes de esta tabla tuvieron rango seis. Para cinco poses, la enumeración alcanzó un logdet medio de 75,08 y la selección aleatoria 74,29. Ese mayor valor de información coexistió con un RMSE promedio ligeramente mayor en prueba. La observabilidad nominal, el ruido de la realización y el error del modelo influyen en el resultado. Estos paneles pequeños sirven para verificar el cálculo y formular hipótesis para paneles más amplios.

## Interpretación, límites y siguiente experimento

La proximidad entre SVD y los métodos iterativos concuerda con perturbaciones pequeñas y un Jacobiano local bien condicionado en este subespacio. Los offsets redujeron el error incluso en trayectorias diferentes a las de ajuste. Persisten errores de longitudes, montaje, carga, holgura y sensado. Comparar los seis offsets efectivos con los errores de fabricación aislados mezclaría esas contribuciones. La prueba automatizada de recuperación de parámetros sí utiliza un modelo independiente con offsets conocidos.

La compensación fue mayor en movimientos asentados. En las dos familias dinámicas, el ajuste de offsets deja un error de seguimiento de alrededor de 35,6 mm. Cinco realizaciones con una geometría nominal común y un solo diseño de trayectorias limitan la generalización. Los tiempos y memoria corresponden a una estación con WSL. Extender las conclusiones a otras velocidades, instrumentos y brazos requiere variar esas condiciones y contrastar las poses con metrología de un manipulador físico.
