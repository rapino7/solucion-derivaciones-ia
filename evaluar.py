"""Evaluación reproducible de las etiquetas entregadas. No entrena ni ajusta el modelo."""
import argparse
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from componente import (clasificar, regla_simple, anonimizar, leer_csv, escribir_csv,
                        ejecutar, URGENCIAS, ESPECIALIDADES)

def fraccion(n, d):
    return round(n/d, 6) if d else None

def evaluar_filas(pares, nombre):
    n = len(pares)
    urg = [(r,p) for r,p in pares if r["urgencia"] == "Urgente"]
    cubiertos = [(r,p) for r,p in pares if p["urgencia"] != "Revisión humana"]
    correctos = sum(r["urgencia"] == p["urgencia"] for r,p in pares)
    return {
        "motor": nombre, "n": n, "urgentes_reales": len(urg),
        "urgentes_detectadas": sum(p["urgencia"] == "Urgente" for r,p in urg),
        "urgentes_a_revision": sum(p["urgencia"] == "Revisión humana" for r,p in urg),
        "urgentes_a_preferente": sum(p["urgencia"] == "Preferente" for r,p in urg),
        "urgentes_a_regular": sum(p["urgencia"] == "Regular" for r,p in urg),
        "sensibilidad_segura": fraccion(sum(p["urgencia"] in ("Urgente","Revisión humana") for r,p in urg), len(urg)),
        "sensibilidad_urgente_estricta": fraccion(sum(p["urgencia"]=="Urgente" for r,p in urg),len(urg)),
        "exactitud_urgencia": fraccion(correctos,n),
        "exactitud_especialidad": fraccion(sum(r["especialidad"]==p["especialidad"] for r,p in pares),n),
        "exactitud_conjunta": fraccion(sum(r["especialidad"]==p["especialidad"] and r["urgencia"]==p["urgencia"] for r,p in pares),n),
        "abstenciones": n-len(cubiertos), "cobertura_urgencia": fraccion(len(cubiertos),n),
        "exactitud_urgencia_sin_abstenciones": fraccion(correctos,len(cubiertos)),
        "tasa_revision_operativa": fraccion(sum(p["revision_humana"] for r,p in pares),n),
        "falsas_alarmas_urgentes": sum(r["urgencia"]!="Urgente" and p["urgencia"]=="Urgente" for r,p in pares),
    }

def matriz(pares, campo, clases_reales, clases_pred, path):
    c = Counter((r[campo],p[campo]) for r,p in pares)
    escribir_csv(path,[{"real":r,**{p:c[r,p] for p in clases_pred}} for r in clases_reales],("real",*clases_pred))

def evaluar(entrada, etiquetas, salida):
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    datos = leer_csv(entrada); labs = leer_csv(etiquetas)
    index = {r["derivacion_id"]:r for r in datos}
    if len(index)!=len(datos): raise ValueError("IDs repetidos en entrada")
    if len(set(r["derivacion_id"] for r in labs))!=len(labs): raise ValueError("Etiquetas duplicadas")
    if not all(r["derivacion_id"] in index and r["especialidad"] in ESPECIALIDADES and r["urgencia"] in URGENCIAS[:3] for r in labs):
        raise ValueError("Etiquetas inválidas o sin texto")
    propuestas = {p["derivacion_id"]:p for p in ejecutar(entrada,salida)}
    base = {i:asdict(regla_simple(i,anonimizar(r["texto"])[0])) for i,r in index.items()}
    escribir_csv(salida/"salida_regla_simple.csv",list(base.values()),("derivacion_id","especialidad","urgencia","explicacion","confianza"))
    pares = {"ia_simbolica":[(r,propuestas[r["derivacion_id"]]) for r in labs],
             "regla_simple":[(r,base[r["derivacion_id"]]) for r in labs]}
    res = [evaluar_filas(v,k) for k,v in pares.items()]
    escribir_csv(salida/"metricas.csv",res,tuple(res[0]))
    (salida/"metricas.json").write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding="utf-8")
    filas = []
    for motor, ps in pares.items():
        matriz(ps,"urgencia",URGENCIAS[:3],URGENCIAS,salida/f"matriz_urgencia_{motor}.csv")
        matriz(ps,"especialidad",ESPECIALIDADES,ESPECIALIDADES,salida/f"matriz_especialidad_{motor}.csv")
        for r,p in ps:
            filas.append({"motor":motor,"derivacion_id":r["derivacion_id"],"especialidad_real":r["especialidad"],
                          "especialidad_propuesta":p["especialidad"],"urgencia_real":r["urgencia"],
                          "urgencia_propuesta":p["urgencia"],"senal_de_alarma_real":r["senal_de_alarma"],
                          "revision_humana":p["revision_humana"],"explicacion":p["explicacion"],
                          "error_especialidad":r["especialidad"]!=p["especialidad"],
                          "error_urgencia":r["urgencia"]!=p["urgencia"]})
    escribir_csv(salida/"evaluacion_40.csv",filas,tuple(filas[0]))
    escribir_csv(salida/"errores.csv",[f for f in filas if f["error_especialidad"] or f["error_urgencia"]],tuple(filas[0]))
    print(json.dumps(res,ensure_ascii=False,indent=2))
    return res

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--entrada",required=True); p.add_argument("--etiquetas",required=True); p.add_argument("--salida",default="resultados")
    a=p.parse_args(); evaluar(a.entrada,a.etiquetas,a.salida)
