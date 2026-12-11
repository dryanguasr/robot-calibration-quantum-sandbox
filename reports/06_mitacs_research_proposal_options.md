# Dos opciones para una pasantía de doce semanas

Las propuestas comparten una tarea de grado concreta: alcanzar una pose absoluta conocida con un manipulador de bajo costo. La primera decide qué mediciones adquirir para calibrar; la segunda estudia la distribución y activación de los parámetros después de calibrar. La [evaluación comparativa](05_integrated_comparative_assessment.md) reúne las mediciones de partida.

## A · Selección de poses para calibración robótica mediante optimización híbrida

**Título en inglés** · Hybrid optimization of measurement poses for low-cost robot calibration.

**Pregunta.** Con un presupuesto fijo de mediciones, ¿qué relación hay entre el mínimo del QUBO, la información del diseño original y la exactitud física alcanzada en trayectorias reservadas?

**Hipótesis falsable.** En al menos un régimen de ruido o redundancia definido antes de la prueba, la selección binaria mejora el RMSE mediano de posición frente a la selección aleatoria. La prueba registra también su diferencia pareada frente a greedy e intercambio local. Si el mejor diseño binario empeora frente al aleatorio o la mejora es menor que la incertidumbre metrológica, se informa esa condición.

**Objetivo general.** Cuantificar cuándo una aproximación cuadrática conserva valor experimental para calibrar un brazo de bajo costo. Los objetivos específicos son estimar las sensibilidades y su rango, caracterizar el error de la aproximación respecto al diseño exacto y medir qué parte de la pérdida adicional corresponde al solver.

**Metodología y alcance mínimo.** Fijar subconjunto de parámetros y presupuesto antes de abrir la prueba. Para conjuntos pequeños, enumerar combinaciones factibles y cadenas binarias, calcular la brecha en log-determinante y recalibrar con cada diseño. Comparar aleatorio, greedy, intercambio, enumeración, recocido clásico y QAOA simulado. Publicar el coste de construcción, resolución y evaluación. Ampliar por separado el número de poses, el ruido metrológico y la profundidad del circuito. La referencia experimental es una cadena de mediciones completa por realización de robot.

| Semanas | Actividad | Entrega verificable |
| --- | --- | --- |
| 1–2 | Acordar con el laboratorio el presupuesto de poses, metrología y rango articular. Repetir el piloto base. | Protocolo, modelo de incertidumbre y campaña de referencia |
| 3–4 | Medir ruido, repetibilidad y observabilidad. Construir diseños enumerables. | Datasets y óptimos de referencia |
| 5–6 | Variar el presupuesto de mediciones y la redundancia. Separar error del sustituto y del solver. | Curvas de brecha y códigos de verificación |
| 7–8 | Simular circuitos de distintas profundidades. Medir probabilidad factible, óptima y coste. | Tabla de recursos y comparación pareada |
| 9–10 | Evaluar una geometría medida o reproducir con un instrumento distinto. | Validación externa o límite de transferencia documentado |
| 11–12 | Interpretar diferencias prácticas y publicar el material reproducible acordado con el laboratorio. | Informe, conjunto de datos autorizado y borrador de artículo |

**Riesgos y prueba en UQTR.** Un sustituto cuadrático puede ordenar mal las poses aunque se resuelva exactamente. QAOA en CPU crece exponencialmente con el número de variables. Una prueba física acotada puede comparar dos conjuntos de igual tamaño sobre el mismo brazo, alternando el orden y midiendo los mismos objetivos independientes. La disponibilidad del brazo y del instrumento debe confirmarse.

## B · Activación verificable de calibraciones con firmas poscuánticas

**Título en inglés** · Post-quantum authentication of calibration updates for low-cost robotic manipulators.

**Pregunta.** ¿Qué coste temporal y de comunicación introduce ML-DSA al activar una calibración válida y conservar la anterior ante un artefacto rechazado, para el mismo robot y la misma política operacional?

**Hipótesis falsable.** A igual contenido, política, carga y frecuencia de actualización, las firmas Ed25519 y ML-DSA aceptan las mismas calibraciones válidas y rechazan las mismas modificaciones de los fixtures. El margen de latencia y el presupuesto de plazos incumplidos se fijarán con el controlador anfitrión antes de medir. Cualquier activación indebida o incumplimiento del margen refuta la hipótesis operacional correspondiente.

**Objetivo general.** Medir la viabilidad de verificar actualizaciones de calibración fuera del servo. Los objetivos específicos son separar el coste de firma y persistencia, distinguir la autenticación del artefacto del establecimiento de claves y medir el efecto de la carga concurrente sobre la aplicación de una actualización y el seguimiento.

**Metodología y alcance mínimo.** Firmar el mismo contenido con claves experimentales. Conservar identidad, límites, versión, trayectoria y condiciones iniciales en los tratamientos pareados. Variar de forma independiente firma y grupo negociado del canal. Usar reloj monotónico para latencias y tiempo virtual para el modelo. Registrar colas, tamaños, tasas de rechazo, errores de pose y última calibración activa. Publicar intervalos por sesión o réplica de robot.

| Semanas | Actividad | Entrega verificable |
| --- | --- | --- |
| 1–2 | Inventariar backend, endpoint y gateway. Definir el plazo operativo y la política de actualización. | Protocolo y perfil de la plataforma |
| 3–4 | Repetir microbenchmarks y validar las transacciones de aceptación y rechazo. | Distribuciones de costo y pruebas automatizadas |
| 5–6 | Medir sesiones, reconexión y transferencias locales, anotando autenticación y grupo TLS. | Captura de métricas y configuraciones negociadas |
| 7–8 | Comparar gestión separada y carga concurrente sobre las mismas trayectorias. | Latencias, jitter, plazos incumplidos y errores físicos |
| 9–10 | Medir un gateway o controlador disponible en el laboratorio y repetir las ablaciones. | Comparación equipo–escritorio con incertidumbre |
| 11–12 | Evaluar el margen temporal y la conservación de parámetros válidos. | Demostrador, guía de integración e informe científico |

**Riesgos y prueba en UQTR.** El backend del controlador podría carecer de ML-DSA o de un grupo híbrido compatible. En ese caso se puede situar la validación en un gateway y medir explícitamente qué parte del trayecto queda cubierta. Para estudiar impacto físico, ejecutar la misma secuencia con una calibración admitida y con la última versión válida tras un rechazo. El ensayo de escritorio no establece un plazo de tiempo real en un controlador embebido.

## Decisión institucional

El Globalink Research Award describe movilidad con supervisión de origen y destino y un Quantum Stream. Una propuesta de circuitos simulados o de criptografía poscuántica necesita que la UQTR, la institución de origen y Mitacs confirmen el encaje, las condiciones aplicables y el acceso a las instalaciones. Ninguna de estas propuestas cuenta aquí como postulación aprobada. [Información oficial de Mitacs](https://www.mitacs.ca/our-programs/globalink-research-award/)
