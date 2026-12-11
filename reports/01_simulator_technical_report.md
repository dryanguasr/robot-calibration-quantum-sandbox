# Simulador 6R y datasets de calibración

## Resultado del piloto

En cinco robots sintéticos sometidos a las mismas consignas, el RMSE medio de posición del centro de la herramienta (TCP) en L2 fue **4,50 mm en movimientos asentados y 34,47 mm durante el seguimiento dinámico**. Al predecir la pose física desde el encoder, el RMSE medio fue **4,33 mm**. El instrumento externo tuvo un RMSE medio de **0,66 mm** respecto a la pose física. Estas tres comparaciones permiten distinguir el seguimiento de consignas, la predicción basada en sensado y el error del instrumento. [Métricas por robot y escenario](../results/simulation/metrics.csv)

Se ejecutaron 25 combinaciones de robot y escenario, con 816 muestras comandadas por combinación. En L2 se conservaron 3989 de 4080 observaciones de pose completa. Las cinco realizaciones y los cinco conjuntos de datos provienen del simulador. La geometría y las magnitudes de error son supuestos de diseño del banco. La aplicación de estas cifras al manipulador de Daniel y Julián requiere caracterización física. [Configuración y huellas de los archivos](../results/simulation/manifest.json)

## Preguntas e hipótesis

Para comparar métodos de calibración se necesita saber qué pose alcanzó el robot y qué lectura recibió el algoritmo. El banco permite comprobar tres hipótesis bajo condiciones controladas.

1. Con geometría y sensado ideales se recupera la transformación nominal dentro de la precisión numérica.
2. Dos llegadas a la misma consigna desde flancos opuestos producen posiciones físicas distintas si la transmisión tiene holgura. La separación cambia al modificar el ancho de la holgura.
3. En L2, la dinámica durante el movimiento aumenta el error de seguimiento frente a las adquisiciones asentadas. La distribución del error cambia con la selección de trayectorias, la carga y el período de muestreo.

## Geometría y estados físicos

El modelo utiliza Denavit–Hartenberg estándar. Una tabla fija de seis filas permite expresar cambios de fabricación con longitudes y ángulos interpretables. Cada transformación de eslabón es el producto ordenado de una rotación alrededor de z, una traslación sobre z, una traslación sobre x y una rotación alrededor de x. El ángulo de la primera rotación es la suma de la lectura articular y el offset de la junta.

| Junta | a (m) | d (m) | α (grados) | Límite simétrico (grados) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 0 | 0,23 | 90 | 170 |
| 2 | 0,24 | 0 | 0 | 110 |
| 3 | 0,19 | 0 | 90 | 140 |
| 4 | 0 | 0,04 | −90 | 170 |
| 5 | 0 | 0 | 90 | 110 |
| 6 | 0 | 0,05 | 0 | 175 |

La base nominal coincide con el marco del laboratorio, los seis offsets nominales valen cero y el TCP está a 0,03 m sobre el eje z de la brida. El producto de las seis transformaciones se premultiplica por la pose de la base y se posmultiplica por la transformación de la herramienta. La realización fija de cada robot perturba ambos marcos y las cuatro columnas DH. En L2 las desviaciones típicas por componente son 0,7 mm para a, 0,5 mm para d, 1,5 mrad para α y 4 mrad para los offsets. [Implementación y parámetros](../src/robot_testbed/simulation/kinematics.py)

El jacobiano geométrico apila la velocidad lineal del TCP y la velocidad angular en el marco del laboratorio. La columna i contiene el producto vectorial entre el eje de la junta y el brazo de palanca hasta el TCP, seguido por el propio eje. El jacobiano paramétrico ofrece hasta 24 columnas analíticas para los bloques de offsets, a, d y α. Para diagnosticar singularidades se dividen las filas lineales por 0,25 m y se evalúa el cociente entre los valores singulares mínimo y máximo. El umbral predeterminado es 0,001. La cinemática inversa resuelve mínimos cuadrados con límites articulares, residuo de posición y logaritmo de SO(3). El éxito exige errores inferiores a 0,1 µm y 1 µrad en las respectivas magnitudes. [Pruebas de cinemática](../tests/test_simulation_kinematics.py)

| Estado | Significado en el banco |
| --- | --- |
| `q_cmd`, `T_nominal` | Consigna y pose calculada con la tabla nominal sobre esa consigna |
| `q_motor`, `q_drive`, `q_true` | Ángulo motor referido a la salida, salida de la holgura y ángulo físico final |
| `q_enc` | Lectura interna adquirida en el motor o en el eje de salida |
| `T_true`, `T_measured` | Pose calculada sobre la geometría física y pose adquirida por el instrumento externo |

La predicción de un modelo identificado se calcula en el módulo de calibración. La separación entre los archivos observados y de evaluación permite ajustar sobre mediciones y reservar la pose física para evaluar cada ajuste. La geometría perturbada, la transmisión con memoria, el servo, el encoder y la metrología introducen efectos distintos a los de un ajuste nominal de offsets.

## Actuación, sensado y metrología

El servo dinámico conserva posición, velocidad e integral. Usa inercia diagonal dependiente de la carga, amortiguamiento, PID con integración condicional ante saturación y retardo en consigna y realimentación. El esfuerzo se limita antes de actualizar la velocidad y la posición. Se incluyen gravedad residual, fricción de Coulomb y viscosa, umbral de arranque con decaimiento de Stribeck y una perturbación periódica. La integración usa subpasos de hasta 4 ms por defecto. En el régimen cuasiestático se evalúa la posición asentada directamente conservando la historia de aproximación. Cada trayectoria empieza en reposo en su primera consigna y a 293,15 K. [Modelo de actuación](../src/robot_testbed/simulation/plant.py)

Si u es la posición de entrada después de la relación de transmisión, h el semiancho de la holgura y y la salida, en cada muestra se proyecta el valor anterior de y sobre el intervalo [u − h, u + h]. Esto conserva la posición durante parte de la inversión de giro. A la salida se añaden histéresis suave dependiente del recorrido, acoplamiento, flexibilidad bajo carga y deriva térmica. El ancho L2 es 6 mrad antes del factor de fabricación por eje, uniforme entre 0,75 y 1,25. La ley de proyección se corresponde con un operador de juego mecánico. [Documentación del comportamiento de holgura](https://www.mathworks.com/help/simulink/slref/backlash.html)

El encoder predeterminado tiene 16 384 cuentas por revolución equivalente de salida. Modela bias, escala, deriva, no linealidad periódica, cuantización, ruido blanco y correlacionado, valores atípicos y pérdidas de flancos. Un flanco perdido modifica el contador acumulado. Un paquete perdido marca un hueco en la comunicación mientras el contador sigue evolucionando. Las lecturas congeladas llevan máscara de invalidez. En L2 dinámico el retardo nominal de captura es 5 ms con fluctuación típica de 1,5 ms. En adquisiciones asentadas, la configuración predeterminada registra la lectura en el instante de muestreo. [Modelo de sensores](../src/robot_testbed/simulation/sensors.py)

El instrumento óptico observa en su propio marco y registra la pose en el marco nominal del laboratorio. En L2, las desviaciones típicas de lectura en ejes instrumentales son (0,15, 0,20, 0,45) mm y (0,60, 0,75, 1,20) mrad. El ruido angular se aplica como una rotación. Se incluyen bias instrumental fijo, contaminación por valores atípicos y pérdida aleatoria de observaciones. La covarianza disponible por fila describe el ruido gaussiano de lectura transformado al marco de salida. Las configuraciones alternativas permiten resolución limitada, pose ideal, posición sola y oclusiones en una caja del marco instrumental. En medición de posición sola, la orientación lleva su propia máscara. [Pruebas del instrumento y del encoder](../tests/test_simulation_sensors.py)

## Diseño experimental y contrato de datos

La semilla 41731 fija un diseño común de 32 trayectorias para todas las realizaciones. Cada uno de los cuatro paneles contiene ocho familias. Las configuraciones articulares aleatorias y de hipercubo latino cubren el 62 % central de cada intervalo permitido. También hay inversiones, aproximaciones repetidas a un mismo punto, líneas cartesianas y círculos de radio 12 mm con orientación fija. Las trayectorias dinámicas son punto a punto con interpolación quíntica y sinusoidales. En cada realización hay 560 filas cuasiestáticas y 256 dinámicas. Las cargas programadas van de 0,190 a 0,586 kg y el período dinámico varía entre 60 y 90 ms. [Diseño ejecutable](../src/robot_testbed/simulation/trajectories.py)

Dos paneles íntegros corresponden a entrenamiento, uno a validación y uno a prueba. Constituyen 16, 8 y 8 grupos respectivamente. Cada panel tiene sus propias configuraciones, cargas y cadencias. Se comprobó que los grupos y las configuraciones comandadas de distintas particiones quedan separados, incluso considerando coincidencias a 10⁻⁷ rad. Las semillas 20261–20265 varían el robot y las realizaciones de ruido. Los movimientos se mantienen comunes entre robots y severidades para permitir comparaciones pareadas. [Pruebas del diseño](../tests/test_simulation_paths.py)

| Función pública | Uso |
| --- | --- |
| `fk(q)` | Calcula la pose nominal 4 × 4 para una configuración de seis ángulos en radianes. Admite lotes. |
| `make_dataset(seed, profile="L2")` | Devuelve dos diccionarios de arrays alineados. El primero contiene observaciones válidas y el segundo contiene los estados físicos correspondientes. |
| `evaluate_commands(seed, commands, profile="L2")` | Ejecuta una secuencia cuasiestática completa en la misma realización, a 0,3 kg y 1 s entre lecturas. Devuelve las poses físicas sin ruido metrológico. |

El identificador de adquisición combina robot, perfil, grupo e índice de muestra. El tiempo virtual se reinicia por trayectoria. La velocidad y el sentido se derivan de las consignas, y la temperatura representa una lectura térmica idealizada. En régimen asentado la velocidad representa el cambio medio de consigna entre lecturas. El registro bruto se obtiene con `collect_dataset`. Los archivos L2 conservan únicamente filas válidas, con sus índices originales, y separan la verdad física en el subdirectorio `evaluation`. Para reproducir una trayectoria con memoria deben enviarse **todas las consignas en orden**, incluidas las correspondientes a pérdidas de adquisición. [Implementación de datasets](../src/robot_testbed/simulation/datasets.py)

## Validación y resultados

Primero se ejecutó la validación integrada del hito 1 con la semilla 20261. En L0 el error máximo observado fue cero para la matriz de pose nominal frente a física, los ángulos de motor y encoder frente a sus consignas y la pose medida frente a la física. El residuo máximo del jacobiano geométrico frente a diferencias centrales fue 5,85 × 10⁻¹¹ en las componentes expresadas en SI. Para el objetivo de prueba de cinemática inversa, la máxima diferencia entre elementos de las matrices de pose fue 2,22 × 10⁻¹⁶. Una prueba independiente comparó la cadena DH con un producto de exponenciales. [Comprobación integrada](../results/simulation/validation.json) · [Referencia del producto de exponenciales, Lynch y Park](https://modernrobotics.northwestern.edu/nu-gm-book-resource/4-1-1-product-of-exponentials-formula-in-the-space-frame/)

Después se evaluó cada robot en L0–L4. L0 desactiva todas las perturbaciones. En L1, el factor geométrico es 0,40 y el de encoder y metrología es 0,35. L0 y L1 usan seguimiento articular ideal. El cambio a L2 activa el servo dinámico y los efectos mecánicos. L2, L3 y L4 aplican factores comunes de 1, 2 y 4 a las magnitudes escalables.

| Perfil | Seguimiento asentado (mm) | Seguimiento dinámico (mm) | Predicción desde encoder (mm) | Metrología (mm) | Predicción angular desde encoder (°) |
| --- | ---: | ---: | ---: | ---: | ---: |
| L0 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| L1 | 1,19 | 1,21 | 1,25 | 0,21 | 0,28 |
| L2 | 4,50 | 34,47 | 4,33 | 0,66 | 0,96 |
| L3 | 8,99 | 39,23 | 8,64 | 1,58 | 1,93 |
| L4 | 17,89 | 48,86 | 17,29 | 4,15 | 3,88 |

Cada celda es la media de cinco RMSE calculados primero dentro de cada robot. El seguimiento compara el TCP físico con la pose nominal comandada en las 816 filas. La predicción compara FK del encoder con la pose física cuando el encoder es válido. La metrología compara el instrumento con la pose física cuando hay captura. La orientación usa la magnitud del logaritmo de la rotación relativa. Los resúmenes incluyen también percentil 95 por robot, desviación estándar muestral, mediana, cuartiles e intervalos bootstrap sobre robots. [Resumen estadístico](../results/simulation/summary.json)

La diferencia pareada L2 menos L1 en seguimiento asentado fue **3,31 mm**, con intervalo percentil bootstrap del 95 % de **2,83 a 3,82 mm**. En seguimiento dinámico fue **33,26 mm**, con intervalo de **32,87 a 33,64 mm**. Se remuestrearon cinco pares completos de robots, 5000 veces, con semilla 20261. Estos intervalos describen la variación de las realizaciones para el diseño fijo. La comparación de perfiles cambia varias fuentes de error simultáneamente.

En un ensayo adicional se varió únicamente el ancho de la holgura del hombro. Desde la misma postura inicial, cada rama recorrió +0,1 o −0,1 rad en la segunda junta antes de regresar a la consigna de 0 rad. Con multiplicadores de 0, 0,5, 1 y 2 sobre el ancho L2, la separación media entre las dos posiciones del TCP fue **0,00, 1,04, 2,09 y 4,17 mm**, respectivamente. En el ajuste unitario, la separación articular media fue 5,11 mrad y la distancia entre posiciones varió de 1,92 a 2,45 mm según el robot. La prueba automatizada contrasta esta distancia con la cuerda del arco que describe el TCP alrededor del eje del hombro. [Barrido de holgura por semilla](../results/simulation/backlash_sensitivity.json)

![Configuración del brazo sintético y nube de posiciones del TCP coloreada por su error de seguimiento](../results/simulation/workspace.png)

La figura espacial usa la realización 20261 en L2. Los colores representan la distancia entre el TCP físico y el comandado entre las adquisiciones válidas. La escala de color usa raíz cuadrada para hacer visibles los errores pequeños junto a los mayores. La curva sinusoidal de prueba permite ver el desfase del servo y la separación entre error de seguimiento y de medición.

![Seguimiento temporal de una junta, ciclo de holgura aislada, errores articulares y error del TCP](../results/simulation/response.png)

## Reproducción

Desde la raíz del repositorio en Ubuntu, estos comandos ejecutan la validación aislada, el piloto y las pruebas del módulo. El directorio pasado a `--out` corresponde al módulo completo. Los perfiles de campaña `smoke`, `pilot` y `full` ejecutan por defecto 1, 5 y 30 robots. En `full` se puede ampliar el número con `--robots`.

~~~bash
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1
python3 -m robot_testbed.simulation --profile smoke --stage validate --out runs/simulation-validation
python3 -m robot_testbed.simulation --profile pilot --out runs/simulation-pilot
python3 -m pytest -q tests/test_simulation*.py
~~~

El manifiesto registra configuración, semillas, versiones, identificador de ejecución, plataforma, procesador, RAM, commit base y huellas SHA-256 del código del módulo y de los datasets. Las métricas y figuras se regeneran con el comando del piloto. El registro corresponde a Python 3.12.3 con NumPy 1.26.4, SciPy 1.11.4 y Matplotlib 3.6.3 en WSL2. Las 53 pruebas del módulo pasaron. Cubren cinemática, actuación, sensores, trayectorias, contrato de datos y métricas. [Manifiesto de la campaña](../results/simulation/manifest.json) · [Resultados de pytest](../results/simulation/tests.xml)

## Alcance, amenazas a la validez y trabajo futuro

Las observaciones asentadas respaldan comparaciones entre estimadores geométricos. En movimiento, la cadencia, el retardo y el ancho de banda del servo explican parte de la distancia a la orden. El error agregado depende de la proporción de movimientos dinámicos. El seguimiento y la calidad de una predicción de pose deben conservar métricas distintas en los benchmarks posteriores.

El banco aproxima el brazo como seis servos con acoplamientos parametrizados. La matriz de inercia completa, las colisiones, las resonancias estructurales y una cadena óptica de formación de imagen quedan fuera del modelo. La covarianza de lectura tampoco recoge el sesgo fijo de instrumento ni los valores atípicos. La prueba de particiones protege frente a la duplicación de trayectorias, mientras que la generalización a otras familias de movimiento requiere nuevos diseños. Con cinco realizaciones y un único diseño de consignas, el bootstrap del piloto ofrece precisión limitada.

La validación física requiere identificar geometría y resolución del robot del trabajo de grado, medir su respuesta a escalones con varias cargas y repetir llegadas a una misma consigna desde ambos sentidos. Esas mediciones permitirían ajustar los rangos sintéticos y comprobar si se conserva la diferencia observada entre el régimen asentado y el dinámico.
