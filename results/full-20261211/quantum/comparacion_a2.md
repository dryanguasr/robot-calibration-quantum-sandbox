# Selección de poses con 30 realizaciones L2

El perfil `full` usó las semillas 20261–20290, Qiskit 2.2.3 y Qiskit Aer 0.17.2 en CPU. Cada robot aportó diez poses candidatas de entrenamiento y tres presupuestos de medición, $k=3,5,7$. Cada uno de los ocho métodos seleccionó exactamente $k$ observaciones. Los 720 ajustes convergieron y se evaluaron en las mismas trayectorias reservadas dentro de cada semilla. La ejecución duró 208,26 s y las 726 corridas de QAOA registraron Aer como backend. [Manifiesto](manifest.json) · [Registros de selección y calibración](a2_selection.json).

## Frecuencia de alcanzar el óptimo

Cada celda cuenta aciertos sobre 30 instancias. Se exige una brecha absoluta de hasta $10^{-9}$ respecto de la referencia enumerada. El mínimo del QUBO y el máximo de logdet corresponden a dos funciones objetivo.

| Poses medidas | Mínimo del QUBO con QAOA | Mínimo del QUBO con el mejor de 128 sorteos factibles | Mínimo del QUBO con recocido clásico | Máximo de logdet con QAOA | Máximo de logdet con selección greedy o intercambio | Máximo de logdet con QUBO exacto |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 7 | 19 | 1 | 2 | 30 | 9 |
| 5 | 5 | 13 | 2 | 5 | 30 | 24 |
| 7 | 6 | 13 | 1 | 6 | 30 | 28 |
| **Total** | **18/90** | **45/90** | **4/90** | **13/90** | **90/90** | **61/90** |

Se mantiene la diferencia a favor del sorteo clásico factible en el objetivo compartido. En el piloto acertó 9/10 frente a 4/10 de QAOA. En el perfil ampliado acertó con más frecuencia para los tres presupuestos. La diferencia pareada QAOA menos sorteo fue de **−30 puntos porcentuales**, con un intervalo percentil del 95 % de −40 a −20 puntos en 50.000 remuestreos de semillas completas. Al considerar solo las 25 semillas nuevas el resultado fue **37/75 frente a 15/75** a favor del sorteo. El piloto usó ocho candidatas y dos presupuestos. El perfil ampliado usa diez candidatas y agrega siete poses, por lo que la comparación describe la persistencia de la diferencia al ampliar el experimento.

El sorteo clásico evalúa 128 diseños uniformes factibles, con reemplazo. QAOA usa $p=1$ y 128 shots para seleccionar la mejor cadena factible, tras hasta 32 evaluaciones de energía esperada mediante vector de estado. Las 360 optimizaciones de ángulos del barrido A2 llegaron a ese límite y se conservó el mejor punto visitado. El recocido clásico usa 32 estados o propuestas. El tiempo mediano del solver QAOA según el presupuesto fue de **160–190 ms**, frente a **1,47–1,92 ms** para el sorteo factible en esta CPU. [Brechas, tiempos y diagnósticos](a2_selection.json).

## Error físico en trayectorias reservadas

El error es el RMSE de posición respecto de la pose física simulada. La diferencia se calcula como QAOA menos la referencia, en cada robot. Los intervalos exploratorios del 95 % son percentiles de 5.000 remuestreos de las 30 diferencias emparejadas. Un valor negativo indica menor error con QAOA.

| Poses medidas | RMSE medio con QAOA (mm) | RMSE medio D-óptimo (mm) | Diferencia frente a D-óptimo (mm) | Diferencia frente al mejor sorteo factible (mm) |
|---:|---:|---:|---:|---:|
| 3 | 3,036 | 3,057 | −0,020 [−0,095, +0,062] | −0,052 [−0,120, +0,012] |
| 5 | 2,984 | 3,010 | −0,026 [−0,088, +0,038] | −0,009 [−0,071, +0,057] |
| 7 | 2,933 | 2,952 | −0,019 [−0,051, +0,016] | −0,033 [−0,078, +0,012] |

Los intervalos incluyen cero en los tres presupuestos frente a ambas referencias. El aumento medio de +0,156 mm frente al diseño D-óptimo que se observó con tres poses en el piloto pasó a −0,020 mm en el perfil ampliado. Con tres poses, QAOA también obtuvo un RMSE medio 0,067 mm menor que el diseño elegido por el QUBO exacto (intervalo exploratorio de −0,129 a −0,007 mm). El contraste con ese método evidencia que minimizar el QUBO y mejorar la predicción física pueden favorecer diseños distintos. [Resumen pareado](summary.json) · [Figura de la campaña](pilot_comparison.png).

## Reproducción

Desde la raíz del proyecto en Ubuntu 24.04, con el entorno local de Qiskit Aer, el perfil se puede volver a ejecutar en otro directorio.

```bash
env PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  .venv-quantum/bin/python -m robot_testbed.quantum \
  --profile full --out results/quantum_full_repeticion
```
