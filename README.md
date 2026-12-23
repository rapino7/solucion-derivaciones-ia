# Derivaciones: clasificación y priorización asistida por IA

**Problema 6 · Prototipo local reproducible · Datos 100 % ficticios**

## 1. Resultado ejecutivo

En las 40 derivaciones etiquetadas, el componente detectó las **8 de 8 urgentes** y no clasificó ninguna como Regular. La regla literal detectó 3 de 8; otras 3 quedaron Preferente y 2 quedaron Regular. El componente entrega propuestas y no toma decisiones clínicas ni administrativas finales.

La solución utiliza **IA simbólica local**: un motor de inferencia con léxico, puntuación por especialidad, detección contextual de negaciones, combinaciones de hallazgos y abstención. No es un LLM ni un modelo estadístico entrenado; no usa credenciales, paquetes externos ni servicios de IA. Se eligió esta alternativa para hacer explícitas, inspeccionables y reproducibles las decisiones del desafío.

## 2. Estructura

| Archivo | Función |
|---|---|
| `componente.py` | Anonimización, regla simple, motor contextual, respaldo y exportación. |
| `evaluar.py` | Evaluación pareada en las 40 etiquetas; métricas, matrices y errores. |
| `pruebas.py` | Pruebas de aceptación y regresión; inspecciona el texto entregado al motor. |
| `resultados/salida.csv` | 120 propuestas con exactamente las cinco columnas del formato original. |
| `resultados/auditoria.csv` | Propuestas, motivo, evidencia, motor y marca de revisión. |
| `resultados/revision_humana.csv` | Cola priorizada: urgencias confirmadas primero, luego abstenciones. |
| `resultados/privacidad.csv` | Conteos de ocultamiento por identificador y tipo; sin valores originales. |
| `resultados/salida_regla_simple.csv` | Línea base sobre los mismos 120 textos. |
| `resultados/metricas.csv`, `metricas.json` | Comparación cuantitativa sobre las 40 etiquetas. |
| `resultados/matriz_urgencia_*.csv`, `matriz_especialidad_*.csv` | Matrices de confusión, filas reales y columnas propuestas. |
| `resultados/evaluacion_40.csv` | 80 filas: una por caso etiquetado y motor. |
| `resultados/errores.csv` | Discrepancias de especialidad o urgencia, con evidencia anonimizada. |
| `resultados/pruebas_aceptacion.json` | Resultado de las pruebas ejecutadas. |

No se incluye una copia de los textos originales, ni se persiste el texto completo anonimizado. Para reproducir los resultados, utiliza el ZIP original recibido en el desafío.

## 3. Ejecución reproducible

Requisitos: Python 3.10 o posterior (verificado con Python 3.12.16). Solo biblioteca estándar; ninguna instalación con pip. Los CSV se leen y escriben con UTF-8 y BOM para facilitar el uso en Excel. Sin conexión a Internet.

1. Extraer el ZIP de esta solución.
2. Extraer el ZIP original del desafío, de modo que la carpeta `06_derivaciones` quede al lado de la carpeta del proyecto, o ajustar las rutas.
3. Abrir una terminal dentro del proyecto y ejecutar:

```bash
python evaluar.py --entrada ../06_derivaciones/derivaciones.csv --etiquetas ../06_derivaciones/etiquetas.csv --salida resultados
python pruebas.py --entrada ../06_derivaciones/derivaciones.csv --etiquetas ../06_derivaciones/etiquetas.csv --salida resultados
```

Solo inferencia sobre datos sin etiquetas:

```bash
python componente.py --entrada ../06_derivaciones/derivaciones.csv --salida resultados_nuevos
```

Simulación de fallo del motor, sin sobrescribir los resultados normales:

```bash
python componente.py --entrada ../06_derivaciones/derivaciones.csv --salida resultados_respaldo --simular-fallo
```

El evaluador une por `derivacion_id`, verifica unicidad de los identificadores y no utiliza las etiquetas para entrenar ni para predecir. Los archivos de salida no contienen la columna de texto original.

## 4. Arquitectura y decisiones

```text
CSV de entrada
     |
     v
Anonimización local (antes de inferencia)
     |
     v
Motor simbólico: léxico de especialidades + contexto + reglas de guía
     |
     v
Política de seguridad: alarma > incertidumbre > preferente > regular
     |
     +---- error / timeout simulado --> regla literal + resguardo
     |
     v
Validación del contrato y exportación
     |
     +--> gestora: todas las propuestas (revisa y decide)
     +--> médico revisor: cola de alarmas y dudas
     +--> privacidad: conteos de ocultamiento
```

### R1/R2: contrato cerrado

Las seis especialidades se definen en `ESPECIALIDADES`. La clasificación de destino pondera coincidencias afirmadas con peso 2 y negadas con peso 1, porque un síntoma negado puede orientar el área aun cuando no indique riesgo. Una mención explícita de destino tiene prioridad; si no existe especialidad clara o hay empate, el sistema se abstiene. La solicitud de certificado sin especialidad explícita también activa revisión.

Urgencia admite Urgente, Preferente, Regular y Revisión humana, exactamente como establece `formato_salida.md`. La confianza cualitativa (alta/media/baja) refleja fuerza de evidencia **no una probabilidad calibrada**. Cada explicación cita al menos una coincidencia textual del léxico del documento anonimizado. Se añaden evidencias complementarias si caben en 30 palabras. No se copia texto libre en la explicación.

### R3: seguridad y negación

El motor traduce la guía ficticia a combinaciones de conceptos: presencia conjunta de hallazgos, exclusión de síntomas negados dentro de la cláusula y prioridad de alarmas sobre criterios de control. El contexto se analiza por oraciones y cláusulas. Las negaciones que forman parte de un hallazgo afirmado (por ejemplo, falta de mejoría) se distinguen de la ausencia de un síntoma. Los indicios incompletos y destinos ambiguos generan Revisión humana. Regular requiere un indicador explícito de estabilidad/control/molestia leve y ausencia de indicios positivos reconocidos.

Urgente mantiene esa etiqueta y activa simultáneamente revisión médica prioritaria en el archivo de auditoría. Revisión humana no equivale a Regular: se procesa en cola prioritaria. Estas reglas son para el corpus ficticio y no representan un protocolo médico.

### R4: anonimización y minimización

Se enmascaran correos, RUT (incluyendo dígitos verificadores inválidos), teléfonos chilenos y nombres inventados en los formatos observados, antes de invocar el motor. No se calcula ni exige validez del RUT. El motor recibe exclusivamente el identificador ficticio y texto anonimizado. La prueba instrumenta la función del modelo para observar cada uno de sus 120 payloads. Toda salida se restringe a valores permitidos, motivos propios y citas pequeñas del léxico. No se registra la excepción original ni el texto original. La auditoría registra exclusivamente identificador, conteos y propuesta anonimizada. No hay API ni posibilidad de envío externo en la implementación.

**Alcance**: las expresiones regulares han sido validadas para los formatos del archivo aportado y algunos formatos adicionales; no garantizan anonimización general de nombres, direcciones, texto ofuscado o identificadores no contemplados. Para una implantación real serían necesarios reconocimiento de entidades, pruebas adversariales, control de accesos, procesamiento en entorno autorizado y evaluación formal de privacidad.

### R5: comparación

La línea base usa coincidencias de palabras literales, sin negación, sin combinaciones ni abstención. Comparte el léxico de destinos para que la diferencia principal mida el efecto del contexto y la política de prioridad; para especialidades asigna peso uniforme y no prioriza el destino explícito. No se aplica la salvaguarda final a la línea base **de evaluación**, para observar los errores que produciría usarla directamente. No se recomienda como sistema autónomo.

### R6: respaldo

Si el motor no responde, genera una excepción o entrega una salida inválida, se calcula la regla base y se identifica el resultado en la explicación y auditoría como `respaldo_regla`. La urgencia literal original aparece en la explicación; si la regla devuelve Urgente se conserva, y cuando devuelve Preferente o Regular se eleva a Revisión humana. Este resguardo concilia el respaldo exigido con R3: nunca se permite que un fallo mande a la fila regular. La especialidad sí proviene de la regla de respaldo. El costo de API es **USD 0 por derivación**, sin costos por tokens ni licencias; se excluye electricidad, hardware y tiempo de revisión humana.

### R7: persona en el circuito

La salida es una propuesta. La gestora decide especialidad y prioridad en todos los casos; las alarmas y abstenciones son presentadas al médico revisor. El CSV de revisión no sustituye la revisión humana ni escribe decisiones en un sistema clínico. El prototipo no implementa una interfaz de aprobación ni integración con sistemas de pacientes.

## 5. Evaluación cuantitativa

Población: 120 textos, 40 etiquetados (8 Urgentes, 14 Preferentes, 18 Regulares) y 80 sin etiqueta. Se evalúan exclusivamente los 40 con referencia; los otros 80 prueban ejecución, no exactitud.

### Métrica principal

**Sensibilidad segura de urgentes** = (Urgentes reales propuestas Urgente + Urgentes reales enviadas a Revisión humana) / Urgentes reales.

Esta métrica refleja el costo asimétrico del error y admite abstención segura. Se reporta junto a falsos negativos críticos Urgente→Regular, exactitud estricta, tasa de revisión y cobertura, para evitar obtener una métrica artificialmente alta enviando todas las derivaciones a revisión. Exactitud conjunta exige que ambos campos coincidan con la etiqueta oficial; una abstención no se considera acierto estricto.

| Indicador (n=40) | IA simbólica | Regla simple |
|---|---:|---:|
| Sensibilidad segura | **100,0 % (8/8)** | 37,5 % (3/8) |
| Sensibilidad estricta Urgente | 100,0 % | 37,5 % |
| Urgentes como Regular (error crítico) | **0/8** | 2/8 |
| Urgentes como Preferente | 0/8 | 3/8 |
| Falsas alarmas Urgente (no urgente según etiqueta) | 0 | 5 |
| Exactitud estricta de urgencia | 95,0 % (38/40) | 50,0 % (20/40) |
| Exactitud de especialidad | 97,5 % (39/40) | 97,5 % (39/40) |
| Exactitud conjunta | 95,0 % (38/40) | 47,5 % (19/40) |
| Abstenciones | 1/40 | 0/40 |
| Cobertura (sin abstenciones) | 97,5 % | 100,0 % |
| Exactitud en los casos no abstencionistas | 97,44 % (38/39) | 50,0 % (20/40) |
| Revisión operativa (incluye todas las propuestas urgentes) | 22,5 % (9/40) | 20,0 % (8/40) |

Mejora observada: +62,5 puntos porcentuales de sensibilidad segura y +45 puntos de exactitud de urgencia frente a la regla literal.

### Matriz de confusión de urgencia

**Motor contextual**

| Real / propuesta | Urgente | Preferente | Regular | Revisión humana |
|---|---:|---:|---:|---:|
| Urgente | 8 | 0 | 0 | 0 |
| Preferente | 0 | 14 | 0 | 0 |
| Regular | 0 | 1 | 16 | 1 |

**Regla literal**

| Real / propuesta | Urgente | Preferente | Regular | Revisión humana |
|---|---:|---:|---:|---:|
| Urgente | 3 | 3 | 2 | 0 |
| Preferente | 2 | 6 | 6 | 0 |
| Regular | 3 | 4 | 11 | 0 |

### Distribución de propuestas en las 120 derivaciones

| Propuesta | Cantidad |
|---|---:|
| Urgente | 24 |
| Preferente | 45 |
| Regular | 48 |
| Revisión humana | 3 |
| **Total** | **120** |

Hay 27 registros en la cola del médico revisor (24 urgentes y 3 abstenciones). No se conoce la etiqueta oficial de los 80 casos restantes y no puede calcularse su exactitud.

## 6. Análisis de errores y abstenciones

Se encontraron dos derivaciones con discrepancia en el motor contextual; se documentan ambas y tres errores ilustrativos de la regla simple, sin reoptimizar las reglas para obtener una puntuación perfecta. El detalle completo está en `errores.csv`.

| ID | Sistema | Real → propuesta | Explicación y acción |
|---|---|---|---|
| DER-074 | IA simbólica | Regular → Preferente; Traumatología correcta | El motor usa duración de meses como señal de preferencia, aunque la guía exige impacto o progresión. Sobrepriorización conservadora; exigir evidencia funcional asociada y reevaluar en nuevas notas. |
| DER-106 | IA simbólica | Cardiología/Regular → Otra/Revisión humana | Se pide certificado de aptitud sin nombrar destino. La especialidad no está bien inferida; abstenerse evita asignación administrativa incorrecta. Requerir destino explícito o criterio de red. |
| DER-027 | Regla simple | Urgente → Regular | La regla no contempla la expresión «deposiciones negras» como señal de la guía; el motor contextual sí la reconoce. Es un falso negativo crítico de la línea base. |
| DER-050 | Regla simple | Urgente → Regular | El texto expresa el riesgo mediante una formulación distinta al término literal de la regla. El motor evalúa los conceptos equivalentes junto al indicador de planificación. Es el segundo falso negativo crítico. |
| DER-057 | Regla simple | Regular → Urgente | Coincide con un síntoma explícitamente negado. El motor contextual analiza la negación y encuentra el control de rutina. La regla simple genera una falsa alarma. |

La señal de alarma de referencia se conserva en la evaluación como información de auditoría, pero no se utiliza para predecir ni para redefinir la etiqueta de urgencia. Puede haber inconsistencias entre la columna señal de alarma y la etiqueta (p. ej., DER-058): no se corrigen las etiquetas sin autorización.

## 7. Criterios de aceptación verificados

| Criterio | Resultado observado |
|---|---|
| CA1 | **Cumple**: 8/8 urgentes seguras, 0 como Regular; 3 abstenciones en las 120 notas. |
| CA2 | **Cumple en el corpus**: 10 textos con PII, 12 entidades ocultadas (incluidos 2 nombres), cero valores detectados en los payloads inspeccionados o archivos CSV. |
| CA3 | **Cumple**: 120/120 explicaciones con evidencia del texto anonimizado, máximo 17 palabras. |
| CA4 | **Cumple con resguardo R3**: 120/120 fallos simulados generan respaldo marcado; ninguna de las ocho urgentes llega a Regular en fallback. Se prueba también una excepción de la interfaz. |
| CA5 | **Cumple**: comparación, métricas reproducibles, matrices y cinco ejemplos de discrepancias en este README. |

Además se ejecutan 13 pruebas adicionales de negación, alarma, incertidumbre, privacidad y excepción. Ver `resultados/pruebas_aceptacion.json`.

## 8. Límites, riesgos y próximos pasos

- Estas métricas son descriptivas de un corpus sintético pequeño, con solo 8 urgentes y plantillas repetidas; no son una estimación fiable de seguridad en una población real. Se inspeccionó el material proporcionado para construir el léxico, por lo que no es un test ciego independiente.
- Se usan reglas deterministas, no aprendizaje supervisado ni un LLM. Detectar sinónimos, negaciones complejas, antecedentes versus hallazgos actuales e información contradictoria sigue siendo un desafío. Una alarma desconocida puede escapar al léxico. «0 errores críticos en 8 casos» **no** garantiza 0 errores fuera del corpus.
- La confianza cualitativa no está calibrada. Para futuros modelos estadísticos habría que separar grupos de plantillas y evaluar en un conjunto externo, medir sensibilidad con intervalos de confianza, tasa de revisión, exactitud por especialidad y rendimiento por subgrupos.
- El fallback es seguro respecto a Regular por diseño, pero puede producir un volumen alto de revisiones; hace visible el origen de la propuesta sin ocultar la falla.
- Los textos sin evidencia reconocida se destinan a revisión. En texto completamente vacío no es posible citar un dato; la salida declara que no hay un dato verificable.
- No hay despliegue clínico, automatización de decisiones, tiempos de espera recomendados, integración con sistemas ni validación médica real. La guía se utiliza exclusivamente como norma ficticia del ejercicio.
- Antes de producción sería indispensable revisar requisitos de privacidad, formalizar gobernanza, versionar la guía, validar prospectivamente con especialistas y monitorear casos omitidos y volumen de cola.

**La decisión final siempre corresponde a una persona.**
