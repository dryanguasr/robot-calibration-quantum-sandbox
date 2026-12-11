# Índice de resultados

Cada huella SHA-256 corresponde a los bytes del archivo enlazado.

[Verificación de datos compartidos entre módulos](audit.json)

## Calibración clásica

RMSE medio por robot frente a la pose física simulada.

| Método | Predicción (mm) | Compensación (mm) |
| --- | ---: | ---: |
| nominal | 4.381 | 4.561 |
| svd | 2.545 | 2.834 |
| gauss_newton | 2.545 | 2.834 |
| lm | 2.545 | 2.834 |
| trf | 2.545 | 2.834 |
| huber | 2.572 | 2.849 |
| soft_l1 | 2.567 | 2.846 |
| multistart | 2.545 | 2.834 |

## Selección de poses

Cada fila resume los robots con solución factible para ese presupuesto.

| Poses | Método | Factibles/intentos | Brecha media de logdet | RMSE físico medio (mm) |
| ---: | --- | ---: | ---: | ---: |
| 3 | exact | 5/5 | 0.0054 | 2.830 |
| 3 | exchange_d | 5/5 | 0.0000 | 2.775 |
| 3 | exhaustive_d | 5/5 | 0.0000 | 2.775 |
| 3 | greedy_d | 5/5 | 0.0000 | 2.775 |
| 3 | qaoa | 5/5 | 0.0683 | 2.931 |
| 3 | random | 5/5 | 0.6489 | 2.824 |
| 3 | random_best_proxy | 5/5 | 0.0375 | 2.842 |
| 3 | sa | 5/5 | 0.3787 | 3.003 |
| 5 | exact | 5/5 | 0.0000 | 2.760 |
| 5 | exchange_d | 5/5 | 0.0000 | 2.760 |
| 5 | exhaustive_d | 5/5 | 0.0000 | 2.760 |
| 5 | greedy_d | 5/5 | 0.0000 | 2.760 |
| 5 | qaoa | 5/5 | 0.0113 | 2.638 |
| 5 | random | 5/5 | 0.3361 | 2.590 |
| 5 | random_best_proxy | 5/5 | 0.0000 | 2.760 |
| 5 | sa | 5/5 | 0.1624 | 2.642 |

## Firmas digitales

Backend registrado: OpenSSL 3.5.7 9 Jun 2026.

| Firma | Operación | Repeticiones | Mediana (µs) | P95 (µs) |
| --- | --- | ---: | ---: | ---: |
| Ed25519 | sign | 200 | 76.7 | 148.1 |
| Ed25519 | verify | 200 | 155.2 | 306.4 |
| ML-DSA-44 | sign | 200 | 741.5 | 2342.2 |
| ML-DSA-44 | verify | 200 | 216.0 | 446.4 |
| ML-DSA-65 | sign | 200 | 1026.2 | 3127.6 |
| ML-DSA-65 | verify | 200 | 309.5 | 593.1 |
| ML-DSA-87 | sign | 200 | 1391.8 | 3603.8 |
| ML-DSA-87 | verify | 200 | 430.5 | 762.3 |

## Trayectoria de prueba integrada

| Parámetros aplicados en la simulación | RMSE medio de posición (mm) |
| --- | ---: |
| Nominales | 3.378 |
| Calibrados | 1.509 |
| Modificados, ensayo contrafactual | 8.209 |

## simulation

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [backlash_sensitivity.json](simulation/backlash_sensitivity.json) | 7149 | `86fc19b1f576472a7c5fccc1344a420bd2718918a3cf90232fbe1e3e63670e85` |
| [truth.npz](simulation/datasets/20261/evaluation/truth.npz) | 178128 | `a25b88719ab0bd4bd223540fab1b91e89268ddaf4e3698fd85bbd286ffb2bbbd` |
| [observed.npz](simulation/datasets/20261/observed.npz) | 233873 | `b478adf320a2c2e7a9fdff9eb73e1637624629e826d29a6ec4bb619fec65e0d9` |
| [truth.npz](simulation/datasets/20262/evaluation/truth.npz) | 174906 | `00a098c6a978e549f6d00c2679877f48345f281b6eaf806a5a003b3f0a8505c9` |
| [observed.npz](simulation/datasets/20262/observed.npz) | 229425 | `bf5028a4f09a4989c2998b225e3d7a0125e072575a845beb7d6c4f7d19a5a99b` |
| [truth.npz](simulation/datasets/20263/evaluation/truth.npz) | 177459 | `46af4a19d615d3c856d578bee9e6d893ac9c029559f45c2e0969fce7142e6142` |
| [observed.npz](simulation/datasets/20263/observed.npz) | 233083 | `5be1a04490b60233156b6501db70c09c43e07cd71d4831c0155072f74c3201eb` |
| [truth.npz](simulation/datasets/20264/evaluation/truth.npz) | 176451 | `c05b23ee0af6e0ff63734916e55c1f7f3871fcbeb27bbcd5e1e8d07214a9d447` |
| [observed.npz](simulation/datasets/20264/observed.npz) | 232041 | `97ff2b7d5b4546be68056093777b85d7410cfe1007d4a195c6c89f75db509e80` |
| [truth.npz](simulation/datasets/20265/evaluation/truth.npz) | 176340 | `c42f640a4d909a3c9d3af1eada7350624eac16a1ff3111dc6af50a123b61cb39` |
| [observed.npz](simulation/datasets/20265/observed.npz) | 231288 | `f67a2a1b820f49f3517a3ea8234c129a67c2cd25a7457fe2ef2521f4581ed2cd` |
| [manifest.json](simulation/manifest.json) | 16222 | `f8f8f51424ba2059f10a49e5a01905d91062c885303bfd5ab4a5e4191c99c2fc` |
| [metrics.csv](simulation/metrics.csv) | 9583 | `757c20644182218dc74725253daab05f8c8477faee55a7995feb9086372a754f` |
| [response.png](simulation/response.png) | 387284 | `8330e4aee5d4b2eff5272722592e5381737e5ed730160dcba179b9f80b851455` |
| [summary.json](simulation/summary.json) | 74122 | `e2a5c3b4d72af3033bc2a5781c91f49bb0eacab41d86d6baeaf7a208826865ff` |
| [tests.xml](simulation/tests.xml) | 7080 | `f0c680bd624519e778e57523cc1392d5244e2dde07776face9768fa9e1c04f3e` |
| [validation.json](simulation/validation.json) | 408 | `b46ec68b918cb12bce3f04d74e46735d760b70e83b0235b18ccbe4a8fd4d8c02` |
| [workspace.png](simulation/workspace.png) | 373773 | `17a563d1c5dceb788a31deb0c881b77f7ad537a2a3c8f5d2888665cb580dfa53` |

## calibration

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [comparison.png](calibration/comparison.png) | 93522 | `86b0c2fb8289025069fca076b26112b978e8d8037f1b63ff1297e443768376d2` |
| [manifest.json](calibration/manifest.json) | 1065 | `d802ae81e2f93118b20cd48903268c1420d06ed5b308662d1236a2258ad01ff0` |
| [offsets.json](calibration/offsets.json) | 892 | `b068783f5b3b1b5cb04092d02e79bfe7a4adb78040e57a662ebba85208321e28` |
| [runs.json](calibration/runs.json) | 203947 | `43dec52065e93827e661d4fbf0ec20311e39b98f4040e9e3f4615e02319f3b76` |
| [summary.json](calibration/summary.json) | 8923 | `d116d5ab685e9084c1bfd6b662c9e1a706a6f811ebcf707d1a92ba9ce5073ae9` |

## quantum

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [a1_identification.json](quantum/a1_identification.json) | 276479 | `23fd8ea0b3d114d3b7b233044318992d91043b54ae0a377661046df8c2f5c1c6` |
| [a2_selection.json](quantum/a2_selection.json) | 358118 | `b50b934f81e94c5e7707ff54a192ba46abd404ba7059239a659fc3c100d5ffc8` |
| [manifest.json](quantum/manifest.json) | 10001 | `7c4ef77ad4811dd2449644a275f1fa825f282930e9a11fba5bfb124bbf00225a` |
| [pilot_comparison.png](quantum/pilot_comparison.png) | 84927 | `8b331ab76c66a31f87ae7dc7b7910cb77dcc1a3ff1ad972d9c3f08fd0ceab4c2` |
| [qaoa_depth.json](quantum/qaoa_depth.json) | 10431 | `de4c312d63e178da9b94fd42c1f0fbd2836dc53e209b0cedb35112cef1b45e11` |
| [summary.json](quantum/summary.json) | 81743 | `bbfbc0af5ca0290e80e5ee45cd4aa859cf61ccd3f29837ade8dfb8e8bc64b9d8` |

## security

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [artifact_events.csv](security/artifact_events.csv) | 25975 | `453ddeeb041ce5c07736cc8dbeda3949ba2653d3d76f99c3850d7fd982124a78` |
| [artifacts.json](security/artifacts.json) | 2438 | `1e4962365898e47ea23dc1b0524e7a8d3ba17d0d636f8efa3194f255f1f08c68` |
| [channel_updates.csv](security/channel_updates.csv) | 3312 | `54d1daed7d41e70a4c37d8765a920414204bd18b58cdb1982d6d2b698c1028ae` |
| [primitive_samples.csv](security/primitive_samples.csv) | 158524 | `499270be55219e50d3152fecd1019074fc741dec4d50786b97c35e26ead31969` |
| [primitives.json](security/primitives.json) | 21117 | `e7272bd66d9bd2799a517011a35a2e3d96746176691edf78c033f0c2811b71ee` |
| [run.json](security/run.json) | 1704 | `893df222c7af3e540f728c5810e0246553c2acd7b36bdd6599d632969ecd6bdd` |
| [security_performance.png](security/security_performance.png) | 153450 | `009bc4856060ba2039897390695877cb1f21ce41e1677897b02b4005eea0517a` |
| [transport.json](security/transport.json) | 8428 | `c9394297339aaa0b55d48c273d583ea0652e15bbe2272d71460ff9b220f5b1ab` |
| [transport_messages.csv](security/transport_messages.csv) | 84293 | `1a553a64cf81c0cdd50fd73bc0e19c0ecf54457985a2c927732afea9901f3ffc` |
| [transport_sessions.csv](security/transport_sessions.csv) | 7326 | `551f2872660d859b0c5de45076db71b8e399092381f0a521aa2874bb6bc5498a` |

## integrated

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [comparison.png](integrated/comparison.png) | 126850 | `87de7897a69294a969883b40a3ccc57503b55dfe22aace1025c5d0ce6a14f3a5` |
| [manifest.json](integrated/manifest.json) | 1803 | `e28399776a85b685b0ad7c5911ac480b9a21ac94d4eb0aa8f138bcf8af3661a8` |
| [runs.json](integrated/runs.json) | 69641 | `8813748f5bcdd6f395e50d5f53f2d3dabe85f9b8960f978ef18cd1fcc373551c` |
| [summary.json](integrated/summary.json) | 3864 | `24fd95517907e2dd798235ee2fe9234a69fe446aa5401b91c99108b858cea524` |

