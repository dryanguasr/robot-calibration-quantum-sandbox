# Calibración de manipuladores de bajo costo

Banco experimental en CPU para estudiar la exactitud de un manipulador 6R, el diseño de mediciones de calibración mediante QUBO y la protección de sus parámetros con firmas poscuánticas. La geometría y la instrumentación son sintéticas. El ajuste utiliza el encoder y la metrología externa. La pose física simulada sirve de referencia independiente al evaluar.

## Demos de calibración 6R

Los renders comparan el mismo brazo sintético sin calibración y después del ajuste. En el seguimiento de la figura ocho, el ajuste de offsets con avance causal reduce el RMSE de posición de **15,62 a 7,83 mm**. Con offsets solos resulta **15,38 mm**. La recogida y colocación aplica el ajuste de offsets y ambos ensayos completan el depósito. [Métricas de seguimiento](demos/calibracion-6r/videos/metricas_tracking.json) · [Métricas de recogida y colocación](demos/calibracion-6r/videos/metricas_pick.json)

| Demo | Vistas | Video |
| --- | --- | --- |
| Seguimiento de trayectoria | Cuatro vistas con isométricas y primeros planos | [MP4](demos/calibracion-6r/videos/01_trayectoria_4_vistas.mp4) |
| Recogida y colocación | Seis vistas con isométricas, primeros planos y cámaras en la pinza | [MP4](demos/calibracion-6r/videos/02_pick_and_place_6_vistas.mp4) |
| Superposición de trayectoria | Objetivo y ambas ejecuciones con gráfico de error | [MP4](demos/calibracion-6r/videos/03_superposicion_trayectoria.mp4) |
| Comparativa de encuadres | Dos, cuatro y seis vistas y superposición en el mismo instante | [MP4](demos/calibracion-6r/videos/04_comparativa_de_encuadres.mp4) |

[![Comparación de dos, cuatro y seis vistas y superposición](demos/calibracion-6r/videos/04_comparativa_de_encuadres.jpg)](demos/calibracion-6r/videos/04_comparativa_de_encuadres.jpg)

[Guía para reproducir las demos](demos/calibracion-6r/README.md)

## Empezar

Desde la raíz, en un entorno Python 3.10 o posterior con las dependencias de `pyproject.toml`:

```sh
python -m pip install -e ".[test]"
python -m robot_testbed --help
python -m robot_testbed validate --out runs/validacion
python -m robot_testbed dataset --seed 20261 --severity L2 --out runs/dataset-20261
python -m pytest -q
```

Si el entorno ya tiene NumPy, SciPy y Matplotlib, se puede ejecutar el código directamente. En PowerShell, usar `$env:PYTHONPATH='src'`. En Ubuntu o WSL, usar `export PYTHONPATH=src`. En los comandos se puede sustituir `python` por `python3` o por el intérprete del entorno correspondiente.

## Ejecutar una campaña

```sh
python -m robot_testbed run --profile smoke --out runs/smoke-01
python -m robot_testbed run --profile pilot --out runs/pilot-01
python -m robot_testbed audit --out results
python -m robot_testbed report --out results
```

`run` conserva el estado de cada módulo en `campaign.json` y los archivos en subdirectorios. Usa una carpeta nueva por campaña. El perfil `pilot` usa cinco robots con semillas 20261–20265. El perfil `full` amplía a treinta. La raíz `results/` contiene las ejecuciones de referencia de este proyecto. `audit` coteja las huellas de los datos de entrenamiento, observaciones y consignas de prueba entre módulos. `report` regenera tablas de métricas y un índice con enlaces y huellas de los archivos.

También se puede ejecutar cada módulo por separado:

```sh
python -m robot_testbed simulation --profile pilot --out runs/separado/simulation
python -m robot_testbed calibration --profile pilot --out runs/separado/calibration
python -m robot_testbed quantum --profile pilot --out runs/separado/quantum
python -m robot_testbed security --profile pilot --out runs/separado/security
python -m robot_testbed integrated --profile pilot --out runs/separado/integrated --calibration-dir runs/separado/calibration
```

Para elegir otro intérprete de la misma plataforma para un módulo, la CLI acepta, por ejemplo, `ROBOT_TESTBED_QUANTUM_PYTHON`. El benchmark de seguridad carga la biblioteca nativa OpenSSL y puede seleccionarla con `ROBOT_TESTBED_LIBCRYPTO`. Para reproducir ML-KEM, ML-DSA y el canal híbrido se necesita un backend que efectivamente los ofrezca. El registro distingue biblioteca, primitivas y grupo TLS negociado. [Interfaz de calibración firmada](docs/security_api.md)

Los circuitos de referencia se ejecutaron con Qiskit 2.2.3 y Qiskit Aer 0.17.2 en Ubuntu. Se puede instalar el extra con `python -m pip install -e ".[quantum]"`. El piloto poscuántico cargó OpenSSL 3.5.7 en Windows. [Entorno cuántico](results/quantum/manifest.json) · [Entorno criptográfico](results/security/primitives.json)

## Leer el proyecto

- [Plan y responsabilidades](PLAN.md) y [registro de hitos y pruebas](PROGRESS.md).
- [Piloto de cinco robots](results/index.md), [campaña de treinta robots y ablación dinámica](results/full-20261211/index.md) y [evaluación comparativa](reports/05_integrated_comparative_assessment.md).
- [Resumen para supervisores](reports/resumen_ejecutivo.md), [alternativas de pasantía](reports/06_mitacs_research_proposal_options.md) y [guía para estudiantes](reports/07_student_learning_guide.md).
- [Referencias científicas y estándares](docs/referencias.md). El código utiliza la [licencia MIT del repositorio](LICENSE).

El panel se inicia con `python dashboard/app.py --port 8765` y lee los resultados archivados. Las prácticas se pueden ejecutar con `python notebooks/run_examples.py --verbose`. El benchmark clásico actual también reproduce trayectorias completas. Los valores del ensayo inicial con objetivos asentados y los de esa extensión están identificados por protocolo en el [registro](PROGRESS.md).
