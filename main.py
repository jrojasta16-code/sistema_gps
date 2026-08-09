import math
import csv
import sqlite3
from io import StringIO
from datetime import datetime
from typing import Dict, List

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse

app = FastAPI(title="Sistema de Monitoreo de Flota - KALA TANTA")

def init_db():
    conn = sqlite3.connect("flota.db")
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS historial_recorridos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT,
            unidad TEXT,
            origen TEXT,
            destino TEXT,
            hora_salida TEXT,
            hora_llegada TEXT,
            duracion TEXT
        )
    ''')
    conn.commit()
    conn.close()

init_db()

ultimas_ubicaciones: Dict[str, dict] = {}

PUNTO_A = {"lat": -12.046374, "lon": -77.042793, "nombre": "Punto A (Centro de Lima)"}
PUNTO_B = {"lat": -12.089700, "lon": -77.033100, "nombre": "Punto B (San isidro)"}

UNIDADES_INICIALES = ["UNIDAD-01", "UNIDAD-02", "UNIDAD-03", "UNIDAD-04"]

for uid in UNIDADES_INICIALES:
    ultimas_ubicaciones[uid] = {
        "unidad_id": uid,
        "lat": -12.046374,
        "lon": -77.042793,
        "km_hoy": 0.0,
        "estado": "Punto A (Centro de Lima)",
        "ultima_salida": datetime.now().strftime("%H:%M:%S"),
        "ultima_actualizacion": datetime.now().strftime("%H:%M:%S")
    }

def calcular_distancia(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

def detectar_geocerca(lat: float, lon: float) -> str:
    dist_a = calcular_distancia(lat, lon, PUNTO_A["lat"], PUNTO_A["lon"])
    dist_b = calcular_distancia(lat, lon, PUNTO_B["lat"], PUNTO_B["lon"])
    
    if dist_a < dist_b:
        return PUNTO_A["nombre"]
    else:
        return PUNTO_B["nombre"]

@app.get("/api/traccar")
def recibir_traccar(id: str, lat: float, lon: float):
    hora_actual = datetime.now().strftime("%H:%M:%S")
    fecha_actual = datetime.now().strftime("%Y-%m-%d")
    nuevo_estado = detectar_geocerca(lat, lon)
    
    if id not in ultimas_ubicaciones:
        ultimas_ubicaciones[id] = {
            "unidad_id": id,
            "lat": lat,
            "lon": lon,
            "km_hoy": 0.0,
            "estado": nuevo_estado,
            "ultima_salida": hora_actual,
            "ultima_actualizacion": hora_actual
        }
    else:
        prev = ultimas_ubicaciones[id]
        dist = calcular_distancia(prev["lat"], prev["lon"], lat, lon)
        prev["km_hoy"] = round(prev["km_hoy"] + dist, 2)
        prev["lat"] = lat
        prev["lon"] = lon
        prev["ultima_actualizacion"] = hora_actual
        
        if prev["estado"] != nuevo_estado:
            origen = prev["estado"]
            
            conn = sqlite3.connect("flota.db")
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO historial_recorridos (fecha, unidad, origen, destino, hora_salida, hora_llegada, duracion)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (fecha_actual, id, origen, nuevo_estado, prev["ultima_salida"], hora_actual, "1 min"))
            conn.commit()
            conn.close()

            prev["estado"] = nuevo_estado
            prev["ultima_salida"] = hora_actual

    return {"status": "ok", "unidad": ultimas_ubicaciones[id]}

@app.get("/api/unidades")
def obtener_unidades():
    return list(ultimas_ubicaciones.values())

@app.get("/api/reportes")
def obtener_reportes():
    conn = sqlite3.connect("flota.db")
    cursor = conn.cursor()
    cursor.execute("SELECT fecha, unidad, origen, destino, hora_salida, hora_llegada, duracion FROM historial_recorridos")
    filas = cursor.fetchall()
    conn.close()
    
    return [
        {
            "fecha": f[0], "unidad_id": f[1], "origen": f[2], 
            "destino": f[3], "hora_salida": f[4], "hora_llegada": f[5], "duracion_min": f[6]
        }
        for f in filas
    ]

@app.get("/api/exportar-excel")
def exportar_excel():
    output = StringIO()
    output.write('\ufeff')
    writer = csv.writer(output, delimiter=';')
    writer.writerow(["Fecha", "Unidad", "Origen", "Destino", "Hora Salida", "Hora Llegada", "Duración (min)"])
    
    conn = sqlite3.connect("flota.db")
    cursor = conn.cursor()
    cursor.execute("SELECT fecha, unidad, origen, destino, hora_salida, hora_llegada, duracion FROM historial_recorridos")
    filas = cursor.fetchall()
    conn.close()

    for f in filas:
        writer.writerow(f)
    
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8-sig",
        headers={"Content-Disposition": "attachment; filename=Reporte_Flota_KalaTanta.csv"}
    )

app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)