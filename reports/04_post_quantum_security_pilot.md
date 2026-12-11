# Seguridad poscuántica de calibraciones de un manipulador 6R

## Resumen

El receptor aceptó **20 de 20 actualizaciones válidas** y conservó los últimos parámetros válidos en **150 de 150 casos de rechazo**. Al transmitir las calibraciones por TLS, las cuatro combinaciones de acuerdo de claves y firma también preservaron la versión activa al recibir un sobre alterado. Cambiar de Ed25519 a ML-DSA-65 aumentó la firma de **64 a 3309 bytes**. Cambiar exclusivamente el grupo TLS de X25519 a X25519MLKEM768 aumentó los bytes del handshake completo de **866 a 3130**. La autenticación del servidor fue Ed25519 en ambos canales.

Las mediciones corresponden a un ordenador Windows, dos hilos comunicados por TCP en loopback y OpenSSL nativo. Son evidencia de viabilidad en un equipo de supervisión. La respuesta mecánica del manipulador y la exactitud sobre trayectorias corresponden al benchmark integrado.

## Preguntas e hipótesis

1. ¿Puede el receptor distinguir una modificación posterior a la firma de una calibración auténtica pero físicamente inadmisible? El criterio de éxito fue rechazar cada caso por el control previsto y conservar tanto los parámetros como la versión anterior.
2. ¿Cuánto cuesta cambiar la firma del archivo manteniendo idénticos los seis offsets? Se esperaba una firma ML-DSA-65 más grande y costosa de producir. Se midieron por separado generación, firma, verificación y aplicación con persistencia.
3. ¿Qué costo introduce el acuerdo híbrido cuando se conserva el resto del canal? Se esperaba un handshake mayor. El RTT establecido se midió con la misma suite AEAD y el mismo volumen útil en cada tratamiento.

## Qué protege el experimento

Para el documento de parámetros (P), se firma la secuencia `dominio || 0x00 || algoritmo || 0x00 || JSON(P)`. El dominio es `robot-testbed.calibration.v1`. La serialización del emisor y del receptor usa claves ordenadas, ASCII escapado, números finitos y separadores fijos de Python. El receptor rechaza claves JSON duplicadas. Esta convención es interoperable con los ejemplos de la API Python. Implementaciones en otros lenguajes deben reproducir exactamente los bytes, incluido el formato numérico. El digest de la calibración es SHA-256 del JSON canónico de (P). [Interfaz de integración](../docs/security_api.md)

La condición de activación reúne firma válida bajo una clave y algoritmo autorizados, robot y modelo coincidentes, parámetros dentro de rango, versión sucesora y digest correcto del predecesor. La primera versión es 1 y carece de predecesor. El ensayo con caducidad comprueba también que el timestamp firmado esté entre el instante de recepción y los 60 s anteriores. Un firmante autorizado puede equivocarse en la metrología. Los límites comprobados son supuestos sintéticos y la exactitud requiere validación robótica independiente.

El registro incluye robot, modelo, identificador y versión de calibración, seis offsets en radianes, correcciones opcionales del TCP y de holgura, unidades, dataset y su hash, estimador, métricas opcionales, instante, responsable y hash anterior. La política admite offsets de ±0,15 rad, correcciones cartesianas por componente de ±0,025 m y magnitudes de holgura entre 0 y 0,05 rad por eje. La firma vincula el hash declarado del dataset. Comprobar su procedencia exige disponer también del dataset y contrastar sus bytes.

El almacén SQLite serializa las decisiones de activación con `BEGIN IMMEDIATE` y `synchronous=FULL`. El receptor publica juntos el estado y el evento de aceptación al confirmar la transacción. Un rechazo registra el motivo y mantiene la calibración activa. Durante el arranque, un almacén nuevo devuelve `None` hasta la primera aceptación. Las pruebas incluyeron dos procesos que proponían sucesoras de la misma versión y un fallo inducido al escribir la auditoría. [Implementación](../src/robot_testbed/security/artifacts.py) · [Pruebas del receptor](../tests/test_security_artifacts.py) · [Transacciones atómicas en SQLite](https://www.sqlite.org/atomiccommit.html)

ML-KEM establece un secreto por encapsulación y decapsulación. Para cada par se compararon los secretos en memoria. X25519 se evaluó derivando en ambos extremos. ML-DSA y Ed25519 se evaluaron firmando y verificando un mensaje. OpenSSL implementó todas las primitivas y el acuerdo híbrido TLS. Las claves y los secretos efímeros se generaron con el proveedor criptográfico y permanecieron en memoria. [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final) · [FIPS 204](https://csrc.nist.gov/pubs/fips/204/final) · [Recomendaciones NIST SP 800-227](https://csrc.nist.gov/pubs/sp/800/227/final) · [Implementación ML-DSA de OpenSSL](https://docs.openssl.org/3.5/man7/EVP_SIGNATURE-ML-DSA/)

## Diseño y reproducción

El piloto del 11 de diciembre de 2026 usó un Intel Core i7-13620H, 16 procesadores lógicos, 31,6 GiB de RAM, Windows 11, CPython 3.14.6 y las bibliotecas OpenSSL 3.5.7 de ese intérprete. La ejecución midió 6,81 s desde el inicio de los benchmarks hasta el cierre de la campaña. El manifiesto consigna los tiempos UTC, las rutas, las versiones, el commit base y el SHA-256 de los archivos de código medidos. El commit base aún contenía solo la licencia, por lo que el digest de fuentes identifica el código de la ejecución. OpenSSL 3.x se distribuye bajo Apache 2.0. [Manifiesto](../results/security/run.json) · [Licencia de OpenSSL](https://www.openssl-library.org/source/license/)

| Componente | Perfil piloto | Unidad experimental |
|---|---|---|
| Primitivas | 5 semillas, 5 calentamientos y 40 ensayos por algoritmo y semilla | Clave fresca en cada ensayo. Mismo mensaje de 512 B dentro del bloque |
| Canal | 5 semillas, 5 conexiones nuevas por grupo y semilla | Handshake completo y sesión persistente. Tres tamaños de 64, 512 y 4096 B, un eco de calentamiento por tamaño y 12 RTT medidos |
| Receptor | 5 realizaciones, 2 algoritmos de firma, 17 decisiones por combinación | 24 observaciones angulares sintéticas referencia/encoder por realización de seis ejes |
| Entrega del sobre | 5 realizaciones por tratamiento S0–S4 | Mismo documento por semilla. En S1–S4 se envían una versión válida y una sucesora alterada tras firmarla |

Las semillas 20261–20265 fijan las observaciones, el mensaje público y el orden de tratamientos. Para cada eje, la estimación es la media de las diferencias entre referencia y encoder con ruido gaussiano de desviación estándar 0,0002 rad. Estas observaciones prueban la interfaz de seis offsets. El hito integrado puede suministrar las estimaciones del propio simulador mediante la misma API. El perfil `smoke` usa una semilla y `full` está configurado para 30. Los archivos entregados corresponden a `pilot`.

Desde la raíz del proyecto, en PowerShell, se ejecutaron la CLI del módulo y el ejemplo publicado de firma y entrega. Estos comandos regeneran el piloto y su figura.

```powershell
$env:PYTHONPATH = 'src'
$python = 'C:\Users\User\AppData\Local\Python\pythoncore-3.14-64\python.exe'
& $python -m robot_testbed.security --profile pilot --out results/security
& $python -c "from pathlib import Path; from robot_testbed.security.figures import render_results; render_results(Path('results/security'))"
```

Con pytest en el entorno, los siguientes comandos verifican la CLI y el receptor. En el ensayo Windows se utilizó pytest 9.2.0 instalado temporalmente. Pasaron **36 pruebas**. En Ubuntu 24.04 con OpenSSL 3.0.13 pasaron **28 pruebas** y se omitieron **8** por falta de los algoritmos o grupo poscuántico correspondientes. La CLI marca `partial` si el entorno solo permite una campaña parcial. Los resultados de un backend disponible se conservan con su nombre y versión. [Prueba de extremo a extremo](../tests/test_security_scenarios.py)

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$testFiles = (Get-ChildItem 'tests/test_security*.py').FullName
& $python -m pytest -q $testFiles
```

## Resultados de las primitivas

Se completaron **1600 ensayos** con **4600 muestras temporales** de operaciones y cero fallos. Las latencias de ambas tablas están en microsegundos. La generación y las operaciones usan `perf_counter_ns` en el proceso que llama a EVP mediante `ctypes`. El tiempo incluye los contextos y búferes de cada operación. La codificación e importación DER quedan fuera de esas ventanas. La carga y enlace de la biblioteca tomó 0,620 ms. La CPU acumulada en los 40 lotes fue 1,95 s y el pico del proceso al cerrar esta fase fue 35,9 MiB. [Muestras crudas](../results/security/primitive_samples.csv) · [Estadísticos, tamaños y CPU por lote](../results/security/primitives.json)

| Algoritmo | Generación p50 µs | Derivación o encapsulación p50 µs | Decapsulación p50 µs | Pública SPKI / privada PKCS#8 B | Encapsulado B |
|---|---:|---:|---:|---:|---:|
| X25519 | 67,90 | 60,00 | — | 44 / 48 | — |
| ML-KEM-512 | 96,60 | 89,20 | 101,25 | 822 / 1730 | 768 |
| ML-KEM-768 | 114,00 | 91,90 | 112,60 | 1206 / 2498 | 1088 |
| ML-KEM-1024 | 164,65 | 116,75 | 145,85 | 1590 / 3266 | 1568 |

| Algoritmo | Generación p50 µs | Firma p50 / p95 µs | Verificación p50 / p95 µs | Pública SPKI / privada PKCS#8 B | Firma B |
|---|---:|---:|---:|---:|---:|
| Ed25519 | 72,35 | 76,70 / 148,08 | 155,20 / 306,39 | 44 / 48 | 64 |
| ML-DSA-44 | 228,80 | 741,50 / 2342,15 | 216,00 / 446,42 | 1334 / 2626 | 2420 |
| ML-DSA-65 | 346,15 | 1026,20 / 3127,64 | 309,50 / 593,10 | 1974 / 4098 | 3309 |
| ML-DSA-87 | 417,45 | 1391,80 / 3603,84 | 430,50 / 762,31 | 2614 / 4962 | 4627 |

Al emparejar las medianas de cada bloque, ML-DSA-65 añadió una mediana de **916,2 µs** a la firma frente a Ed25519. El intervalo percentil al 95 % mediante 2000 remuestreos de los cinco bloques fue de 685,1 a 1331,0 µs. Para verificación, la diferencia mediana fue **139,4 µs**, con intervalo de 98,3 a 185,1 µs. El cociente mediano por bloque fue 12,79 en firma y 1,81 en verificación. Con solo cinco bloques, estos intervalos describen la variación observada en este equipo.

![Medianas y percentiles 95 de firma, verificación, negociación TLS y RTT en una sesión establecida](../results/security/security_performance.png)

## Resultados del canal local

El cliente abrió TCP IPv4 hacia `127.0.0.1` y terminó TLS contra un servidor con certificado efímero autofirmado, aprovisionado como ancla experimental de confianza y con `SAN=localhost`. Se verificaron nombre, certificado, versión TLS 1.3, grupo negociado, firma Ed25519 de CertificateVerify y suite `TLS_AES_128_GCM_SHA256`. Las pruebas negativas cubrieron nombre incorrecto y certificado ajeno al almacén de confianza. El servidor carece de autenticación del cliente por certificado. La identidad que firma el archivo se comprueba aparte. [Código del canal](../src/robot_testbed/security/transport_openssl.py) · [Grupos de OpenSSL](https://docs.openssl.org/3.5/man3/SSL_CONF_cmd/) · [Verificación del nombre](https://docs.openssl.org/3.5/man3/SSL_set1_host/)

| Canal | Handshake p50 / p95 ms | TLS tx / rx B desde cliente | RTT a 512 B p50 / p95 µs | Jitter medio µs | Caudal útil de eco MB/s |
|---|---:|---:|---:|---:|---:|
| TCP plano | — | — | 82,15 / 170,41 | 23,87 | 10,92 |
| TLS X25519 | 1,568 / 2,363 | 277 / 589 | 147,20 / 311,71 | 42,77 | 6,15 |
| TLS X25519MLKEM768 | 2,038 / 3,401 | 1453 / 1677 | 131,75 / 314,75 | 38,01 | 6,68 |

Se completaron 25 sesiones por grupo y 2700 ecos medidos en total. La inicialización de bibliotecas, identidad y contextos del canal tomó 3,87 ms. Se desactivaron los tickets y se verificó que las reconexiones ejecutaran handshakes completos. El tiempo de establecimiento TCP se guarda por separado. Los bytes corresponden a los registros intercambiados por el BIO del cliente antes del primer mensaje de aplicación. El jitter es la media de diferencias absolutas entre RTT consecutivos dentro de cada tamaño y sesión. El caudal suma los bytes útiles de ida y vuelta sobre los tiempos de eco en serie, con MB decimales. [Sesiones y negociación](../results/security/transport_sessions.csv) · [RTT individuales](../results/security/transport_messages.csv)

El grupo híbrido añadió **2264 B** por handshake. Para cada semilla se emparejaron las renovaciones y se tomó la mediana de sus diferencias de tiempo. La media de esas cinco medianas fue **+0,602 ms**, con intervalo bootstrap al 95 % de +0,437 a +0,789 ms. En la sesión establecida se mantuvo AES-128-GCM. La dispersión de los RTT y la planificación de dos hilos restringen la interpretación de las diferencias entre sus medianas. La fase de transporte consumió 0,83 s de CPU del proceso y registró un pico acumulado de 37,7 MiB. El reloj de CPU de Windows presentó cuantización visible en las sesiones cortas. [Resumen del transporte](../results/security/transport.json)

## Decisiones del receptor y entrega de calibraciones

Cada fila representa el resultado por combinación de firma y semilla. Hubo diez combinaciones. Se verificó el estado completo tras cada rechazo y se contrastó además la secuencia de motivos con la auditoría persistida. [170 decisiones individuales](../results/security/artifact_events.csv) · [Configuración y hashes de datasets](../results/security/artifacts.json)

| Casos | Decisión y estado esperado | Casos por combinación |
|---|---|---:|
| Versión inicial y sucesora válidas | Aceptar y publicar la versión | 2 |
| Cambio del offset tras firmar, firma dañada, clave de otra entidad declarando la identidad autorizada | Rechazar la firma | 3 |
| Firmante sin autorización, robot ajeno, modelo distinto | Rechazar por identidad o asociación | 3 |
| Offset auténtico de 0,16 rad | Rechazar por rango físico | 1 |
| Versión con salto, hash previo incorrecto, duplicado, versión antigua tras reinicio | Preservar la cadena activa | 4 |
| Documento caducado, JSON truncado, entrega perdida, proveedor de verificación indisponible | Conservar la última calibración válida | 4 |

Un segundo experimento entregó los sobres mediante un eco TCP/TLS y llamó al receptor lógico con los bytes devueltos. La sucesora alterada conservaba una versión admisible y un predecesor correcto, de modo que su rechazo se atribuye a la firma. En S1–S4 se aceptaron 20 de 20 documentos válidos y se rechazaron 20 de 20 alterados. S0 entregó ambos mensajes planos en las cinco realizaciones y registró la observación de transporte. Su fila carece de decisión de activación. [Tratamientos S0–S4 por semilla](../results/security/channel_updates.csv)

| Tratamiento | Grupo y firma de archivo | Sobre p50 B | Firma p50 ms | Eco p50 ms | Aplicación p50 ms |
|---|---|---:|---:|---:|---:|
| S0 | TCP plano, documento sin firma | 628 | — | — | — |
| S1 | X25519, Ed25519 | 765 | 0,544 | 0,401 | 8,103 |
| S2 | X25519MLKEM768, Ed25519 | 765 | 0,512 | 0,336 | 7,198 |
| S3 | X25519, ML-DSA-65 | 5091 | 1,538 | 0,394 | 8,809 |
| S4 | X25519MLKEM768, ML-DSA-65 | 5091 | 1,708 | 0,503 | 8,072 |

Los tamaños incluyen el JSON y la firma en Base64. Cada mediana usa cinco observaciones. La firma de archivo incluye serialización y manejo de la clave DER. La aplicación incluye interpretación del JSON, consulta de confianza, firma verificada, política y confirmación en disco del estado y la auditoría. Sus tiempos dependen del almacenamiento. Medir esas operaciones fuera del lazo servo permite mantener el último estado publicado durante la verificación.

## Alcance y continuación

Los resultados sustentan el uso de un supervisor de escritorio para evaluar actualizaciones esporádicas. Un gateway puede terminar TLS y entregar un archivo firmado al controlador. Verificar la firma en el controlador mantiene la vinculación con el firmante después del gateway, a costa de CPU, RAM y compatibilidad del endpoint. Terminar la verificación en el gateway traslada la confianza al enlace y al almacenamiento posteriores. El piloto ejecutó ambos lados en un ordenador y no midió consumo energético, flash, memoria ni plazos de un microcontrolador.

La política supone claves públicas aprovisionadas y disco local confiable. Restaurar una copia antigua de toda la base puede restaurar también su contador. La resistencia a esa situación requeriría una referencia de versión independiente. Las pruebas de interrupción cubren un aborto transaccional inducido, y la caducidad usa un reloj virtual controlado. La operación desatendida requiere además provisionar y rotar claves, validar el reloj y definir las acciones físicas apropiadas ante pérdida de comunicación.

Los bloques comparten CPU, proveedor y sistema operativo. Carga de fondo, caché, frecuencia del procesador y resolución del reloj influyen en los tiempos. Las cifras de pico de memoria incluyen Python y las fases previas del proceso. El siguiente experimento físico puede repetir los mismos documentos en un gateway y en el controlador concreto, bajo una frecuencia de actualización especificada, y medir latencia de activación, plazos del servo y exactitud sobre objetivos reservados. El módulo permite comparar ambas firmas sobre exactamente los offsets ajustados por el simulador. [API de firma y canal](../docs/security_api.md)
