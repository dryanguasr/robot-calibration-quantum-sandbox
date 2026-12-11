# Demos del manipulador 6R

Los videos comparan el mismo robot sintético L2, semilla 20261, con la misma consigna, carga de 0,30 kg y planta a 72 Hz en los dos tratamientos. La animación muestra las poses simuladas a 24 fps. El objetivo aparece en dorado, el robot antes de calibrar en coral y el tratamiento posterior en turquesa. Las distancias se muestran a escala física.

| Video | Qué se compara |
| --- | --- |
| [Figura ocho con cuatro vistas](videos/01_trayectoria_4_vistas.mp4) | Vista isométrica y detalle de la pinza antes y después. El tratamiento posterior suma la calibración soft-L1 y un avance causal de 80 ms sobre la consigna articular. |
| [Pick and place con seis vistas](videos/02_pick_and_place_6_vistas.mp4) | Isométrica, detalle y cámara solidaria con la pinza para cada tratamiento. El tratamiento posterior aplica los offsets soft-L1. |
| [Superposición y curva de error](videos/03_superposicion_trayectoria.mp4) | Siluetas de ambas ejecuciones, esqueleto objetivo, trazas del TCP y error en milímetros. |
| [Comparativa de encuadres](videos/04_comparativa_de_encuadres.mp4) | El mismo tramo de la figura ocho se repite con dos, cuatro y seis cámaras y con superposición. |

[Hoja de comparación en el mismo instante](videos/04_comparativa_de_encuadres.jpg)

## Qué muestra cada encuadre

- **Dos vistas.** Brazo y área de trabajo ocupan más pantalla. Funcionan bien como apertura y en pantallas pequeñas.
- **Cuatro vistas.** Equilibran el contexto del brazo con un acercamiento que permite ver por separado la meta y el centro de la herramienta. Es el formato elegido para la figura ocho.
- **Seis vistas.** La cámara en la pinza aporta una referencia directa para centrado, agarre y depósito. Las isométricas pierden tamaño al compartir la pantalla con seis cámaras. Es el formato elegido para *pick and place*.
- **Superposición.** Resulta más clara para juzgar el desvío, porque las tres trazas comparten ejes, escala y tiempo. Cuando las poses casi coinciden, la curva de error y las marcas del TCP distinguen lo que las siluetas ocultan.

## Medidas de esta realización

En la figura ocho, el RMSE de posición del centro de la herramienta pasó de **15,62 mm** antes de calibrar a **15,38 mm** con la calibración estática y a **7,83 mm** con calibración y avance causal. El avance de 80 ms procede de la selección previa en validación sobre 30 realizaciones L2 y dos trayectorias por robot. [Métricas](videos/metricas_tracking.json) · [Datos de validación del avance](data/selection.json)

En *pick and place* ambas ejecuciones agarraron y depositaron la pieza. El RMSE de posición de la pinza pasó de **11,94 a 11,58 mm** y la distancia horizontal entre el centro final de la pieza y el destino pasó de **2,08 a 2,28 mm**. El objeto se captura con una regla geométrica, viaja unido a la pinza y cae verticalmente al soltarse. Estas medidas corresponden al modelo cinemático y al servo sintéticos, con un agarre idealizado. [Métricas y regla de captura](videos/metricas_pick.json)

## Reproducción

Desde la raíz del clon, con Python 3.10 o posterior y FFmpeg con el codificador `libx264` disponible en el PATH, instala las dependencias y ejecuta el script.

```sh
python -m pip install -e ".[demos]"
python demos/calibracion-6r/video.py
```

Por defecto, la CLI genera los videos y los JSON en `runs/calibration-demos-repro/`. Usa `--out` para indicar otra carpeta o pasa `tracking`, `pick`, `overlay` o `study` para renderizar un subconjunto. El script lee los [offsets de la campaña publicada](../../results/full-20261211/calibration/offsets.json) y la selección de avance incluida junto al controlador. La tipografía depende de las fuentes del sistema y la codificación del MP4 depende de FFmpeg.
