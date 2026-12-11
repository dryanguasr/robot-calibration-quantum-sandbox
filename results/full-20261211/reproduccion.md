# Campaña ampliada de calibración

Se utilizaron las 30 semillas 20261–20290. Los datos L2 se archivan una vez y se usan para la calibración y el replay integrado. La campaña QAOA existente se copia como evidencia y se coteja con las observaciones archivadas.

## Simulación, calibración y QAOA

Desde la raíz en Ubuntu 24.04 con NumPy, SciPy y Matplotlib del sistema y el entorno local Aer para QAOA, repetir en una carpeta nueva:

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
run_dir=runs/full-repeticion
python3 -m robot_testbed.simulation --profile full --out "$run_dir/simulation"
python3 -m robot_testbed.calibration --profile full --simulation-dir "$run_dir/simulation" --out "$run_dir/calibration"
.venv-quantum/bin/python -m robot_testbed.quantum --profile full --out "$run_dir/quantum"
```

## Seguridad, replay y auditoría

Desde la misma raíz en PowerShell con Python de Windows, NumPy, SciPy, Matplotlib y OpenSSL 3.5 compatible. La carpeta `.mplconfig` se usa como caché local de figuras. Se ejecutan los relojes de seguridad e integración sucesivamente.

```powershell
$env:PYTHONPATH = 'src'
$env:MPLCONFIGDIR = Join-Path (Get-Location) '.mplconfig'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$runDir = 'runs/full-repeticion'
python -m robot_testbed.security --profile full --out "$runDir/security"
python -m robot_testbed.integrated --profile full --simulation-dir "$runDir/simulation" --calibration-dir "$runDir/calibration" --out "$runDir/integrated"
python -m robot_testbed.integrated.figure --out "$runDir/integrated"
python -m robot_testbed audit --out "$runDir"
python -m robot_testbed report --out "$runDir"
```

El orden de ejecución de los pasos anteriores permite respetar las dependencias y comparar los parámetros de entrenamiento firmados con el conjunto L2. Los resultados de posición y orientación corresponden a la planta virtual. El cronometraje del ensayo integrado corresponde al despacho de comandos y a la verificación en Windows. Las renovaciones válidas usan los mismos offsets, así que comparan el costo de la verificación de la actualización y la preservación de la trayectoria.

## Ablación de la planta dinámica

Conserva los ajustes y las consignas de la campaña. Cambia el retardo de la orden y la holgura en ensayos separados. [Comando, resultados e interpretación](ablacion_dinamica/resultado.md)

Para reproducir la ablación a partir de los datos publicados, usa una copia en una ruta de trabajo nueva. El script escribe `results.json` y `resultado.md` junto a sí mismo.

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p runs
run_dir=$(mktemp -d runs/ablacion-repeticion.XXXXXXXX)
cp -R results/full-20261211/{simulation,calibration,ablacion_dinamica} "$run_dir/"
python3 "$run_dir/ablacion_dinamica/run.py"
```
