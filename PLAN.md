# Plan del banco de calibración

El piloto busca evidencia para dos decisiones distintas. En optimización interesa cuánto error queda tras seleccionar un número fijo de poses o discretizar los parámetros. En seguridad interesa cuánto cuesta verificar una calibración y si el controlador conserva la última versión válida. La exactitud se expresa en mm y grados, y los cálculos internos usan metros y radianes.

## Punto de partida

La rama `main` de GitHub contenía una licencia MIT en el commit `735316e`. El directorio local carecía de código y datos de calibración. La geometría, los robots perturbados, los encoders y el instrumento de medida del piloto son sintéticos. Una comparación con el manipulador del trabajo de grado requiere medir su geometría, resolución, histéresis e incertidumbre.

## Responsabilidades

| Chat | Trabajo inicial | Evidencia para la integración |
| --- | --- | --- |
| Coordinador (este chat) | Repositorio, contratos, referencia clásica, campañas pareadas e interpretación | CLI, resultados integrados, progreso, informes comparativos |
| Simulador 6R y metrología | Cinemática, transmisión, sensado, metrología y datasets | Pruebas físicas y numéricas, realizaciones reproducibles |
| Optimizador QUBO y QAOA | Identificación binaria y selección de poses | Energías verificadas, comparadores clásicos y circuitos en CPU |
| Seguridad poscuántica de calibraciones | Primitivas reales, canal local y parámetros firmados | Tiempos medidos, configuración negociada y pruebas de validación |

## Hitos y criterios de paso

| Hito | Entrega verificable | Dependencia |
| --- | --- | --- |
| 1. Simulación | Pose nominal ideal, jacobiano verificado, respuesta a inversión, conteo incremental y retardo verificables | Geometría 6R documentada |
| 2. Datos y calibración | Grupos de trayectorias disjuntos; SVD, LM y pérdidas robustas con evaluación sobre poses reservadas; prueba física de comandos compensados | Modelo y API del hito 1 |
| 3. QUBO | Energía binaria cotejada con mínimos cuadrados. Selección de exactamente k poses con evaluación del diseño original y del error tras calibrar | Instancia planar pequeña y datos 6R |
| 4. QAOA | Circuito simulado en CPU, comparado con enumeración en la misma instancia o bloqueo técnico documentado | QUBO validado |
| 5. Criptografía | Operaciones reales de referencia clásica, ML-KEM y ML-DSA, o indisponibilidad documentada por backend | Inventario de bibliotecas |
| 6. Parámetros y canal | Firma de los bytes, clave de confianza, robot, versión y límites físicos; conservación de la última versión aceptada. Verificación de las propiedades del canal local | Primitivas verificadas |
| 7. Integración | Mismas calibraciones y trayectorias por tratamiento; errores de pose y latencias medidos con sus respectivos relojes | Hitos 2, 5 y 6 |
| 8. Interpretación | Resultados trazables a comandos y datos, limitaciones, material para estudiantes y dos propuestas de 12 semanas | Ejecuciones que hayan superado sus pruebas |

Las ramas pueden preparar fixtures analíticos y comprobar sus dependencias en paralelo. La evaluación conjunta usa el simulador validado. Cada hito deja en `PROGRESS.md` las pruebas ejecutadas y las cuestiones abiertas.

## Diseño experimental

- Los perfiles `smoke`, `pilot` y `full` distinguen comprobación rápida, comparación inicial y campaña ampliada. El piloto robótico usa las semillas 20261 a 20265 para cinco realizaciones independientes. Las claves y firmas usan el generador seguro del backend.
- La identificación recibe mediciones de encoder y metrología externa. La verdad física se conserva separada y se abre en la evaluación. Las particiones agrupan movimientos completos para evitar que puntos vecinos de la misma trayectoria aparezcan en entrenamiento y prueba.
- Se informan por separado el error de predicción de pose, la exactitud alcanzada al ejecutar comandos compensados y la repetibilidad cuando existan acercamientos repetidos.
- Se compara cada solver QUBO con la enumeración del mismo QUBO y con el criterio continuo o combinatorio original. El costo de simulación en CPU no permite inferir ventaja de hardware cuántico.
- En seguridad se distinguen firma, autorización, rango físico y control de versión. El establecimiento de claves y la verificación de actualizaciones pertenecen al plano de gestión. Se registra el backend, los algoritmos realmente utilizados y la unidad de medida.
- La campaña física y la decisión sobre una postulación a Mitacs dependen de evidencia y requisitos externos. El piloto inicial utiliza CPU local, controles simulados y claves experimentales.

## Continuación tras el piloto

La especificación contempla no idealidades adicionales y sus ablaciones, validación con metrología de un brazo físico, modelos dinámicos de mayor fidelidad, algoritmos complementarios, campañas más extensas y pruebas bajo carga. La prioridad de cada ampliación se fija después de examinar sus efectos sobre los errores o latencias registrados.
