# Diseño de la colección `farmacos` (T1)

Responsables de la colección: Aixa Hamed Segura y Javier González Ortega.

Base de datos MongoDB: `farmacogen`.

Esquema formal de validación: [schemas/farmacos.json](../schemas/farmacos.json).

## 1. Propósito y origen de los datos

La colección `farmacos` está diseñada para almacenar un documento por principio activo con información relevante para la prescripción guiada por el perfil farmacogenético del paciente. Cada documento reúne la identificación del fármaco, su clasificación ATC, las interacciones con los genes implicados, las recomendaciones clínicas por fenotipo y las presentaciones disponibles en España.

Las fuentes previstas para poblar esta colección son:

- **CPIC (Clinical Pharmacogenetics Implementation Consortium):** proporciona los pares gen-fármaco, los identificadores de los principios activos y las recomendaciones clínicas asociadas a los distintos fenotipos, junto con su fuerza de recomendación y la referencia a la guía correspondiente. El alcance previsto del proyecto se centra en los pares gen-fármaco de nivel A.
- **CIMA de la Agencia Española de Medicamentos y Productos Sanitarios (AEMPS):** permite completar la información con los medicamentos comercializados en España, incluyendo su número de registro, nombre, laboratorio, vía de administración y forma farmacéutica.

En FarmacoGen, esta colección conecta las prescripciones de los pacientes con el conocimiento farmacogenético de las guías clínicas. Las prescripciones de `pacientes` referencian al principio activo mediante su identificador RxNorm, mientras que las interacciones de `farmacos` referencian a los genes de `farmacogenes` mediante identificadores HGNC.

Esta integración permite consultar las recomendaciones aplicables al perfil farmacogenético de cada paciente y constituye la base del panel de alertas, la ficha farmacogenética individual y las estadísticas del servicio previstas para T2.
