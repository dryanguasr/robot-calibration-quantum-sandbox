# Qué permiten concluir las dos ramas

En 30 robots sintéticos, la calibración continua soft-L1 redujo el RMSE de predicción de 4,730 a 2,886 mm y el error de las trayectorias compensadas en régimen asentado de 4,847 a 3,224 mm. En movimiento, los contrastes con el retardo de la orden y la holgura mostraron cuánto puede mejorar el seguimiento con los mismos offsets. En selección de poses, el sorteo clásico factible alcanzó más mínimos del QUBO que QAOA, mientras que el contraste de error físico frente al diseño D-óptimo siguió siendo incierto. La activación de calibraciones firmadas constituye una segunda línea experimental si hay un controlador o gateway representativo para medir plazos bajo carga. [Índice de la campaña ampliada](../results/full-20261211/index.md)

## Banco común y método

El piloto generó cinco realizaciones L2 de un brazo 6R sintético con la misma geometría nominal. La ampliación incluyó esas cinco semillas y 25 adicionales (20261–20290), con 24.007 observaciones válidas. La unidad independiente de comparación es el robot. Se reservaron trayectorias completas para validación y prueba. Las huellas vinculan las observaciones de ajuste, los offsets exportados y las consignas de prueba con su dataset. A1 ajusta dos offsets con posición cartesiana, A2 estudia un subconjunto de tres parámetros y el benchmark clásico de pose completa estima seis offsets. Las comparaciones entre solvers usan el protocolo de cada experimento. [Auditoría del piloto](../results/audit.json) · [Auditoría de 30 realizaciones](../results/full-20261211/audit.json) · [Configuración de la campaña ampliada](../results/full-20261211/simulation/manifest.json)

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

## Campaña ampliada de 30 robots

### Calibración y compensación

La matriz de sensibilidad para los seis offsets tuvo rango seis en el conjunto de entrenamiento de cada robot. La mejora se calculó como el RMSE nominal menos el RMSE soft-L1, en pares por robot. El ensayo ampliado ejecutó trayectorias completas y reportó por régimen. El piloto inicial evaluó consignas para objetivos asentados. [Ajustes y métricas por robot](../results/full-20261211/calibration/runs.json) · [Resumen e intervalos por régimen](../results/full-20261211/calibration/summary.json)

| Medición en prueba | Nominal (mm) | Soft-L1 (mm) | Mejora media pareada e IC bootstrap del 95 % (mm) |
| --- | ---: | ---: | ---: |
| Predicción de la pose física | 4,730 | 2,886 | 1,844 [1,384 a 2,325] |
| Compensación asentada | 4,847 | 3,224 | 1,623 [1,219 a 2,084] |
| Compensación en movimiento | 36,068 | 35,568 | 0,500 [0,357 a 0,653] |

### Ablación dinámica

Se reconstruyeron las dos trayectorias dinámicas de prueba a partir de los datos archivados. Cada intervención mantuvo los offsets soft-L1, las cargas y la cadencia, y puso a cero un solo parámetro de la planta. La referencia usó 7 ms de retardo nominal de la orden y un ancho nominal de holgura de 6 mrad antes del escalado por articulación. Se comprobó que el tratamiento de referencia reproduce las métricas archivadas. Los intervalos remuestrean 10.000 conjuntos de robots emparejados. [Protocolo y resultados de la ablación](../results/full-20261211/ablacion_dinamica/resultado.md) · [Datos y trazabilidad](../results/full-20261211/ablacion_dinamica/results.json)

| Planta con los offsets soft-L1 fijos | RMSE dinámico (mm) | Mejora frente a L2 e IC bootstrap del 95 % (mm) |
| --- | ---: | ---: |
| L2 original | 35,568 | — |
| Retardo de la orden en cero | 33,633 | 1,935 [1,930 a 1,940] |
| Holgura en cero | 34,414 | 1,155 [1,110 a 1,202] |

El retardo tuvo el mayor efecto de los dos mecanismos ensayados. El RMSE residual dependió de la trayectoria. Con el retardo en cero, el error fue de 23,981 mm en la trayectoria punto a punto y de 41,071 mm en la sinusoidal. Las intervenciones estiman efectos dentro de esta planta simulada y pueden interactuar, por lo que su combinación requiere otro ensayo. [Resultados por trayectoria](../results/full-20261211/ablacion_dinamica/resultado.md)

### Selección de poses

El piloto comparó dos presupuestos entre ocho candidatas por robot. La ampliación usó diez candidatas por robot y tres presupuestos de 3, 5 y 7 poses. En las 90 instancias ampliadas, QAOA con profundidad 1 y 128 disparos encontró el mínimo del QUBO en **18 de 90** casos. El mejor de 128 sorteos clásicos factibles lo encontró en **45 de 90**, con una diferencia pareada QAOA menos sorteo de −30 puntos porcentuales (IC bootstrap del 95 % de −40 a −20). Greedy e intercambio local alcanzaron el máximo de logdet en las 90 instancias. Después de ajustar la calibración, los intervalos para la diferencia de RMSE entre QAOA y la referencia D-óptima incluyeron cero para los tres presupuestos. El óptimo de energía, el máximo de información y el error de pose responden a tres preguntas experimentales. [Protocolos, resultados e incertidumbre por presupuesto](../results/full-20261211/quantum/comparacion_a2.md)

### Seguridad e integración

La campaña de seguridad completó 19.200 ensayos de primitivas y 720 sesiones loopback. Las 1.020 decisiones de artefactos coincidieron con lo esperado, con 120 aceptaciones y 900 rechazos. TLS mantuvo la autenticación del servidor con Ed25519 en los grupos X25519 y X25519MLKEM768. Las medianas del handshake fueron de 1,266 y 1,622 ms, respectivamente. [Registro de seguridad](../results/full-20261211/security/run.json) · [Mediciones de transporte](../results/full-20261211/security/transport.json)

En el ensayo integrado, los dos tipos de firma produjeron el mismo RMSE de trayectoria en las 60 comparaciones pareadas por robot y enlace. Se aceptaron 120 renovaciones y se rechazaron 480 actualizaciones inválidas. El RMSE cuasiestático de la trayectoria circular reservada fue 3,849 mm con los parámetros nominales, 1,806 mm con la calibración admitida y 8,497 mm al aplicar el offset alterado en un contrafactual separado. Se incumplieron **21 de 27.000 plazos de despacho** a 100 Hz. Cada condición aportó 9.000 despachos. Hubo 14 incumplimientos en la referencia sin actualizaciones, uno con Ed25519 y seis con ML-DSA-65. El reloj corresponde al planificador de Windows y la propagación de las consignas a un enlace simulado. La distribución observada orienta la evaluación bajo carga en un controlador representativo. [Replays, enlaces y plazos por tratamiento](../results/full-20261211/integrated/runs.json) · [Comparación pareada](../results/full-20261211/integrated/summary.json)

![Comparación física y temporal en 30 robots](../results/full-20261211/integrated/comparison.png)

## Interpretación del piloto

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

Las 30 realizaciones sintéticas comparten una geometría nominal y un diseño de trayectorias, e incluyen las cinco semillas del piloto. Los intervalos bootstrap describen la variación entre robots dentro de ese diseño. El servo, la carga y la metrología se parametrizaron con supuestos de simulación. Medir pose, latencia y dispersión en el manipulador permitiría contrastar esos supuestos. Aer se ejecutó en CPU. OpenSSL y SQLite se midieron en una estación de trabajo. Los 27.000 plazos pertenecen a replays relacionados por robot y tratamiento, y la validez de los plazos en un controlador físico requiere medir el lazo bajo su carga de trabajo. [Protocolo de adquisición física](../docs/physical_validation.md)

Para una pasantía cuya pregunta central siga siendo la exactitud de pose, proponemos **priorizar A2**. El hito decisivo sería reproducir la relación entre criterio de información y RMSE con mediciones físicas, incluso si una heurística clásica gana la comparación. **La opción B** adquiere mayor valor si el laboratorio puede ofrecer un endpoint y un plazo operativo real que permitan probar una hipótesis temporal. La elección institucional y el encaje en el Quantum Stream requieren confirmación de UQTR y Mitacs. [Propuestas, hipótesis y cronogramas](06_mitacs_research_proposal_options.md)
