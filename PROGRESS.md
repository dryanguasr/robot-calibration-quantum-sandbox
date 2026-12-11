# Registro de ejecución

## 11 de diciembre de 2026 · Preparación

- Se inspeccionaron la carpeta, las referencias y el árbol de GitHub. `git ls-remote --symref origin HEAD` identificó `main`; el árbol inicial de `735316e` contenía únicamente `LICENSE`.
- Se vinculó el directorio al historial SHA-256 de GitHub mediante un clon verificado. La configuración SHA-1 inicial sin commits de usuario se conservó en almacenamiento temporal local. `git status --short --branch` confirmó `main...origin/main`.
- Se crearon tres chats del proyecto, **Simulador 6R y metrología**, **Optimizador QUBO y QAOA** y **Seguridad poscuántica de calibraciones**. El chat original conserva la coordinación.
- Se verificaron Python 3.12.3, NumPy 1.26.4, SciPy 1.11.4, Matplotlib 3.6.3 y pytest 7.4.4 en Ubuntu 24.04 (WSL2). Python de Ubuntu informó OpenSSL 3.0.13 y el ejecutable de Git para Windows informó OpenSSL 3.5.6. La disponibilidad de cada operación se valida en su campaña.
- El contrato común incluye `fk(q)`, `make_dataset(seed, profile)` y `evaluate_commands(seed, commands, profile)`. Cada resultado robótico debe indicar el conjunto y su referencia física o medida.

## Hitos 1 y 2 · Simulación y calibración

Se ejecutó la campaña `pilot` en cinco realizaciones independientes (20261–20265). Se comprobaron cinco niveles de severidad por robot y se archivaron las mediciones L2 con la verdad física separada. En L0, la discrepancia máxima de pose nominal fue cero; la discrepancia máxima del jacobiano respecto a diferencias finitas fue 5,85 × 10⁻¹¹. La prueba de inversión registró 0,0189 rad de diferencia articular para dos aproximaciones a la misma consigna.

El hito 2 comparó ocho métodos de ajuste. La matriz de sensibilidad de los seis offsets tuvo rango seis en los cinco robots. En el protocolo inicial de 96 filas de entrenamiento y objetivos asentados reservados, la predicción nominal/soft-L1 dio 4,381/2,567 mm de RMSE medio y la compensación ejecutada dio 4,561/2,846 mm. La campaña adicional por trayectorias completas conserva sus propios datos en `results/calibration_trajectory_pilot/`. Para esa evaluación, la fase cuasiestática dio 4,631/2,872 mm y la dinámica 35,949/35,567 mm. Se preservó la campaña inicial usada para la integración. [Informe de simulación](reports/01_simulator_technical_report.md) · [Informe clásico](reports/02_classical_calibration_benchmark.md)

## Hitos 3 y 4 · Optimización

Se ejecutaron la identificación QUBO sobre 2R y dos offsets 6R, la selección de 3 y 5 poses entre 8 candidatas y los comparadores clásicos sobre las mismas instancias. Se midieron circuitos con Qiskit Aer 0.17.2, profundidad 1–3 y hasta 512 shots en el estudio de profundidad. En la selección de tres poses, greedy D alcanzó el máximo de información en los cinco paneles. El QUBO exacto dio 2,830 mm y QAOA 2,931 mm de RMSE físico medio. [Diseños y resultados](reports/03_quantum_optimization_pilot.md)

## Hitos 5 y 6 · Seguridad

Se ejecutaron 1.600 ensayos de primitivas de ocho algoritmos en OpenSSL 3.5.7. Se verificaron X25519 y X25519MLKEM768 en TLS 1.3 por loopback. El piloto de artefactos obtuvo 20 aceptaciones válidas y 150 rechazos esperados, sin decisiones imprevistas. El receptor comprobó versión, identidad y validez física y conservó el estado tras los rechazos. [Mediciones y pruebas](reports/04_post_quantum_security_pilot.md)

## Hitos 7 y 8 · Integración y entrega

La primera auditoría identificó diferencias de representación de las consignas calculadas en Ubuntu y Windows. El replay definitivo lee el NPZ canónico. En las cinco realizaciones coincidieron las huellas de entrenamiento del ajuste y del archivo firmado, las observaciones usadas por el optimizador y los comandos físicos de prueba. Se verificaron también los archivos de offsets y ajustes consumidos por integración. El benchmark realizó 30 replays, aceptó las 20 renovaciones y rechazó 80 actualizaciones inválidas. En la corrida archivada se cumplieron los 1.500 plazos de despacho de escritorio. [Auditoría](results/audit.json) · [Método y límites](docs/integrated.md)

Los diez cuadernos ejecutaron sus 22 celdas de código y conservaron diez figuras. Se probaron las cinco vistas del panel en escritorio y móvil. Se entregaron los siete informes y el resumen para supervisores. El modelo y esfuerzo solicitados para los cuatro chats se comprobaron en sus metadatos como `gpt-6.2-sol` y `ultra`.

### Comandos de verificación

Desde la raíz con `PYTHONPATH=src`, las campañas por módulo se ejecutaron mediante `python -m robot_testbed.<módulo> --profile pilot --out results/<módulo>`. Se usaron el entorno Aer de Ubuntu para la rama cuántica y Python de Windows con OpenSSL 3.5.7 para seguridad e integración. La última invocación integrada añade `--calibration-dir results/calibration`. Los manifiestos e informes especifican los backends y el alcance de cada reloj. [Índice reproducible de mediciones](results/index.md)

| Comprobación | Resultado observado |
| --- | --- |
| `python -m robot_testbed validate --out runs/validacion-coordinacion` | Coincidencia nominal ideal y 16/8/8 grupos disjuntos de entrenamiento/validación/prueba |
| `python -m robot_testbed dataset --seed 20261 --severity L2 --out runs/dataset-coordinacion` | 805 observaciones y verdad de evaluación en archivos separados |
| `python -m robot_testbed run --profile smoke --out runs/verificacion-final` | Cinco módulos con código 0. Auditoría aprobada y seguridad aprobada |
| `python -m robot_testbed audit --out results` | Confirmación de los cinco robots y los dos archivos de entrada de integración |
| `python -m robot_testbed report --out results` | Tablas e índice de archivos con SHA-256 |
| `.venv-quantum/bin/python -m pytest -q -rs` en Ubuntu | 111 pruebas aprobadas; ocho dependían de operaciones ausentes en OpenSSL 3.0.13 |
| `python -m pytest` sobre los cuatro archivos de seguridad y `test_integrated.py` en Windows | 41 pruebas aprobadas y cuatro subpruebas aprobadas, incluidas las operaciones poscuánticas |

## Cuestiones abiertas

Se requiere metrología del robot físico para validar las magnitudes de las no idealidades y confirmar que las mejoras de exactitud se transfieren. Quedan para campañas posteriores los ensayos multihardware, el plazo real del controlador embebido y las extensiones del modelo dinámico. La ampliación de treinta semillas en la rama cuántica se gestiona por separado del piloto de cinco. Las dos opciones de pasantía y sus condiciones de validación están en el [informe de propuestas](reports/06_mitacs_research_proposal_options.md).

## 11 de diciembre de 2026 · Publicación y ampliación

GitHub recibió `019fac0` en `main`. Un clon independiente confirmó el mismo árbol de 149 archivos. En ese clon se verificaron las 43 huellas del índice de resultados y pasó la auditoría de los cinco robots. [Commit publicado](https://github.com/dryanguasr/robot-calibration-quantum-sandbox/commit/019fac0725fa291b4260d01ccde05591518643243bbe7037ec142e258d6ec2dc)

La campaña ampliada usa las semillas L2 20261–20290. El simulador produjo 24.007 observaciones válidas en L2 y ejecutó cinco niveles por robot. Coincidieron las 30 huellas de observaciones y particiones de la campaña cuántica en Aer. [Datos, tablas y huellas](results/full-20261211/index.md)

El ajuste de seis offsets obtuvo rango seis en los 30 robots. Soft-L1 redujo el RMSE de predicción de 4,730 a 2,886 mm. Al ejecutar trayectorias completas, redujo el RMSE de 4,847 a 3,224 mm en régimen asentado y de 36,068 a 35,568 mm en movimiento. Los intervalos percentiles del 95 % para la mejora media pareada fueron de 1,38 a 2,33 mm en predicción, de 1,22 a 2,08 mm en compensación asentada y de 0,36 a 0,65 mm en compensación dinámica. La magnitud relativamente pequeña de la mejora dinámica orienta el siguiente ensayo hacia retardo, holgura y seguimiento.

En la ampliación QAOA de selección de poses, el mejor de 128 sorteos factibles halló el mínimo del QUBO en 45 de 90 instancias y QAOA en 18 de 90. Greedy e intercambio local hallaron el máximo de logdet en las 90 instancias. Los intervalos del contraste de RMSE entre QAOA y el diseño D-óptimo incluyen cero con 3, 5 y 7 mediciones. Este perfil usa diez candidatas por robot y circuitos con profundidad 1 para el contraste principal. [Comparación A2](results/full-20261211/quantum/comparacion_a2.md)

El perfil completo de seguridad realizó 19.200 ensayos de primitivas con ocho algoritmos en OpenSSL 3.5.7. Se obtuvieron 120 aceptaciones y 900 rechazos esperados de artefactos. Finalizaron las 720 sesiones de loopback, incluidas 240 por grupo TLS. La mediana del handshake fue de 1,266 ms con X25519 y 1,622 ms con X25519MLKEM768. La autenticación del servidor fue Ed25519 en ambos casos.

El ensayo integrado de 30 robots y dos enlaces completó 180 replays a 100 Hz. Aceptó 120 renovaciones y rechazó 480 actualizaciones inválidas. A igual enlace, las dos firmas conservaron igual RMSE de trayectoria en las 60 comparaciones. El RMSE medio cuasiestático en la trayectoria circular reservada fue de 3,849 mm nominal, 1,806 mm calibrado y 8,497 mm al aplicar en simulación aparte el offset alterado. Hubo 21 plazos de despacho incumplidos de 27.000, repartidos en 14 en la referencia sin actualizaciones, uno bajo Ed25519 y seis bajo ML-DSA-65. Los tiempos corresponden al planificador de Windows y las consignas se propagan por un enlace simulado. La auditoría conjunta aprobó los 30 robots. [Instrucciones de reproducción](results/full-20261211/reproduccion.md) · [Auditoría](results/full-20261211/audit.json)

La ablación dinámica comprobó que el replay base reproduce el ajuste archivado. Con soft-L1 fijo, el RMSE de 35,568 mm bajó a 33,633 mm al desactivar solamente el retardo de la orden y a 34,414 mm al desactivar solamente la holgura. Los cambios se midieron en experimentos separados. [Metodología y mediciones](results/full-20261211/ablacion_dinamica/resultado.md)

La validación física quedó preparada con un protocolo para medir la incertidumbre, identificar marcos, repetir aproximaciones en ambos sentidos y reservar trayectorias de prueba. Ejecutarlo requiere acceso al manipulador y a un instrumento independiente capaz de medir su pose. [Protocolo de adquisición](docs/physical_validation.md)
