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
