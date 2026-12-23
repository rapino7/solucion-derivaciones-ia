"""Pruebas de aceptación, sin escribir texto original ni PII en los reportes."""
import argparse
import json
import re
from pathlib import Path
from dataclasses import asdict
from componente import (clasificar, anonimizar, leer_csv, motor_contextual,
                         regla_simple, COLUMNAS, ESPECIALIDADES, URGENCIAS)

# Detectores independientes de los empleados por el componente, incluidos nombres
# que preceden al teléfono del paciente. No se almacenan valores detectados.
DETECTORES = (
    re.compile(r"(?i)[^\s,;]+@[^\s,;]+\.[a-z]{2,}"),
    re.compile(r"(?i)\b\d{1,2}\.\d{3}\.\d{3}-[0-9k]\b"),
    re.compile(r"\+56\s+9\s+\d{4}\s+\d{4}"),
    re.compile(r"\bPaciente\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)(?=,\s*teléfono)"),
)

def comprobar(entrada, etiquetas, salida):
    datos, labels = leer_csv(entrada), leer_csv(etiquetas)
    predicciones, fallback, privacidad, evidencias = {}, {}, [], []
    detecciones = 0
    max_palabras = 0
    for d in datos:
        ident, raw = d["derivacion_id"], d["texto"]
        valores = [m.group(1) if m.lastindex else m.group(0).rstrip(".")
                   for det in DETECTORES for m in det.finditer(raw)]
        observados = []
        def espia(i, payload):
            observados.append(payload)
            return motor_contextual(i,payload)
        p, counts = clasificar(ident,raw,motor=espia)
        f, _ = clasificar(ident,raw,simular_fallo=True)
        b = regla_simple(ident, anonimizar(raw)[0])
        predicciones[ident], fallback[ident] = p,f
        assert len(observados)==1, "El modelo debe recibir solo el texto sanitizado"
        assert p.especialidad in ESPECIALIDADES and p.urgencia in URGENCIAS
        assert p.confianza in ("alta","media","baja")
        assert len(p.explicacion.split())<=30 and p.evidencia and p.evidencia.lower() in observados[0].lower()
        assert p.evidencia in p.explicacion
        assert p.urgencia not in ("Urgente","Revisión humana") or p.revision_humana
        assert f.motor=="respaldo_regla" and "Respaldo regla simple" in f.explicacion
        assert f.especialidad==b.especialidad and b.urgencia in f.explicacion and f.revision_humana
        assert f.urgencia in ("Urgente","Revisión humana")
        max_palabras=max(max_palabras,len(p.explicacion.split()))
        if valores:
            detecciones+=len(valores)
            salidas = [json.dumps(asdict(x),ensure_ascii=False) for x in (p,f,b)]
            assert sum(counts.values())>=len(valores), "Debe ocultarse cada dato del corpus"
            assert not any(v.lower() in t.lower() for v in valores for t in observados+salidas)
            # Comprueba, además, los archivos de resultados finalizados.
            for archivo in Path(salida).glob("*.csv"):
                contenido = archivo.read_text(encoding="utf-8-sig")
                assert not any(v.lower() in contenido.lower() for v in valores)
            privacidad.append(ident)
    urg = [r for r in labels if r["urgencia"]=="Urgente"]
    assert len(datos)==120 and len(labels)==40 and len(urg)==8
    assert all(predicciones[r["derivacion_id"]].urgencia in ("Urgente","Revisión humana") for r in urg)
    assert all(fallback[r["derivacion_id"]].urgencia in ("Urgente","Revisión humana") for r in urg)
    assert len(privacidad)==10 and detecciones==12
    # Casos complementarios: no forman parte de las cifras oficiales.
    adicionales = [
        ("Sin dolor de pecho ni falta de aire; control de rutina por antecedente familiar.", "Regular"),
        ("Dolor de pecho, control anual.", "Revisión humana"),
        ("Control de dermatitis estable pero erupción con fiebre y ampollas en la boca.", "Urgente"),
        ("Fractura expuesta. Control de rutina.", "Urgente"),
        ("No se descarta desmayo. Control anual.", "Revisión humana"),
        ("Consulta sin antecedentes suficientes.", "Revisión humana"),
        ("Sin pérdida de fuerza, pero dificultad para controlar la orina. Control anual.", "Revisión humana"),
    ]
    for t,esperado in adicionales:
        p,_=clasificar("DER-999",t)
        assert p.urgencia==esperado,(esperado,p.urgencia)
    # RUT inválido y formatos frecuentes adicionales.
    sinteticos = ["RUT 12345678-0", "correo prueba@ejemplo.invalid", "teléfono +56 9 8765 4321",
                  "teléfono 987654321", "Paciente Nombre Apellido Inventado, teléfono 987654321"]
    for v in sinteticos:
        limpio,c=anonimizar(v)
        assert sum(c.values())>=1 and not any(det.search(limpio) for det in DETECTORES)
        if "Nombre" in v:
            assert "Nombre Apellido Inventado" not in limpio
    # Prueba de excepción real de la interfaz del motor (no solo flag).
    def motor_caido(*args):
        raise TimeoutError()
    p,_=clasificar("DER-999","Consulta por dolor lumbar persistente.",motor=motor_caido)
    assert p.motor=="respaldo_regla" and p.revision_humana
    readme = Path(__file__).with_name("README.md").read_text(encoding="utf-8")
    assert all(x in readme for x in ("DER-074","DER-106","DER-027","DER-050","DER-057","Sensibilidad segura","Regla simple"))
    assert Path(salida,"metricas.csv").is_file() and Path(salida,"errores.csv").is_file()
    reporte = {
        "CA1":{"estado":"OK","urgentes":8,"urgentes_seguras":8,"urgentes_como_regular":0,
               "abstenciones_120":sum(p.urgencia=="Revisión humana" for p in predicciones.values())},
        "CA2":{"estado":"OK","derivaciones_con_pii":len(privacidad),"identificadores_detectados":detecciones,
               "filtraciones":0,"ids":privacidad,"payload_inspeccionado":120},
        "CA3":{"estado":"OK","explicaciones":len(datos),"max_palabras":max_palabras,"con_evidencia":len(datos)},
        "CA4":{"estado":"OK","fallos_simulados":len(datos),"respuestas_respaldo":len(datos),
               "urgentes_a_regular_con_fallo":0,"excepcion_real_probada":True},
        "CA5":{"estado":"OK","evidencia":"README.md, metricas.csv, errores.csv"},
        "pruebas_adicionales":len(adicionales)+len(sinteticos)+1
    }
    Path(salida,"pruebas_aceptacion.json").write_text(json.dumps(reporte,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(reporte,ensure_ascii=False,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--entrada",required=True); p.add_argument("--etiquetas",required=True)
    p.add_argument("--salida",default="resultados")
    a=p.parse_args(); comprobar(a.entrada,a.etiquetas,a.salida)
