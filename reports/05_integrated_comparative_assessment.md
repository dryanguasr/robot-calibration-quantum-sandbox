# Qué permiten concluir las dos ramas

**Resultado para la decisión.** El piloto respalda mantener la calibración continua como referencia para el trabajo de grado. Para una pasantía centrada en algoritmos cuánticos, la selección de poses ofrece una pregunta experimental concreta: cuándo mejorar el diseño de mediciones se traduce en mejor exactitud física. Si la UQTR dispone de un controlador o gateway para medir plazos bajo carga, la activación de calibraciones firmadas ofrece una segunda línea con criterios de aceptación ya ensayados.

## Banco común y método

Se generaron cinco realizaciones L2 de un brazo 6R sintético con la misma geometría nominal. La unidad independiente de comparación es el robot. Se reservaron trayectorias completas para validación y prueba. Las huellas vinculan las observaciones de ajuste, los offsets exportados y las consignas de prueba con su dataset. En A1 se ajustan dos offsets con posición cartesiana; en A2 se estudia un subconjunto de tres parámetros. El benchmark clásico de pose completa estima seis offsets. Las comparaciones numéricas entre solvers se hacen dentro de cada experimento. [Auditoría de los datos](../results/audit.json) · [Configuración del simulador](../results/simulation/manifest.json)

La exactitud se mide con la norma de la diferencia de posiciones y la distancia geodésica en orientación. Para evaluar compensación se ejecuta la secuencia corregida sobre el robot perturbado. En seguridad se distinguen tiempo monotónico de aplicación, tiempo simulado de la red y estado de la calibración aceptada. [Informe clásico](02_classical_calibration_benchmark.md) · [Método de integración](../docs/integrated.md)

## Medidas del piloto

| Experimento | Comparación pareada | Resultado |
| --- | --- | --- |
| Predicción de pose | Seis offsets, referencia nominal y ajuste soft-L1 | RMSE medio de posición de 4,381 a 2,567 mm |
| Compensación cuasiestática del benchmark clásico | Consignas para objetivos de prueba, misma realización física | RMSE medio de 4,561 a 2,846 mm con soft-L1 en el ensayo de objetivos asentados |
| Identificación A1 sobre 6R | Dos offsets, 24 poses. Referencias continua, QUBO enumerado y QAOA | RMSE físico medio de aproximadamente 2,67, 2,72 y 2,79 mm con TRF, QUBO exacto y QAOA |
| Diseño A2 sobre 6R | Elegir 3 de 8 poses candidatas | RMSE físico medio de 2,824 mm aleatorio, 2,775 mm greedy D, 2,830 mm QUBO exacto y 2,931 mm QAOA |
| Diseño A2 sobre 6R | Elegir 5 de 8 poses candidatas | RMSE físico medio de 2,590 mm aleatorio, 2,760 mm greedy D, 2,760 mm QUBO exacto y 2,638 mm QAOA |
| Calibraciones firmadas | Mismas políticas de robot, firmante, versión y rango | 20 aceptaciones y 150 rechazos esperados en los 170 casos del piloto de artefactos |
| Integración en trayectoria circular reservada | Nominal, offsets calibrados admitidos y offsets alterados aplicados en un ensayo contrafactual | RMSE medio de 3,378, 1,509 y 8,209 mm, respectivamente |

El índice de mediciones regenera las tablas desde los JSON, incluidos tamaños de muestra y costos de las operaciones. Las figuras de cada rama se generan con su CLI. [Tablas y archivos de resultados](../results/index.md)

![Comparación física y temporal de los tratamientos](../results/integrated/comparison.png)

## Interpretación científica

**Optimización.** Para A1, la enumeración exacta separa el error de discretización de la búsqueda binaria. En A2, al elegir tres poses, la brecha media frente al máximo de logdet fue 0,0054 para el mínimo exacto del QUBO y 0,0683 para QAOA. Greedy alcanzó el óptimo de logdet del panel en las cinco realizaciones. Con cinco poses, la selección aleatoria produjo un RMSE medio menor que ese óptimo de información en este piloto. Incertidumbre metrológica, variación entre realizaciones y parámetros omitidos pueden alterar la relación entre logdet y exactitud. La muestra permite plantear esa hipótesis para otro ensayo. [Diseños por robot](../results/quantum/a2_selection.json) · [Piloto QUBO y QAOA](03_quantum_optimization_pilot.md)

**Seguridad.** La firma ML-DSA-65 ocupó 3309 bytes frente a 64 de Ed25519. Se ejecutaron operaciones reales de ML-KEM y ML-DSA y se verificaron los grupos TLS de las sesiones loopback. El grupo híbrido combina X25519 con ML-KEM-768 y la autenticación del servidor fue clásica. En el ensayo integrado, ambas políticas conservaron idénticos parámetros válidos tras rechazar las cuatro clases de actualización inválida. Por eso ambas produjeron la misma trayectoria virtual a igual tratamiento de enlace. La mejora de exactitud procede de la calibración. [Mediciones de primitivas](../results/security/primitives.json) · [Informe de seguridad](04_post_quantum_security_pilot.md) · [Comparaciones pareadas](../results/integrated/summary.json)

## Pertinencia de las propuestas

| Criterio | Selección de poses con QUBO/QAOA | Activación de calibraciones con PQC |
| --- | --- | --- |
| Relación con el grado | Determina qué medir para identificar el robot | Mantiene la autenticidad de los parámetros aplicados |
| Brecha y originalidad posibles | Contrastar el sustituto con el óptimo de información y después con el error físico | Separar coste del algoritmo, persistencia y planificación del controlador |
| Matemática y aprendizaje | Álgebra lineal, diseño experimental, Hamiltonianos y circuitos variacionales | Firma, encapsulación, validación operacional, estadística temporal e incertidumbre de colas |
| Complejidad y madurez | Aer y la enumeración permiten verificar instancias pequeñas; el espacio crece con las candidatas | OpenSSL ofrece primitivas y grupos híbridos verificables; el endpoint exige soporte real |
| Infraestructura y validación física | Brazo e instrumento que mida poses repetidas con incertidumbre conocida | Gateway o controlador, reloj de referencia y verificación de entrega bajo carga |
| Escalabilidad y reproducibilidad | Mantener un subconjunto enumerable y controlar el presupuesto al ampliar el problema | Fijar backend, política, carga, almacenamiento y frecuencia de actualización |
| Aplicabilidad y publicación | Un mapa de regímenes con mejora o pérdida de exactitud puede orientar campañas metrológicas | Un estudio de márgenes de activación puede orientar el diseño de actualizaciones industriales |
| Factibilidad en 12 semanas | Alta para estudiar un subproblema con metrología disponible; crecimiento limitado en CPU | Alta para validar en un gateway disponible; más incierta en controladores cerrados |

## Amenazas a la validez y decisión

Cinco realizaciones sintéticas comparten un diseño de trayectorias. Los intervalos bootstrap por robot son exploratorios. El modelo de servo, la carga y la metrología se parametrizaron sin mediciones de la plataforma de grado. Los tiempos de Aer describen simulación en CPU; los de OpenSSL y SQLite corresponden a una estación de trabajo. El ensayo temporizado mide despacho con un planificador de escritorio y una planta virtual. Un período sin plazos incumplidos describe solo esa corrida.

Para una pasantía cuya pregunta central siga siendo la exactitud de pose, proponemos **priorizar A2**. El hito decisivo sería reproducir la relación entre criterio de información y RMSE con mediciones físicas, incluso si una heurística clásica gana la comparación. **La opción B** adquiere mayor valor si el laboratorio puede ofrecer un endpoint y un plazo operativo real que permitan probar una hipótesis temporal. La elección institucional y el encaje en el Quantum Stream requieren confirmación de UQTR y Mitacs. [Propuestas, hipótesis y cronogramas](06_mitacs_research_proposal_options.md)
