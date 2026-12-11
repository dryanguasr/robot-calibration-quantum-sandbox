# Fuentes y relación con los experimentos

| Fuente | Uso en este proyecto |
| --- | --- |
| [Borm y Menq, 1991](https://doi.org/10.1177/027836499101000106) | Fundamenta el estudio de configuraciones informativas para calibración de manipuladores en presencia de ruido. |
| [NIST/SEMATECH, D-optimal designs](https://itl.nist.gov/div898/handbook/pri/section5/pri521.htm) | Define la D-optimalidad mediante el determinante de la matriz de información. El QUBO de poses del piloto aproxima un criterio que se vuelve a evaluar en su forma original. |
| [Salloum et al., Scientific Reports 16, 4244](https://www.nature.com/articles/s41598-025-34346-z) | Su estudio de cinemática inversa planar comprueba la factibilidad y el error cartesiano tras decodificar una solución binaria. Aquí la incógnita de A1 es una corrección de calibración. |
| [Iterative quantum-assisted least squares optimization with convergence guarantees](https://doi.org/10.1016/j.jocs.2026.102814) | Antecedente de refinamiento iterativo para mínimos cuadrados. Las condiciones de convergencia del artículo requieren demostración propia antes de trasladarlas a los residuos no lineales de un robot. |
| [Farhi, Goldstone y Gutmann, 2014](https://arxiv.org/abs/1411.4028) | Define el circuito variacional QAOA. La implementación del banco lo simula en CPU y mide la distribución de soluciones para instancias pequeñas. |
| [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final) y [SP 800-227](https://csrc.nist.gov/pubs/sp/800/227/final) | Especificación de ML-KEM y recomendaciones de uso de mecanismos de encapsulación. |
| [FIPS 204](https://csrc.nist.gov/pubs/fips/204/final) y [FIPS 205](https://csrc.nist.gov/pubs/fips/205/final) | Especificaciones de las familias de firmas ML-DSA y SLH-DSA. Cada prueba identifica la familia ejecutada. |
| [OpenSSL 3.5](https://docs.openssl.org/3.5/) y [Qiskit Aer](https://qiskit.github.io/qiskit-aer/) | Referencia de las APIs de backend. Las versiones, operaciones y prestaciones disponibles se comprueban en los registros de ejecución. |
| [Mitacs Globalink Research Award](https://www.mitacs.ca/our-programs/globalink-research-award/) | Contexto para dos propuestas de doce semanas. La elegibilidad de un proyecto concreto requiere revisión institucional y del programa. |
