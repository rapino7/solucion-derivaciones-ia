"""Motor local de IA simbólica para el desafío ficticio. No es un sistema clínico."""
import argparse
import csv
import re
import unicodedata
from dataclasses import dataclass, asdict
from pathlib import Path

ESPECIALIDADES = ("Cardiología", "Traumatología", "Dermatología",
                  "Gastroenterología", "Salud mental", "Otra")
URGENCIAS = ("Urgente", "Preferente", "Regular", "Revisión humana")
COLUMNAS = ("derivacion_id", "especialidad", "urgencia", "explicacion", "confianza")
# Sin validación de dígito verificador: también se ocultan RUT inventados e inválidos.
PII = (
    ("nombre", re.compile(r"\b(?:Paciente|Nombre(?: del paciente)?\s*:)\s+(?:[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\s+){1,3}[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?=\s*[,.;]|\s+(?:teléfono|RUT|correo))")),
    ("correo", re.compile(r"(?i)(?<![\w.])[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")),
    ("rut", re.compile(r"(?i)(?<!\w)(?:\d{1,2}[. ]\d{3}[. ]\d{3}|\d{7,8})\s*-\s*[\dk](?!\w)")),
    ("telefono", re.compile(r"(?<!\w)(?:\+?56[ .-]*)?(?:\(?[2-9]\)?[ .-]*)\d{4}[ .-]*\d{4}(?!\w)")),
    ("telefono_rotulado", re.compile(r"(?i)(?<=teléfono)\s*[:=]?\s*\+?[\d ()-]{7,20}(?=\D|$)")),
)

def anonimizar(texto):
    n = {}
    for tipo, patron in PII:
        texto, k = patron.subn(f"[{tipo.upper()}_OCULTO]", texto)
        n[tipo] = k
    return texto, n

def normalizar(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s.lower())
                   if unicodedata.category(c) != 'Mn')

# Frases textuales de un léxico cerrado, no extractos generados libremente.
LEXICO = {
    "Cardiología": ["dolor de pecho", "dolor toracico", "palpitaciones", "hipertension", "soplo cardiaco", "infarto", "extrasistoles", "ecocardiograma", "cardiologia"],
    "Traumatología": ["rodilla", "hombro", "menisco", "fractura", "tibia", "tobillo", "codo", "talon", "lumbar", "esguince", "traumatologia", "kinesiologia"],
    "Dermatología": ["verrugas", "dermatitis", "acne", "psoriasis", "lunar", "erupcion", "ampollas", "dermatologia"],
    "Gastroenterología": ["vomitos con sangre", "deposiciones negras", "sangrado digestivo", "dolor abdominal", "tragar", "colon", "colonoscopia", "reflujo", "gastroenterologia"],
    "Salud mental": ["depresion", "estres laboral", "angustia", "animo bajo", "hacerse dano", "quitarse la vida", "suicidio", "salud mental"],
    "Otra": ["inmunologia", "endocrinologia", "otorrinolaringologia", "oftalmologia", "medicina interna", "certificado", "rinitis", "bocio", "miopia", "audicion"],
}
# Guía ficticia: cada grupo requiere al menos un concepto; todos los grupos de
# la combinación deben ser positivos en la misma oración (o cláusula).
ALARMAS = (
    (("dolor toracico", "dolor de pecho"), ("opresivo", "opresion"), ("sudoracion", "nauseas", "falta de aire", "disnea")),
    (("desmayo", "sincope"), ("palpitaciones",)),
    (("vomitos con sangre", "deposiciones negras", "sangrado digestivo", "hematemesis", "melena"),),
    (("perdida de fuerza", "debilidad"), ("controlar la orina", "esfinteres", "incontinencia", "retencion urinaria")),
    (("fractura expuesta", "fractura abierta"),),
    (("quitarse la vida", "suicidio", "ideas suicidas"), ("plan", "planificado")),
    (("erupcion", "exantema"), ("fiebre",), ("ampollas en la boca", "ampollas en mucosas", "ampollas en la mucosa")),
)
# Indicios incompletos: no se permite Regular si están afirmados.
INDICIOS = ("dolor toracico", "dolor de pecho", "desmayo", "sincope", "sangrado", "sangre", "deposiciones negras",
            "perdida de fuerza", "controlar la orina", "esfinteres", "fractura", "quitarse la vida", "suicidio",
            "hacerse dano", "ampollas", "fiebre", "dificultad para respirar")
PREFERENTE = ("persistente", "progresiva", "progresivo", "no mejora", "sin mejoria", "no responde",
              "limita el trabajo", "dificultad para trabajar", "bloqueo al caminar",
              "cambio de color", "cambio de bordes", "baja de peso", "no baja", "sin control",
              "frecuentes", "nuevo", "temor a salir", "crecio", "afecta las manos y el trabajo",
              "desde hace meses", "irradiacion")
REGULAR = ("control de rutina", "control anual", "estable", "bien controlada", "posoperatorio",
           "tamizaje", "certificado", "leve", "sin sintomas", "mejora", "control de la vista",
           "verrugas", "ocasional", "estacional")
NEGACIONES = re.compile(r"\b(?:sin(?!\s+(?:mejoria|control))|no presenta|niega|no refiere|ausencia de|(?<!no se )descarta|no tiene)\b")
CORTE = re.compile(r"[.,;!?\n]|\b(?:pero|aunque|sin embargo|ademas)\b")
# En estos indicadores, la palabra negativa es parte del hallazgo afirmado.
EXCEPCIONES = ("sin mejoria", "sin control", "sin sintomas", "no mejora", "no responde", "no baja")

@dataclass(frozen=True)
class Hallazgo:
    frase: str
    negado: bool
    oracion: int

@dataclass
class Propuesta:
    derivacion_id: str
    especialidad: str
    urgencia: str
    explicacion: str
    confianza: str
    revision_humana: bool
    motivo_revision: str
    motor: str
    evidencia: str
    prioridad_revision: str

def encontrar(texto, frases):
    """Marca negación local: sin X ni Y; no se extiende a otra cláusula."""
    texto = normalizar(texto)
    resultados = []
    for i, oracion in enumerate(re.split(r"[.!?\n]", texto)):
        for segmento in CORTE.split(oracion):
            for frase in sorted(set(frases), key=lambda f: (-len(f), f)):
                for m in re.finditer(r"(?<!\w)" + re.escape(frase) + r"(?!\w)", segmento):
                    prefijo = segmento[:m.start()]
                    # Limita alcance a la cláusula y evita afectar una nueva afirmación.
                    negado = (frase not in EXCEPCIONES and bool(NEGACIONES.search(prefijo)))
                    resultados.append(Hallazgo(frase, negado, i))
    return resultados

def elegir_especialidad(texto, contexto=True):
    todos = {e: encontrar(texto, fs) for e,fs in LEXICO.items()}
    # Un destino explícito fuera de la lista prevalece sobre síntomas de otras áreas.
    if contexto:
        for esp, fs in LEXICO.items():
            for f in fs:
                if re.search(r"\bderivar a\s+" + re.escape(f) + r"\b", normalizar(texto)):
                    return esp, f, False
    puntajes = {e: sum((2 if not h.negado else 1) if contexto else 1
                       for h in set(hs)) for e,hs in todos.items()}
    orden = sorted(ESPECIALIDADES, key=lambda e: -puntajes[e])
    esp = orden[0] if puntajes[orden[0]] else "Otra"
    evidencia = next((h.frase for h in todos[esp] if not h.negado), "")
    if not evidencia and todos[esp]:
        evidencia = todos[esp][0].frase
    empate = not puntajes[orden[0]] or puntajes[orden[0]] == puntajes[orden[1]]
    return esp, evidencia, empate

def evidencia_real(texto, frase):
    """Recupera únicamente una coincidencia del léxico dentro del texto anonimizado."""
    # Para este corpus NFC, los índices coinciden; usar fallback normalizado si no.
    texto = unicodedata.normalize("NFC", texto)
    pos = normalizar(texto).find(frase)
    if frase and pos >= 0:
        return texto[pos:pos+len(frase)].lower()
    for f in ("derivacion", "consulta", "evaluacion", "control", "paciente"):
        p = normalizar(texto).find(f)
        if p >= 0:
            return texto[p:p+len(f)].lower()
    return ""

def construir(ident, esp, urg, evidencia, texto, confianza, motivo, motor, extras=()):
    ev = evidencia_real(texto, evidencia)
    revision = urg in ("Urgente", "Revisión humana") or motor == "respaldo_regla"
    prioridad = "Alta" if urg in ("Urgente", "Revisión humana") else ("Estándar" if revision else "")
    explicacion = f"{motivo}. Dato: «{ev}»." if ev else f"{motivo}. Sin dato verificable del texto."
    for extra in extras:
        if not extra:
            continue
        cita = evidencia_real(texto, extra)
        variante = explicacion[:-1] + f"; «{cita}»."
        if cita and cita not in explicacion and len(variante.split()) <= 30:
            explicacion = variante
    if len(explicacion.split()) > 30:
        raise ValueError("Explicación demasiado extensa")
    return Propuesta(ident, esp, urg, explicacion, confianza, revision,
                     motivo if revision else "", motor, ev, prioridad)

def motor_contextual(ident, texto):
    esp, evid_esp, empate = elegir_especialidad(texto)
    frases = set(INDICIOS + PREFERENTE + REGULAR + tuple(f for regla in ALARMAS for grupo in regla for f in grupo))
    hs = encontrar(texto, frases)
    pos = [h for h in hs if not h.negado]
    # Primero las alarmas: ninguna preferencia o control puede anularlas.
    for regla in ALARMAS:
        for i in sorted({h.oracion for h in pos}):
            coincidencias = [next((h.frase for h in pos if h.oracion == i and h.frase in grupo), None) for grupo in regla]
            if all(coincidencias):
                return construir(ident, esp, "Urgente", coincidencias[0], texto, "alta",
                                 "Alarma concordante con la guía ficticia; revisión prioritaria", "ia_simbolica", coincidencias[1:]+[evid_esp])
    indicio = next((h.frase for h in pos if h.frase in INDICIOS), "")
    if indicio:
        return construir(ident, esp, "Revisión humana", indicio, texto, "baja",
                         "Indicio de alarma incompleto; no se puede descartar urgencia", "ia_simbolica", [evid_esp])
    if empate or (esp == "Otra" and evid_esp == "certificado" and "derivar a" not in normalizar(texto)):
        return construir(ident, esp, "Revisión humana", evid_esp, texto, "baja",
                         "Destino ambiguo o evidencia insuficiente", "ia_simbolica")
    pref = next((h.frase for h in pos if h.frase in PREFERENTE), "")
    if pref:
        return construir(ident, esp, "Preferente", pref, texto, "media",
                         "Criterio de progresión o impacto funcional", "ia_simbolica", [evid_esp])
    reg = next((h.frase for h in pos if h.frase in REGULAR), "")
    if reg:
        return construir(ident, esp, "Regular", reg, texto, "media",
                         "Hallazgo de control, estabilidad o molestia leve; sin alarma detectada", "ia_simbolica", [evid_esp])
    return construir(ident, esp, "Revisión humana", evid_esp, texto, "baja",
                     "No hay evidencia suficiente para asignar urgencia", "ia_simbolica")

# Baseline deliberadamente sencillo: coincidencias literales, sin negación,
# sin combinaciones, sin abstención, ni información aprendida de las etiquetas.
BASE_URGENTE = ("dolor de pecho", "desmayo", "sangrado", "fractura expuesta", "suicidio", "fiebre")
BASE_PREFERENTE = ("persistente", "progresiva", "baja de peso", "lunar", "hipertension", "dolor")
def regla_simple(ident, texto):
    t = normalizar(texto)
    esp, ev, _ = elegir_especialidad(texto, contexto=False)
    for urg, palabras in (("Urgente", BASE_URGENTE), ("Preferente", BASE_PREFERENTE)):
        h = next((p for p in palabras if re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", t)), "")
        if h:
            return construir(ident, esp, urg, h, texto, "media", "Coincidencia literal de la regla base", "regla_simple")
    return construir(ident, esp, "Regular", ev, texto, "baja", "Sin palabra de prioridad en la regla base", "regla_simple")

def clasificar(ident, texto, motor=motor_contextual, simular_fallo=False):
    if not re.fullmatch(r"DER-\d{3,6}", ident):
        raise ValueError("Identificador fuera del esquema permitido")
    limpio, conteos = anonimizar(texto)
    # El único texto que puede recibir el modelo es el anonimizado.
    try:
        if simular_fallo:
            raise TimeoutError("Fallo simulado")
        propuesta = motor(ident, limpio)
        if (propuesta.derivacion_id != ident or propuesta.especialidad not in ESPECIALIDADES
                or propuesta.urgencia not in URGENCIAS or propuesta.confianza not in ("alta","media","baja")
                or len(propuesta.explicacion.split()) > 30
                or not propuesta.evidencia or propuesta.evidencia.lower() not in limpio.lower()
                or any(p.search(propuesta.explicacion) for _,p in PII)):
            raise ValueError("Salida no válida")
        return propuesta, conteos
    except Exception:
        base = regla_simple(ident, limpio)
        # R6: conservar la propuesta base en metadata, pero aplicar resguardo
        # de R3 a cualquier salida no urgente tras un fallo.
        urg = "Urgente" if base.urgencia == "Urgente" else "Revisión humana"
        return construir(ident, base.especialidad, urg, base.evidencia and normalizar(base.evidencia),
                         limpio, "baja", f"Respaldo regla simple ({base.urgencia}); revisar por fallo del motor",
                         "respaldo_regla"), conteos

def leer_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def escribir_csv(path, filas, cols):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)

def ejecutar(entrada, directorio, fallo=False):
    origen = leer_csv(entrada)
    ids = [r["derivacion_id"] for r in origen]
    if len(set(ids)) != len(ids):
        raise ValueError("Identificadores duplicados")
    directorio = Path(directorio)
    directorio.mkdir(parents=True, exist_ok=True)
    propuestas, auditoria = [], []
    for r in origen:
        p, k = clasificar(r["derivacion_id"], r["texto"], simular_fallo=fallo)
        propuestas.append(asdict(p))
        auditoria.append({"derivacion_id": r["derivacion_id"], **k, "total_ocultados": sum(k.values())})
    escribir_csv(directorio/"salida.csv", propuestas, COLUMNAS)
    escribir_csv(directorio/"auditoria.csv", propuestas, tuple(Propuesta.__annotations__))
    escribir_csv(directorio/"revision_humana.csv", sorted([p for p in propuestas if p["revision_humana"]],
                 key=lambda p: (p["urgencia"] != "Urgente", p["derivacion_id"])), tuple(Propuesta.__annotations__))
    escribir_csv(directorio/"privacidad.csv", auditoria, ("derivacion_id",*dict.fromkeys(k for k,_ in PII),"total_ocultados"))
    return propuestas

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrada", required=True)
    parser.add_argument("--salida", default="resultados")
    parser.add_argument("--simular-fallo", action="store_true")
    a = parser.parse_args()
    ejecutar(a.entrada, a.salida, a.simular_fallo)
