# Calibración firmada y seguimiento de un robot 6R

El experimento pregunta si el robot conserva la compensación obtenida durante la calibración cuando recibe una actualización inválida y cuánto tarda en aplicar una válida mientras se despachan comandos. Un mismo robot L2 y los mismos seis offsets soft-L1 alimentan los tres tratamientos de cada repetición. Las condiciones incluyen despacho en reposo, gestión con Ed25519 y gestión con ML-DSA-65.

## Reproducción

Con el proyecto instalado o con `PYTHONPATH=src` en el entorno, ejecutar desde la raíz con Python, NumPy, SciPy y un backend compatible con ambas firmas. El piloto registrado usó Python 3.14.6, Windows 11 y OpenSSL 3.5.7. La interfaz de seguridad registra un algoritmo ausente en la fila del tratamiento. Los resultados directos de primitivas criptográficas se encuentran en la campaña independiente de seguridad.

```sh
python -m robot_testbed.calibration --profile pilot --out results/calibration
python -m robot_testbed.integrated --profile pilot --out results/integrated --calibration-dir results/calibration
python -m robot_testbed.integrated.figure --out results/integrated
python -m unittest discover -s tests -p test_integrated.py
```

Los perfiles `smoke`, `pilot` y `full` usan 1, 5 y 30 realizaciones desde la semilla 20261. El directorio de calibración debe contener el ajuste convergido de todos los robots del perfil. Se comprueban los offsets contra el registro de soft-L1 y el identificador del robot proviene de la trayectoria. Cada artefacto cita el hash de las filas de entrenamiento empleadas por la calibración. Las claves residen en memoria y cada ensayo utiliza un almacén SQLite temporal independiente.

La campaña carga las consignas reservadas desde `simulation/datasets/<semilla>/observed.npz`, junto al directorio de calibración. Se puede elegir otra carpeta con `--simulation-dir`. Al usar esos archivos comprueba el hash de las observaciones de entrenamiento y registra el SHA-256 de las consignas de la trayectoria de prueba. Si falta un archivo, el simulador reconstruye los datos de la semilla y la fila de resultados registra `trajectory_source=regenerated` y la coincidencia del hash de entrenamiento. Para comparaciones entre sistemas operativos conviene conservar los archivos NPZ, ya que el redondeo de la cinemática inversa depende de las bibliotecas numéricas.

## Protocolo

1. Seleccionar el primer grupo de prueba en orden lexicográfico y comprobar que sus grupos están separados de entrenamiento y validación. El grupo usado fue `p3-cartesian_circle`. Las poses objetivo se calculan por cinemática nominal a partir de sus consignas. Se ejecutan en la planta cuasiestática tres series completas con la misma historia de movimientos y carga de 0,3 kg. La primera usa consignas nominales, la segunda resta los offsets estimados y la tercera modifica en 0,025 rad el primer offset del vector estimado. Esta tercera ejecución mide el efecto físico hipotético de aceptar el archivo alterado.
2. Iniciar el receptor con el artefacto correctamente firmado y recuperar los offsets de su almacén para compensar los comandos. Preparar las firmas fuera del despacho. Al arrancar el replay, un hilo de gestión procesa cinco fixtures. Comprueba el rechazo de un cambio en rango después de la firma, de un archivo válido para otro robot y de uno firmado con un parámetro de 0,30 rad. Renueva la misma calibración con versión 2 y comprueba el rechazo de su duplicado. El resultado incluye la decisión, el motivo y el tiempo de `apply` para cada caso. El control continúa usando su calibración activa durante estas operaciones.
3. Recorrer con un polinomio cúbico el primer segmento móvil de la trayectoria de prueba. El despachador usa reloj monotónico, periodo de 10 ms y telemetría a 25 Hz por defecto. Se pueden cambiar con `--control-hz` y `--telemetry-hz`. Registra la latencia de despertar respecto a cada liberación absoluta y cuenta una falta si el despacho finaliza después de la siguiente liberación. Los controles `idle` reproducen la carga del despachador sin actualizaciones. El orden de los tres tratamientos cambia según la semilla.
4. Entregar los comandos según un enlace FIFO en tiempo virtual. El enlace local simula 96 B, 10 Mbit/s, 0,2 ms de retardo y ±0,1 ms de jitter. El enlace limitado usa 1024 B, 512 kbit/s, 3 ms y ±1 ms. El primer comando está precargado. La planta dinámica reproduce después las consignas efectivamente entregadas con su modelo de servo, holgura y geometría L2. Se registra RMSE articular en grados, RMSE de posición del TCP en milímetros y error geodésico de orientación en grados.

## Resultados del piloto

| Magnitud | Resultado |
|---|---:|
| Robots L2 independientes | 5 |
| Replays temporizados | 30 |
| Renovaciones válidas aceptadas | 20/20 |
| Archivos inválidos y duplicados rechazados | 80/80 |
| Trayectorias de prueba con SHA-256 igual al NPZ guardado | 5/5 |
| Huellas de entrenamiento iguales a la campaña clásica | 5/5 |
| Despachos que excedieron su plazo | 0/1500 |
| RMSE medio de posición cuasiestática con consignas nominales | 3,378 mm |
| RMSE medio con calibración verificada | 1,509 mm |
| RMSE medio si se aplican los offsets alterados en simulación aparte | 8,209 mm |
| Diferencia pareada de RMSE entre las dos firmas | 0 mm |

La red limitada acumuló una antigüedad p95 simulada de 190 ms frente a 10 ms en el enlace local. El RMSE dinámico medio fue de 2,11 mm y 1,60 mm, respectivamente. La verificación y el rechazo conservaron los parámetros de la corrección física. Ambas firmas proporcionaron la misma trayectoria compensada en el modelo.

En el enlace local, la mediana por robot de la latencia de aplicación de la renovación válida fue de 8,002 ms con Ed25519 y 10,822 ms con ML-DSA-65. Cada robot aportó una renovación por condición.

![RMSE por robot y tiempo de aplicación de la renovación válida](../results/integrated/comparison.png)

`runs.json` conserva observaciones individuales. `summary.json` presenta diferencias pareadas ML-DSA-65 menos Ed25519, con un intervalo bootstrap percentil para la media, 2000 remuestreos sobre robots y una estimación por condición de enlace. `manifest.json` registra configuración, versiones y hashes. Se realizaron 50 despachos por replay en el piloto. Los tiempos incluyen planificador de Windows, verificación, validación y transacción SQLite local. El enlace FIFO es simulado, la verificación usa OpenSSL real y la planta dinámica se calcula fuera del cronometraje. Por ello, los deadlines corresponden al despachador. Medir plazos del controlador completo, TLS con reconexiones bajo carga y comportamiento en un controlador embebido requiere experimentos adicionales.
