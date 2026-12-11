# Optimización binaria de la calibración y la selección de poses

## Resumen

Con 24 mediciones por robot y cinco realizaciones sintéticas, el RMSE físico mediano en el 6R pasó de 3,915 mm sin calibrar a 2,597 mm con TRF y a 2,633 mm con QAOA. La enumeración exacta de la misma rejilla también obtuvo una mediana de 2,633 mm. En selección de poses, la aproximación cuadrática encontró el diseño D-óptimo en ocho de diez instancias al resolverla exactamente. QAOA con 128 shots encontró el mínimo del QUBO en cuatro de diez. Una referencia clásica que escogía el mejor de 128 diseños factibles aleatorios lo encontró en nueve de diez. El piloto identifica como pregunta abierta si conservar el orden de los diseños por información mejora realmente la exactitud en un robot con efectos mecánicos dependientes de la trayectoria.

## Preguntas e hipótesis

A1 pregunta cuánta exactitud se pierde al representar dos offsets angulares con seis bits y cuánta pérdida adicional introduce el solver. La hipótesis es que reducir progresivamente el intervalo de los offsets permite acercarse a una estimación continua. A2 pregunta si una aproximación cuadrática a la D-optimalidad elige poses que mejoran la predicción física fuera de muestra. La hipótesis es que el diseño de menor energía conserva suficiente información del criterio original para producir errores comparables con la enumeración directa de diseños. El presupuesto de medición es fijo dentro de cada comparación.

## Identificación paramétrica A1

Los dos robots estiman los offsets de las articulaciones 1 y 2 mediante la posición del TCP. El modelo planar tiene eslabones de 0,28 y 0,20 m. Cada semilla genera 12 trayectorias sinusoidales de 26 muestras, con ocho trayectorias para entrenamiento, dos para validación y dos para prueba. El robot físico simulado agrega offsets uniformes en ±0,035 rad, flexión dependiente de la pose y ruido de encoder de 0,0004 rad. La metrología cartesiana añade ruido de 0,3 mm por componente. El modelo de ajuste conserva únicamente dos offsets constantes. Para el 6R se usa el simulador compartido bajo severidad L2.

Se sortean 24 filas válidas de entrenamiento, repartidas entre trayectorias. Todos los métodos comienzan en los mismos offsets nulos y reciben esas mismas filas. Las singularidades de la sensibilidad se comprueban en entrenamiento. El algoritmo usa residuos cartesianos en metros y diferencias centrales con perturbación de 10⁻⁶ rad. Dividir el residuo apilado y el jacobiano por la raíz del número de poses expresa el coste en m² por pose.

Sean $r$ el residuo normalizado, $J$ la sensibilidad, $\lambda=10^{-8}$ m²/rad², $A=[J;\sqrt{\lambda}I]$ la matriz aumentada y $t=[r;0]$. El incremento es $\delta=a+Bz$. Para cada parámetro se usan los pesos $h(1,2,4)$ y $a=-4h$. Con $D=AB$ y $u=t-Aa$, la energía es

$$E(z)=z^T D^T D z-2u^T D z+u^Tu.$$

La caja admite los ocho niveles de $-4h$ a $3h$, incluido cero. El piloto usa cuatro rondas con $h$ de 0,020, 0,010, 0,005 y 0,0025 rad. Se decodifica la propuesta y se acepta únicamente si reduce el residuo cartesiano original de entrenamiento. Cada ronda vuelve a linealizar alrededor de los últimos offsets aceptados. Los bits ya imponen la caja. El término de Tikhonov penaliza la magnitud de la *corrección* en el subproblema lineal.

La primera linealización es idéntica para todos los solvers. Guardamos el óptimo continuo libre, el continuo restringido a la caja, el de la rejilla enumerada y la solución muestreada. Sus diferencias consecutivas separan recorte, discretización y error del solver. Después de la primera ronda las trayectorias de optimización pueden divergir. La SVD da un paso continuo, Gauss–Newton itera hasta 12 veces y LM y TRF tienen hasta 12 evaluaciones de la función según SciPy. TRF limita los offsets a ±0,15 rad. El fichero por realización registra llamadas al modelo, criterio de parada, aceptación y correcciones.

## Selección de poses A2

Cada semilla define ocho candidatas del entrenamiento, repartidas entre trayectorias y comunes a todos los métodos. Se reciben sus encoders y la máscara de disponibilidad de metrología. El selector usa la sensibilidad nominal evaluada en los encoders. El ajuste posterior recibe exactamente tres o cinco mediciones cartesianas según el presupuesto. Ajusta los offsets de las primeras tres articulaciones con TRF, valores iniciales cero, límites de ±8° y hasta 100 evaluaciones. Las mismas ocho trayectorias reservadas puntúan todos los diseños de la realización. Se informa el RMSE de la norma euclídea del error de posición y el RMSE del ángulo de la rotación relativa en SO(3), frente a metrología y frente a la pose física sintética. Estos son errores de predicción para un encoder dado. La compensación de comandos requiere un experimento de ejecución independiente.

Para la candidata $i$, $H_i=J_i^TJ_i$ después de escalar los offsets a unidades de un grado y las posiciones a unidades de un milímetro. Este último valor representa una incertidumbre isotrópica supuesta para el diseño. La información regularizada es $F=0,01 I+\sum_i z_i H_i$, con logaritmo natural. La referencia D-optimal enumera los 56 diseños factibles de cada presupuesto.

Se aproxima $\log\det F$ por una expansión de segundo orden alrededor de la combinación fraccional $z_i=k/N$. Si $LL^T=\bar F$, $C_i=L^{-1}H_iL^{-T}$ y $U=\sum_i(z_i-k/N) C_i$, el criterio cuadrático es

$$g(z)=\log\det\bar F+\operatorname{tr}U-\tfrac12\operatorname{tr}(U^2).$$

El término cruzado $\operatorname{tr}(C_i C_j)$ representa redundancia entre sensibilidades. La energía binaria es $-g(z)+P(\sum_i z_i-k)^2$. Para la matriz simétrica $Q$ y el término lineal $c$ del coste sin penalización, una cota del cambio por voltear un bit es $L_b=\max_i(|c_i+Q_{ii}|+2\sum_{j\ne i}|Q_{ij}|)$. Con $P=1,05L_b$, todo estado con cardinalidad incorrecta admite un cambio hacia $k$ que reduce la energía. Se comprueba también qué ocurre con factores 0, 0,05 y 4,0. Para cada factor se conserva la mejor muestra en bruto y la fracción de visitas o muestras factibles.

Las referencias incluyen sorteo uniforme de un diseño, mejor energía entre 128 diseños uniformes factibles, incorporación greedy, intercambio local desde el diseño aleatorio, enumeración directa de logdet y enumeración del QUBO. El recocido de Metropolis usa propuestas de un bit y enfriamiento geométrico. QAOA emplea la misma penalización. Ambos conservan la mejor muestra factible encontrada y registran un fallo si ninguna satisface la cardinalidad. El análisis contrasta las dos funciones de diseño en **todas** las combinaciones factibles. La energía, el logdet y el error físico tras calibrar tienen unidades e interpretaciones distintas.

## Circuitos y coste

Para el QUBO escrito con términos lineales efectivos $d_i$ y términos por pares $v_{ij}z_iz_j$ con $i<j$, se sustituye $z_i=(1-Z_i)/2$. Los acoplamientos Ising son $v_{ij}/4$ y los campos son $-d_i/2-\sum_{j\ne i}v_{ij}/4$ (coeficiente del par sin importar su orden). La constante solo produce una fase global. Las amplitudes de los campos y acoplamientos se dividen por su máximo absoluto para acondicionar los ángulos.

Un Hadamard en cada qubit prepara la superposición uniforme. Cada capa alterna rotaciones RZ y RZZ de coste con una RX por qubit para el mezclador transversal. COBYLA minimiza la energía esperada calculada a partir del vector de estado ideal. Una ejecución del circuito con medición genera los shots finales. El solver selecciona la mejor cadena muestreada según la energía. La probabilidad ideal por shot, la frecuencia empírica y la brecha de la mejor cadena se conservan por separado. Las profundidades y compuertas se cuentan en el circuito lógico, antes de cualquier mapeo a un dispositivo.

En A1 cada ronda enumera 64 estados, evalúa 64 estados/propuestas en el recocido o usa hasta 64 expectativas y 64 shots finales con QAOA. En A2 hay 256 cadenas, el recocido usa 32 estados/propuestas y QAOA hasta 32 expectativas más 128 shots. La referencia de muestreo clásico factible consume también 128 extracciones. Las unidades de trabajo y su coste por evaluación difieren. La ablación de profundidad mantiene $N=8$, $k=3$, la primera semilla, un máximo de 32 expectativas y compara $p=1,2,3$ con 128 y 512 shots.

Se archivan por separado preparación, construcción, solver y posprocesamiento. El tiempo de generación del dataset es común y figura en el manifiesto. El pico RSS es un máximo acumulado del proceso en WSL. Un vector de estado complejo de doble precisión requiere $16\cdot2^n$ bytes, aparte de estados binarios enumerados, operadores, probabilidades y espacio de trabajo del backend. En A1, $n$ es el producto de parámetros y bits por parámetro. En A2, $n=N$ y una penalización de cardinalidad puede conectar cada par de candidatas. Así, 24 qubits exigirían 256 MiB solo para las amplitudes y 36 qubits exigirían 1 TiB. Esta implementación limita sus rutinas exhaustivas a 16 qubits.

## Resultados del piloto

Las semillas 20261–20265 aportan cinco robots independientes. En el 2R hay 52 posiciones de prueba por robot. En el 6R quedan 193–201 filas de prueba utilizables por realización. En cada método el RMSE se calcula primero dentro de cada realización. El resumen incluye media, desviación estándar muestral, mediana, cuartiles y diferencias emparejadas por semilla. Los intervalos son percentiles de 5.000 remuestreos de **robots completos** con semilla fija. Con cinco unidades constituyen descripciones exploratorias y su precisión es limitada. [Resumen por método y pares](../results/quantum/summary.json).

### A1. Error final y origen de las brechas

| Estimador | RMSE físico mediano 2R (mm) | RMSE físico mediano 6R (mm) | RMSE frente a metrología mediano 6R (mm) |
|---|---:|---:|---:|
| Nominal | 6,008 | 3,915 | 3,925 |
| SVD, un paso | 0,457 | 2,598 | 2,659 |
| Gauss–Newton | 0,447 | 2,597 | 2,659 |
| LM | 0,447 | 2,597 | 2,659 |
| TRF | 0,447 | 2,597 | 2,659 |
| QUBO exacto | 0,578 | 2,633 | 2,659 |
| Recocido simulado clásico | 0,603 | 2,768 | 2,819 |
| QAOA p=1 | 0,653 | 2,633 | 2,659 |

En el primer QUBO, la caja incluyó el óptimo continuo en las diez realizaciones. La discretización introdujo una brecha mediana de 3,39 × 10⁻⁶ m² en 2R y 1,09 × 10⁻⁵ m² en 6R. Sobre esa misma rejilla, QAOA recuperó el mínimo exacto en cuatro de cinco robots 2R y en los cinco robots 6R. El recocido clásico lo recuperó en tres y dos, respectivamente. Tras las cuatro rondas, la diferencia media pareada del RMSE físico QAOA menos TRF fue +0,120 mm en 2R (IC 95 % de +0,055 a +0,186) y +0,118 mm en 6R (de +0,024 a +0,215). La igualdad de medianas del exacto y QAOA en 6R oculta diferencias por realización. COBYLA agotó el límite de 64 evaluaciones en 17 de las 40 rondas QAOA y se conservó el mejor valor esperado visitado. [Ajustes, brechas e historias por semilla](../results/quantum/a1_identification.json).

### A2. Presupuesto de metrología y diseño

La tabla recoge **medias entre los cinco robots**. La brecha en logdet es la diferencia entre el máximo enumerado y el diseño elegido. Para $k=3$ y $k=5$, cada grupo de ocho tratamientos consumió exactamente ese número de observaciones por ajuste. Fueron factibles los 80 diseños finales.

| Selección | RMSE físico, k=3 (mm) | Brecha logdet, k=3 | RMSE físico, k=5 (mm) | Brecha logdet, k=5 |
|---|---:|---:|---:|---:|
| Un diseño aleatorio | 2,824 | 0,649 | 2,590 | 0,336 |
| Mejor de 128 diseños uniformes factibles | 2,842 | 0,038 | 2,760 | 0,000 |
| Greedy D | 2,775 | 0,000 | 2,760 | 0,000 |
| Intercambio local D | 2,775 | 0,000 | 2,760 | 0,000 |
| D-óptimo enumerado | 2,775 | 0,000 | 2,760 | 0,000 |
| QUBO exacto | 2,830 | 0,005 | 2,760 | 0,000 |
| Recocido simulado clásico | 3,003 | 0,379 | 2,642 | 0,162 |
| QAOA p=1, 128 shots | 2,931 | 0,068 | 2,638 | 0,011 |

En los 56 diseños de cada instancia, la correlación de Spearman entre el criterio cuadrático y el logdet fue de 0,9929 a 0,9999. El mínimo del QUBO perdió 0,0104 y 0,0164 unidades logdet en dos instancias de tres poses. En las otras ocho coincidió con el máximo de información. Greedy y el intercambio local alcanzaron el máximo en las diez. Todos los diseños D-óptimos tuvieron rango tres incluso sin regularización. Para $k=3$, el RMSE angular físico mediano fue 0,644° con QAOA y 0,646° con D enumerado. Para $k=5$ fue 0,669° y 0,671°, respectivamente. [Candidatas, coeficientes y métricas de los 80 diseños](../results/quantum/a2_selection.json).

La diferencia media pareada de RMSE físico de QAOA menos D enumerado fue **+0,156 mm** con tres poses (IC 95 % de +0,031 a +0,290) y **−0,122 mm** con cinco (de −0,369 a +0,002). El diseño D-óptimo favorece la precisión de la estimación bajo un modelo local. Los offsets constantes explican solo una parte de la transmisión y del sensado L2. Así, el orden por logdet puede diferir del obtenido al evaluar posiciones en otras trayectorias. El sorteo uniforme simple con cinco poses ilustra esta discrepancia.

![RMSE físico por robot en A1 y diferencia pareada frente al diseño D-óptimo en A2](../results/quantum/pilot_comparison.png)

Los puntos de los dos primeros paneles representan robots y las barras horizontales sus medianas. En el tercero, los puntos son diferencias medias pareadas y las barras muestran el intervalo bootstrap. Una diferencia positiva indica mayor error que el diseño D-óptimo.

### Penalización, profundidad y probabilidad de éxito

En el barrido de penalización, el mínimo global irrestricto incumplió la cardinalidad en las diez instancias para $P/L_b=0$ y 0,05. Con 1,05 y 4 la cumplió en todas. Para el valor principal 1,05, la fracción empírica de shots QAOA factibles fue 23,28 % con $k=3$ y 22,03 % con $k=5$. Una cadena uniforme sin restricción presenta cardinalidad correcta el 21,875 % de las veces en ambos casos. El aumento de la penalización a 4 elevó la primera fracción a 26,88 % y redujo la segunda a 21,41 %. Las cuarenta optimizaciones de ángulos del barrido de A2 agotaron sus 32 evaluaciones. Se conservaron sus distribuciones y resultados.

La ablación de profundidad usa la instancia 20261, $k=3$, el mismo límite de evaluaciones y un óptimo único. Los gaps se expresan en las unidades de la energía del QUBO.

| p | Profundidad lógica | Compuertas totales / RZZ | P ideal de factibilidad | P ideal del óptimo por shot | Gap, 128 shots | Gap, 512 shots |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 16 | 52 / 28 | 21,88 % | 0,391 % | 0,1249 | 0 |
| 2 | 26 | 96 / 56 | 29,54 % | 0,534 % | 0,1249 | 0,0896 |
| 3 | 36 | 140 / 84 | 32,66 % | 0,647 % | 0,0896 | 0 |

La energía tiene 36 términos Ising no constantes. Para $p=3$, la probabilidad de obtener el óptimo al menos una vez en 128 shots independientes es 56,45 %. Una extracción uniforme entre los 56 diseños factibles ya tiene probabilidad 1/56 por intento y 90,04 % de éxito en 128 intentos. La diferencia entre superficies de muestreo importa para interpretar el mejor bitstring observado. Los niveles de profundidad describen una sola instancia. El entrenamiento de ángulos evaluó expectativas exactas, por lo que la cantidad de shots afecta únicamente la lectura final. [Ablación completa y conteo de compuertas](../results/quantum/qaoa_depth.json).

### Coste observado en CPU

La campaña registrada como `39987614-ba2f-4893-99ee-5b774ce83170` tardó **18,36 s** en WSL2 con un Intel Core i7-13620H. Se fijó un hilo para Aer, OpenMP y las bibliotecas BLAS. Los resultados contienen 40 rondas QAOA en A1, 40 configuraciones QAOA de cardinalidad y penalización en A2 y seis corridas en la ablación de profundidad. El pico RSS observado dentro de estas corridas fue **135,0 MiB** para el proceso completo. El vector de ocho qubits requiere 4.096 bytes para sus amplitudes.

En A1, las medianas de tiempo total en 6R fueron 7,75 ms para TRF, 8,91 ms para la enumeración de las cuatro rejillas y 625,69 ms para las cuatro rondas QAOA. En 2R fueron 2,49, 2,44 y 634,40 ms, respectivamente. Los diagnósticos de referencia del primer QUBO se cronometraron aparte del tratamiento. La generación del juego planar también precede al cronometraje por método.

| A2, mediana en 10 instancias (ms) | Preparación | Construcción QUBO | Solver | Ajuste y evaluación | Total |
|---|---:|---:|---:|---:|---:|
| D-óptimo enumerado | 5,47 | — | 0,92 | 24,30 | 29,91 |
| Mejor de 128 diseños factibles | 5,47 | 0,26 | 2,21 | 25,01 | 33,77 |
| QUBO exacto | 5,47 | 0,26 | 0,28 | 24,52 | 29,53 |
| QAOA p=1 | 5,47 | 0,26 | 108,00 | 22,12 | 134,62 |

La preparación comprende el conjunto de candidatas y sus jacobianos. El posprocesamiento incluye los criterios del diseño, el ajuste y la evaluación en las trayectorias reservadas. La mediana del total se calcula sobre las sumas de cada instancia. Enumerar 256 energías vectorizadas resultó barato en estas instancias y calibrar las poses seleccionadas consumió más tiempo que valorar los diseños clásicos. La proporción cambiará con el tamaño del conjunto y con el coste de adquirir poses físicas. [Registro A1](../results/quantum/a1_identification.json) · [Registro A2](../results/quantum/a2_selection.json) · [Entorno y tiempo total](../results/quantum/manifest.json).

## Limitaciones y siguiente experimento

El piloto usa circuitos ideales en CPU y una enumeración exhaustiva que cabe en memoria. No hubo QPU, modelo de ruido de puertas ni dinámica de recocido cuántico. El recocido ejecutado fue un algoritmo clásico de Metropolis. Estos tiempos miden el coste local del software. Cinco semillas, un conjunto de candidatas por robot y una sola semilla de inicialización por tratamiento limitan la extrapolación estadística. La disponibilidad del instrumento se conoce antes de seleccionar las poses. Las candidatas que requirieran intentos fallidos de adquisición en un brazo físico podrían elevar el coste real de obtener $k$ observaciones.

Para el siguiente estudio conviene separar variabilidad de fabricación, sorteo de candidatas e inicialización del solver con semillas independientes y repeticiones anidadas. El perfil `full` está configurado para 30 robots, diez candidatas y presupuestos de tres, cinco y siete poses. Permitiría comprobar si persiste la diferencia entre información y error final, comparar con intercambio a mayor escala y estudiar un mezclador que conserve la cardinalidad. Una medición independiente de posición, ruido anisotrópico y sentido de aproximación en el brazo físico serviría para validar los supuestos de A2.

## Reproducción y archivos

El manifiesto registra el ejecutable, versiones, procesador, memoria asignada a WSL, revisión base de Git, huellas SHA-256 de los módulos y de los datos, grupos y tiempos por semilla. La rama se implementó sobre una copia de trabajo compartida. Para reproducir el cálculo deben conservarse los archivos del proyecto además del identificador de la revisión base. [Manifiesto del piloto](../results/quantum/manifest.json).

Dentro de Ubuntu 24.04, desde la raíz del repositorio, se ejecutó el siguiente comando. El entorno virtual en el sistema de archivos Linux reduce el tiempo de importación. Qiskit 2.2.3 y Qiskit Aer 0.17.2 se instalaron con sus distribuciones de PyPI para CPU, ambas con licencia Apache 2.0. La ejecución usó Python 3.12.3, NumPy 1.26.4, SciPy 1.11.4 y Matplotlib 3.6.3. Los registros de A1, A2 y profundidad identifican el backend efectivo como `qiskit_aer`.

```bash
env PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  /tmp/robot-testbed-quantum-cpu/bin/python -m robot_testbed.quantum \
  --profile pilot --out results/quantum
```

La misma instalación está disponible localmente como `.venv-quantum/bin/python`. En otro equipo con NumPy, SciPy, Matplotlib, pytest y soporte para entornos virtuales, se puede preparar una copia con `python3 -m venv --system-site-packages .venv-quantum` y `.venv-quantum/bin/python -m pip install qiskit==2.2.3 qiskit-aer==0.17.2`. La ejecución posterior es local. Si falta Aer, la CLI utiliza un simulador de vector de estado en NumPy y registra el backend y el motivo en cada resultado de QAOA.

Las **18 pruebas de la rama** pasaron en el entorno Aer. Comprueban la igualdad de energía en todas las cadenas de instancias pequeñas, la transformación Ising, el circuito frente a una construcción matricial independiente, la lectura de bits, los presupuestos, la factibilidad y el aislamiento de las trayectorias. El siguiente comando las vuelve a ejecutar.

```bash
PYTHONPATH=src OPENBLAS_NUM_THREADS=1 .venv-quantum/bin/python -m pytest -q tests/test_quantum*.py
```

## Antecedentes

Farhi, Goldstone y Gutmann introdujeron el ansatz alternante para optimización combinatoria. Aquí se minimiza un Hamiltoniano Ising derivado de cada conjunto de observaciones. La documentación de Aer describe la simulación por vector de estado y la medición en CPU. [Artículo sobre QAOA](https://arxiv.org/abs/1411.4028) · [AerSimulator](https://qiskit.github.io/qiskit-aer/stubs/qiskit_aer.AerSimulator.html).

Venkatesh y colaboradores estudian el refinamiento iterativo de mínimos cuadrados lineales discretizados y su ejecución por recocido. A1 adapta la idea a una FK no lineal mediante relinealización y aceptación cartesiana. La garantía de convergencia del trabajo original presupone condiciones distintas. El trabajo de Salloum y colaboradores estudia cinemática inversa planar con D-Wave y aporta un antecedente para discretizar problemas robóticos. [Mínimos cuadrados iterativos](https://www.sciencedirect.com/science/article/pii/S1877750326000323) · [Cinemática inversa con recocido cuántico](https://www.nature.com/articles/s41598-025-34346-z).

La referencia combinatoria de A2 sigue la formulación de diseño D-optimal y los métodos de intercambio. La expansión local, su contraste exhaustivo y el ajuste de offsets pertenecen a este banco experimental. [Madan et al., *Combinatorial Algorithms for Optimal Design*](https://proceedings.mlr.press/v99/madan19a.html).
