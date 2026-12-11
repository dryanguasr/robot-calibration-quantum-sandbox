# Ablación diagnóstica de movimiento

Se reprodujeron las dos trayectorias dinámicas de prueba de los 30 robots L2 con los offsets originales soft-L1 y con offsets nulos. Las órdenes completas se reconstruyeron mediante los índices de las observaciones archivadas. La misma semilla, carga y cadencia se aplicaron a cada par. El protocolo fijó los tratamientos antes de calcular las métricas de prueba.

Cada ablación pone a cero una sola entrada de PlantConfig. La referencia usa 7 ms de retardo nominal de la orden y 6 mrad de ancho nominal de holgura antes del factor por articulación. El retardo de realimentación de 2 ms se conserva. Los cambios de estado mecánico pueden repercutir en términos acoplados que usan ese estado.

| Planta | RMSE nominal (mm) | RMSE soft-L1 (mm) | Mejora soft-L1 (mm) | Mejora por ablación con soft-L1 (mm) |
| --- | ---: | ---: | ---: | ---: |
| L2 original | 36,068 | 35,568 | 0,500 [0,359 a 0,653] | — |
| Sin retardo de la orden | 34,108 | 33,633 | 0,474 [0,338 a 0,623] | 1,935 [1,930 a 1,940] |
| Sin holgura | 34,865 | 34,414 | 0,451 [0,320 a 0,595] | 1,155 [1,110 a 1,202] |

Una diferencia positiva indica menor RMSE. Los intervalos del 95 % remuestrean 10.000 conjuntos de robots emparejados. Los fotogramas de cada trayectoria se mantienen juntos.

| Trayectoria | L2 original (mm) | Sin retardo (mm) | Sin holgura (mm) |
| --- | ---: | ---: | ---: |
| `p3-point_to_point` | 25,673 | 23,981 | 24,416 |
| `p3-sinusoid` | 43,251 | 41,071 | 42,095 |

Los contrastes estiman efectos de una intervención dentro de este simulador. Conservar los offsets aísla la evaluación y evita adaptar el ajuste a la prueba. Los dos efectos pueden interactuar. El error residual recoge la dinámica, la geometría y la carga bajo el mismo diseño de consignas. La frecuencia natural del servo quedó en 20 rad/s. Un barrido de esa entrada modificaría simultáneamente las ganancias proporcional, derivativa e integral y requiere un protocolo aparte.

El JSON conserva las métricas por robot y trayectoria, la configuración y los intervalos. Se cotejó cada condición base con las métricas originales de calibración para comprobar que la reconstrucción reprodujera el mismo replay. [Datos y trazabilidad](results.json)

El script vuelve a generar los resultados en una copia de trabajo de esta campaña. [Comandos para reproducir la ablación](../reproduccion.md#ablación-de-la-planta-dinámica)
