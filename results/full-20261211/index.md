# Campaña de 30 robots y ablación dinámica

Cada huella SHA-256 corresponde a los bytes del archivo enlazado.

[Verificación de datos compartidos entre módulos](audit.json) · [Reproducción](reproduccion.md)

## Calibración clásica

RMSE medio por robot frente a la pose física simulada.

| Método | Predicción (mm) | Compensación (mm) |
| --- | ---: | ---: |
| nominal | 4.730 | 20.621 |
| svd | 2.881 | 20.103 |
| gauss_newton | 2.881 | 20.103 |
| lm | 2.881 | 20.103 |
| trf | 2.881 | 20.103 |
| huber | 2.889 | 20.104 |
| soft_l1 | 2.886 | 20.104 |
| multistart | 2.881 | 20.103 |

## Selección de poses

Cada fila resume los robots con solución factible para ese presupuesto.

| Poses | Método | Factibles/intentos | Brecha media de logdet | RMSE físico medio (mm) |
| ---: | --- | ---: | ---: | ---: |
| 3 | exact | 30/30 | 0.0546 | 3.103 |
| 3 | exchange_d | 30/30 | 0.0000 | 3.057 |
| 3 | exhaustive_d | 30/30 | 0.0000 | 3.057 |
| 3 | greedy_d | 30/30 | 0.0000 | 3.057 |
| 3 | qaoa | 30/30 | 0.1274 | 3.036 |
| 3 | random | 30/30 | 0.6987 | 3.188 |
| 3 | random_best_proxy | 30/30 | 0.0626 | 3.088 |
| 3 | sa | 30/30 | 0.4941 | 3.092 |
| 5 | exact | 30/30 | 0.0019 | 3.001 |
| 5 | exchange_d | 30/30 | 0.0000 | 3.010 |
| 5 | exhaustive_d | 30/30 | 0.0000 | 3.010 |
| 5 | greedy_d | 30/30 | 0.0000 | 3.010 |
| 5 | qaoa | 30/30 | 0.0925 | 2.984 |
| 5 | random | 30/30 | 0.5851 | 3.037 |
| 5 | random_best_proxy | 30/30 | 0.0257 | 2.993 |
| 5 | sa | 30/30 | 0.3157 | 3.014 |
| 7 | exact | 30/30 | 0.0002 | 2.948 |
| 7 | exchange_d | 30/30 | 0.0000 | 2.952 |
| 7 | exhaustive_d | 30/30 | 0.0000 | 2.952 |
| 7 | greedy_d | 30/30 | 0.0000 | 2.952 |
| 7 | qaoa | 30/30 | 0.0694 | 2.933 |
| 7 | random | 30/30 | 0.3266 | 2.987 |
| 7 | random_best_proxy | 30/30 | 0.0142 | 2.966 |
| 7 | sa | 30/30 | 0.1676 | 2.929 |

## Firmas digitales

Backend registrado: OpenSSL 3.5.7 9 Jun 2026.

| Firma | Operación | Repeticiones | Mediana (µs) | P95 (µs) |
| --- | --- | ---: | ---: | ---: |
| Ed25519 | sign | 2400 | 52.9 | 122.0 |
| Ed25519 | verify | 2400 | 122.3 | 237.5 |
| ML-DSA-44 | sign | 2400 | 540.0 | 1790.3 |
| ML-DSA-44 | verify | 2400 | 128.6 | 279.6 |
| ML-DSA-65 | sign | 2400 | 830.5 | 2895.9 |
| ML-DSA-65 | verify | 2400 | 190.3 | 362.8 |
| ML-DSA-87 | sign | 2400 | 1060.1 | 3172.9 |
| ML-DSA-87 | verify | 2400 | 297.2 | 622.0 |

## Trayectoria de prueba integrada

| Parámetros aplicados en la simulación | RMSE medio de posición (mm) |
| --- | ---: |
| Nominales | 3.849 |
| Calibrados | 1.806 |
| Modificados, ensayo contrafactual | 8.497 |

## simulation

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [backlash_sensitivity.json](simulation/backlash_sensitivity.json) | 42843 | `61aacb0e7e576955f400f3aee0d5fe7883e1e585b8c2a9d18932f74231bf5e45` |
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
| [truth.npz](simulation/datasets/20266/evaluation/truth.npz) | 175490 | `1a56aec04ddac29590d88f02be101f758d486ea58fe5c60248e750e44ca888b1` |
| [observed.npz](simulation/datasets/20266/observed.npz) | 230683 | `7840e2a08f9355d5c5cb6eca923b8e7323964cf94d1bea34a543bac94504779c` |
| [truth.npz](simulation/datasets/20267/evaluation/truth.npz) | 177558 | `ac6a93b1fcdd71ae0eed540fb72035117868b5effca24f2161229d1efdfaf9fd` |
| [observed.npz](simulation/datasets/20267/observed.npz) | 233219 | `94b53730252a88bf78fd1492c2461f66167c1221196328b0a14d7d56f435f356` |
| [truth.npz](simulation/datasets/20268/evaluation/truth.npz) | 177936 | `2ab97231d26a54aa6215458fb14a22907c61536f17da942a0d381a8b874d899c` |
| [observed.npz](simulation/datasets/20268/observed.npz) | 233570 | `f7fb8f452f6ec792118cea703d3fea8cacfadfdc55a04c3f007f722ffbd4b00f` |
| [truth.npz](simulation/datasets/20269/evaluation/truth.npz) | 175486 | `f9817bb24f826a5e407ad5787c6e70d1f26ed9497d53c56abe5a7bb3cefa8dc9` |
| [observed.npz](simulation/datasets/20269/observed.npz) | 231453 | `b06c439824a30574c9cc49f18c859c4d6fc4ce05ba263369c5d1227231704325` |
| [truth.npz](simulation/datasets/20270/evaluation/truth.npz) | 177808 | `7de89963f802d12129bd8423c90cacc1e89e036a8a280845f97077c1fe2fd04c` |
| [observed.npz](simulation/datasets/20270/observed.npz) | 233488 | `4f08d5d044f8d099bcb75f7f8d4e9d5291269934e250c5b9634d4c60eefb20db` |
| [truth.npz](simulation/datasets/20271/evaluation/truth.npz) | 177293 | `6c38778ea56f61df9f013a34adcb6cf648733f9cc8a9718c5ae17e9f41479312` |
| [observed.npz](simulation/datasets/20271/observed.npz) | 232414 | `62edeb37d7a3bf2a56329acc7e88265ed6ff9722dd2d9906fd5e4604bdf26eef` |
| [truth.npz](simulation/datasets/20272/evaluation/truth.npz) | 177265 | `1662b3019c7b5bc0394cf9a66ccaf98dde181bf9881856a02463eac575e6b33f` |
| [observed.npz](simulation/datasets/20272/observed.npz) | 232666 | `0ced053781131e3aacbae30edadacd003c61d50b522b576677ee90317945cc5a` |
| [truth.npz](simulation/datasets/20273/evaluation/truth.npz) | 177074 | `6227dc66ff26b84463ad97b4b51d829b06f3d287cc96fb74177e962cae1d3613` |
| [observed.npz](simulation/datasets/20273/observed.npz) | 232132 | `ce44cb96ddb9258cfabaec2409948858414622b0e8ec50912cef5fa18c8494f0` |
| [truth.npz](simulation/datasets/20274/evaluation/truth.npz) | 178337 | `01576f5205234d9f30f2d82a3f3f1aa9bd10747f8b520d0be4cb88a1570b53f5` |
| [observed.npz](simulation/datasets/20274/observed.npz) | 234163 | `4cdac4799b2e01acc9b3b3ede5d4e968f22a78bdb740ea756d93fb2ffeba0449` |
| [truth.npz](simulation/datasets/20275/evaluation/truth.npz) | 175682 | `d9beb6ad9c5c1c4da20340c2b2f429ecc81ea8bd9c5334a90e88ac34a2bdce18` |
| [observed.npz](simulation/datasets/20275/observed.npz) | 230888 | `dedf43bfb28aa777c5ae48420381bb4390c4573e6d331f6e45c94a679f9c2802` |
| [truth.npz](simulation/datasets/20276/evaluation/truth.npz) | 175387 | `e7c1f2a2c0a7f5914b00f79fcc8be48726f07cec8f35797a20659d4f51a46673` |
| [observed.npz](simulation/datasets/20276/observed.npz) | 230773 | `8cb4bb10213f1fdf9855624eabf1c40b044385473f1461081c362d32bd591e76` |
| [truth.npz](simulation/datasets/20277/evaluation/truth.npz) | 177694 | `53ac1b54ff9234d5faaef2066eacd4d4dcf03c2caa8a98357a6b1e98e020fac9` |
| [observed.npz](simulation/datasets/20277/observed.npz) | 233338 | `d7de866c3fe685930b266e26c546e1270f64ec782d7c55d785ae3824f09ccec5` |
| [truth.npz](simulation/datasets/20278/evaluation/truth.npz) | 178348 | `d28c95f2386d59e532c35eaa1845d2a10601c5f5a8f05dbfc65f2f932576b99c` |
| [observed.npz](simulation/datasets/20278/observed.npz) | 233917 | `1d22481b1d9472249f6de30b04800a1f2f5bd62be06bbe8bc2101424e586a850` |
| [truth.npz](simulation/datasets/20279/evaluation/truth.npz) | 177410 | `9728b198fe5a5bd2b8d1216749408cdd51ec62c014a4ecc6710b4760baaa012a` |
| [observed.npz](simulation/datasets/20279/observed.npz) | 233011 | `d7b5e7f6988f42f8c80aac1268421b103f18ceacd1e6909363b34be4879f6117` |
| [truth.npz](simulation/datasets/20280/evaluation/truth.npz) | 176374 | `58906ea11c9253a94da9486e8189723c357fb6a8c85b2c8d17c781c6f2236c84` |
| [observed.npz](simulation/datasets/20280/observed.npz) | 232316 | `b20c074b40d6c8b25076e8c66b913211dd0b5780dbc786417084cefd36554bdc` |
| [truth.npz](simulation/datasets/20281/evaluation/truth.npz) | 177702 | `280363b77fe179ba8c01c55bfb1cc62eb55e9bcbf7e1636fff87660926278e27` |
| [observed.npz](simulation/datasets/20281/observed.npz) | 233842 | `e45f66cbb92a84758766184f514f57e511bf26d424dda715cb7c71ec6050605b` |
| [truth.npz](simulation/datasets/20282/evaluation/truth.npz) | 177319 | `8cc68a7a9c6057b3d8fa0b3e1ece7bd45fa1f3f3393a970eb5fea73e59184d99` |
| [observed.npz](simulation/datasets/20282/observed.npz) | 232157 | `92b78b9bea32b99d30b362a65276f59c96cca40db0eb761025fde18f41cc0752` |
| [truth.npz](simulation/datasets/20283/evaluation/truth.npz) | 176760 | `f0940b699636ebcbc8c80b00357944631ab8dfb4bf10eae7781b945585cbff79` |
| [observed.npz](simulation/datasets/20283/observed.npz) | 232209 | `703c8eef51843ccafc7c2ea60c89acdc7192b3411e90d47fda3210253b900314` |
| [truth.npz](simulation/datasets/20284/evaluation/truth.npz) | 178342 | `203eb3ac863b02540c9750f63e361d616fc2c80b662ade64ce95e6077fa15bb4` |
| [observed.npz](simulation/datasets/20284/observed.npz) | 234136 | `d1cd8ed516755ea102aaf047e3ce17490682eedf581f4e7d45f34c88ce4b9f3e` |
| [truth.npz](simulation/datasets/20285/evaluation/truth.npz) | 175268 | `de4e0dbad75b89c1d393e062776572e0018a2729f43bd41e6ee419edf9e270fb` |
| [observed.npz](simulation/datasets/20285/observed.npz) | 230588 | `e45a5a44a184fa0fcf75a95a369b8e55594584010a6ecdb0715ac32608aea9e2` |
| [truth.npz](simulation/datasets/20286/evaluation/truth.npz) | 175799 | `d0c8e8a72fb8e06344ec78f19d37b65da47f4f00fa270f6b39c5b9885de2398e` |
| [observed.npz](simulation/datasets/20286/observed.npz) | 231223 | `4991459baef3f42107860804c920e74ed42055f7d7787a6a6153f97dea43a9be` |
| [truth.npz](simulation/datasets/20287/evaluation/truth.npz) | 177830 | `61e7a135368e12d9f4abc452d97fb0013ae802fad3bf5e45d8c76b28f2ab29e5` |
| [observed.npz](simulation/datasets/20287/observed.npz) | 233644 | `d56454cd7684b815ba1fd871556e258be73da1a527fb489d30a2a60c478f9f41` |
| [truth.npz](simulation/datasets/20288/evaluation/truth.npz) | 177348 | `463f5432fbeb22aac7851e24e992f0b4417f1b31b34c0b9a3e4addb042d4e3c7` |
| [observed.npz](simulation/datasets/20288/observed.npz) | 233297 | `775a54bfe5eb6f1c6b4782015fc88308599a2e59e5a44fd8bb80217ad7d15042` |
| [truth.npz](simulation/datasets/20289/evaluation/truth.npz) | 178733 | `c3415711ff16ab6bd1786fc9fa22f927ae95f7679092efc6ad28e4caad4cc750` |
| [observed.npz](simulation/datasets/20289/observed.npz) | 234223 | `945e9857e2d09a23af59af9c911c0726a923efea6600737073656cc281e04939` |
| [truth.npz](simulation/datasets/20290/evaluation/truth.npz) | 176993 | `f39e5dcb096444960f3fc2394ad0dc800f0e95c66eb3cbd3eb6e70d26cb860c0` |
| [observed.npz](simulation/datasets/20290/observed.npz) | 232146 | `db24229639a3bb71e47b628c0f63b2c09fc61f75ac0ff976ae63b938cad70e04` |
| [manifest.json](simulation/manifest.json) | 27095 | `6620eb53eed8ef4e1958178aa323c57e065c284f074416b63500ac6cb66dc0ab` |
| [metrics.csv](simulation/metrics.csv) | 53695 | `cc8ebf3eed0a015a973246a6103399cdd3d88891b5be1774bf4f9e9e55fb1090` |
| [response.png](simulation/response.png) | 387284 | `8330e4aee5d4b2eff5272722592e5381737e5ed730160dcba179b9f80b851455` |
| [summary.json](simulation/summary.json) | 90278 | `b484720c188d5582a834fe81bd2d0a815deece10ecb9eaf1432ff99cf0c95c29` |
| [validation.json](simulation/validation.json) | 408 | `b46ec68b918cb12bce3f04d74e46735d760b70e83b0235b18ccbe4a8fd4d8c02` |
| [workspace.png](simulation/workspace.png) | 373773 | `17a563d1c5dceb788a31deb0c881b77f7ad537a2a3c8f5d2888665cb580dfa53` |

## calibration

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [comparison.png](calibration/comparison.png) | 292375 | `b80173cb65e2ea8fbe0c8da61ddbde0e62e880a804ccf2e5c75ada4ead90a78c` |
| [manifest.json](calibration/manifest.json) | 12239 | `8806a1cc95b80932d0be3b24df4762a1e1a66345772cf64e7744052c82b95ef3` |
| [offsets.json](calibration/offsets.json) | 5356 | `24349f33d498e968ad714f4e3f99224dd2cb6d6124a82d51b0d01b8ba597db07` |
| [runs.json](calibration/runs.json) | 3482826 | `fe116c11178ebd903cc72ab546e708ead375990591a65c5a1a3ac34f7ab07e2a` |
| [summary.json](calibration/summary.json) | 32008 | `8cc9d76e6df72238fd56481a12c12cbc64a94b6bf3620fc632bf0b34adcaa270` |

## quantum

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [a1_identification.json](quantum/a1_identification.json) | 2158377 | `57316e049a2992186d8bebef70d7a4574d0be5dc1f3236e4afb85d7c2c8a2b59` |
| [a2_selection.json](quantum/a2_selection.json) | 3394845 | `e7fc9a30da5f1ea1588336fa5ee5eaad400575a26b6a6cfb104e72079ca5d397` |
| [comparacion_a2.md](quantum/comparacion_a2.md) | 4376 | `811e1039cc4af29bf3ce148c135e756a7b703b793811f46076143deb11a47b72` |
| [manifest.json](quantum/manifest.json) | 45653 | `598ffe807d32639494d1490b69670dd4dff363c4bb6f379765f234d094925f71` |
| [pilot_comparison.png](quantum/pilot_comparison.png) | 107225 | `ac46eecf65b0ee66c5a5e7606d6f4ede604326d0fc9abd893d3d4da63cd2b1d3` |
| [qaoa_depth.json](quantum/qaoa_depth.json) | 10675 | `6c405e95d0c231d9dfada9dd704eafe5afb1a733af6416ef8cbd1743f0dd9e73` |
| [summary.json](quantum/summary.json) | 117806 | `7bbadcee60a784e64e2442440b89be89c573ac79a9ab6c5979d7b1972936bc49` |

## security

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [artifact_events.csv](security/artifact_events.csv) | 155142 | `6390998ba1afb431d0b75c6a885e721995c5e425a077c287e5966aa2b17813e9` |
| [artifacts.json](security/artifacts.json) | 12889 | `a2d4ad8068dee3718c7f3c1ba1842f30aa6e253a08b69fe589bf3506db3a634f` |
| [channel_updates.csv](security/channel_updates.csv) | 18939 | `e67c293f50570caa5e0e19f6354abb5e53105baf7fcc1a41bbaa3dcedc679621` |
| [primitive_samples.csv](security/primitive_samples.csv) | 1902026 | `fcddda462568835892a842be7068c2ed004acf8f505f31df9f91ab06458077b0` |
| [primitives.json](security/primitives.json) | 61211 | `749b3b353de55b3675c2ea5f6d1f7af407eef64d309b82309e305a4c0f0f4117` |
| [run.json](security/run.json) | 2018 | `c99d63cebed0829a0042db472e9d4de0e80a6bb50ea31e2f7a51a705f1db221d` |
| [transport.json](security/transport.json) | 9608 | `2012503043e43af8c535bbb28f85e70674906fce7d7e38bd8d7d3659a76df916` |
| [transport_messages.csv](security/transport_messages.csv) | 2723840 | `ac71ad8d5be646f5c599ec12aa064facb1aacd4d8acf6a7b12bb9f70b295210b` |
| [transport_sessions.csv](security/transport_sessions.csv) | 70151 | `2da61c47fe450b6377ed91e59352537bc22ea660dbe5101b15a5d4cb833ca375` |

## integrated

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [comparison.png](integrated/comparison.png) | 276357 | `36f9e089a5eca6b63b4cc84420fff11b59516ed7c7f3a78a4cf99f57c20d7dff` |
| [manifest.json](integrated/manifest.json) | 2104 | `7f8524c2bc4758d37b7e59582a96f0fe373019751767562d5689bdef25390f35` |
| [runs.json](integrated/runs.json) | 418092 | `d36dd36893dbca1a0baa6ddddb9f5ea083194726f272d99430146e89b29fc3c8` |
| [summary.json](integrated/summary.json) | 14770 | `fb37a2e6b501c651fde3a051a6612e3b865994fa50b4610ff52217e1f4a2d427` |

## Ablación y trazabilidad

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| [audit.json](audit.json) | 8111 | `0c383eef5675a7d0f522f9715ede90e9f3a01c20f64d092c83ab2b0e4a0ac468` |
| [reproduccion.md](reproduccion.md) | 2877 | `ed91ba9fe56c72707fc277f5b457b52eafccd8cf27d22c0b341ea420fb302730` |
| [resultado.md](ablacion_dinamica/resultado.md) | 2447 | `c85d82d98ee4fa91f1d9143e5e889002af8ad40af70ecea86b3f1f87e9a0d4bd` |
| [results.json](ablacion_dinamica/results.json) | 282701 | `efa143009e9dd118ce082bfaff8f843cec6bddcb745720359a2f104ed81a5984` |
| [run.py](ablacion_dinamica/run.py) | 12677 | `d6f618bc7b96ad87352d9727ab00ae45407fff9d8e21b7522bc4ecbfbe96c02e` |
