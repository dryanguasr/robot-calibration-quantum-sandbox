# Guía de laboratorio para Daniel y Julián

El objetivo es seguir un offset desde el movimiento que lo hace observable hasta la decisión de aplicar su calibración en el controlador. El trabajo utiliza cinco realizaciones de un manipulador 6R sintético. Las mediciones del robot de grado permitirán sustituir los supuestos geométricos, dinámicos y metrológicos del banco.

## Preparación

Desde la raíz, con el entorno científico del proyecto activo, abre los cuadernos con JupyterLab. El kernel debe tener NumPy, SciPy y Matplotlib, y el cuaderno 08 consulta al proveedor OpenSSL instalado. El cuaderno 10 necesita los offsets del piloto clásico. Los comandos para reproducir las campañas están en el [README](../README.md).

```sh
python -m jupyterlab notebooks
```

También puedes ejecutar todas las prácticas y renderizar sus figuras en archivos temporales, incluso en una instalación sin servidor Jupyter.

```sh
python notebooks/run_examples.py --verbose
python dashboard/app.py --port 8765
```

El segundo comando inicia el panel en [127.0.0.1:8765](http://127.0.0.1:8765). En **Simulador**, cambia la severidad, la holgura y la trayectoria con la misma semilla. En **Calibración**, fija la realización y compara un mismo algoritmo con distintos presupuestos de poses. **Optimización** permite cambiar el solver y explorar la matriz QUBO, el Hamiltoniano y las poses seleccionadas. **Seguridad** e **Integrado** leen las mediciones almacenadas. Las imágenes del experimento interactivo y las figuras archivadas llevan leyendas distintas.

## Recorrido

| Cuaderno | Qué medir | Pregunta para el informe de laboratorio |
|---|---|---|
| [01 · Cinemática](../notebooks/01_robot_kinematics.ipynb) | Residuo entre desplazamiento real del modelo y predicción lineal, en mm | ¿En qué intervalo angular resulta aceptable la aproximación para tu tolerancia? |
| [02 · Actuación y encoders](../notebooks/02_actuator_and_encoder_nonlinearities.ipynb) | Error eje–consigna y encoder–eje por muestra | ¿Qué cambia al regresar a una misma posición desde la dirección contraria? |
| [03 · Calibración clásica](../notebooks/03_classical_calibration.ipynb) | RMSE y distribución acumulada antes y después de ajustar tres offsets | ¿Qué proporción de poses de prueba satisface una tolerancia de 3 mm? |
| [04 · Observabilidad](../notebooks/04_observability_and_pose_selection.ipynb) | Brecha en logdet de greedy respecto al mejor subconjunto | ¿Se mantiene la elección de poses cuando disminuye la precisión de un eje de medición? |
| [05 · QUBO](../notebooks/05_qubo_fundamentals.ipynb) | Igualdad de energías y distancia al óptimo continuo | ¿Qué cambio al refinar la rejilla se debe a los bits y qué cambio a sus límites? |
| [06 · Refinamiento híbrido](../notebooks/06_hybrid_quantum_calibration.ipynb) | RMSE original tras cada propuesta discreta | ¿Cómo varía el número de pasos aceptados al estrechar los intervalos? |
| [07 · QAOA](../notebooks/07_qaoa_pose_selection.ipynb) | Probabilidad exacta y frecuencia muestral de estados factibles | ¿Cuánto cambia la fracción de resultados factibles al modificar la penalización y volver a optimizar los ángulos? |
| [08 · Primitivas poscuánticas](../notebooks/08_post_quantum_cryptography.ipynb) | Bytes transmitidos, tiempos observados y coincidencia del secreto | ¿Cómo difieren las distribuciones de tiempo por algoritmo en el mismo anfitrión? |
| [09 · Calibración firmada](../notebooks/09_secure_calibration_pipeline.ipynb) | Eventos del almacén y versión activa tras cada verificación | ¿Qué control decide sobre un archivo antiguo con firma válida? |
| [10 · Banco integrado](../notebooks/10_integrated_benchmark.ipynb) | RMSE sobre una misma trayectoria y diferencias pareadas de latencia por enlace | ¿Qué degradación habría producido el parámetro alterado en esa realización y qué coste de verificación se registró? |

## Resultados para contrastar una ejecución

Con semilla 20261, la práctica 03 ajustó tres offsets sobre 36 poses y obtuvo **3,438 mm** de RMSE nominal y **2,314 mm** tras el ajuste en las poses de prueba. El capítulo 04 obtuvo la misma información con greedy y con enumeración para tres poses de ocho candidatas. Cambiar la selección de observaciones o la familia de parámetros modifica este experimento. El [benchmark clásico](02_classical_calibration_benchmark.md) emplea seis offsets y residuos de pose completa.

La práctica 07 utiliza seis variables binarias. El vector de estado didáctico dio una probabilidad factible de **0,1687** y en 1.024 extracciones con semilla fija la frecuencia fue **0,1660**. La referencia de enumeración permite distinguir la probabilidad del óptimo de la probabilidad de cualquier resultado factible. El [piloto de optimización](03_quantum_optimization_pilot.md) registra el backend de circuitos y sus instancias experimentales.

En el Python de Windows con OpenSSL 3.5.7, la práctica 08 produjo una firma ML-DSA-65 de **3.309 bytes** y verificó la coincidencia del secreto ML-KEM-768 con un encapsulado de **1.088 bytes**. La práctica 09 aceptó la calibración original, rechazó la modificación por firma inválida y rechazó la repetición por versión antigua. En Ubuntu con OpenSSL 3.0.13, el cuaderno 08 registró la indisponibilidad local de estas dos primitivas poscuánticas. El [piloto de seguridad](04_post_quantum_security_pilot.md) detalla los algoritmos y la comparación temporal.

La práctica 10 reutilizó el ajuste del robot 20261 y la trayectoria de prueba `p3-cartesian_circle`. El RMSE del TCP fue **2,894 mm** con el modelo nominal, **1,635 mm** con la compensación y **7,614 mm** bajo el cambio sintético del primer offset. Son resultados de ejecución cuasiestática de esa trayectoria. Para analizar el lazo temporizado, compara en la [evaluación integrada](05_integrated_comparative_assessment.md) el número de plazos incumplidos, la frecuencia de control y las diferencias entre semillas.

## Registro del experimento

Anota semilla, nivel de severidad, trayectoria, partición y unidades antes de interpretar una diferencia. Para un ensayo de calibración registra también los parámetros estimados, el rango del jacobiano y las restricciones. Para un circuito conserva número de qubits, profundidad, presupuesto de optimización, shots y probabilidad factible. Para criptografía guarda la versión del proveedor, el algoritmo y la operación cronometrada. Mantén los tiempos del reloj del anfitrión y los tiempos virtuales en columnas con unidades explícitas.

Como ejercicio final, repite un contraste cambiando una sola variable, conserva todos los robots y resume cinco diferencias pareadas. Una mejora en una realización sugiere una hipótesis para las demás. La repetición sobre el robot físico requerirá mediciones de metrología independientes y una descripción de la incertidumbre del instrumento.
