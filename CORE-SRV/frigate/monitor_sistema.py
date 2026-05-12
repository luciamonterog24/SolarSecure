# Importación de librerías
import os
import psutil
from influxdb import InfluxDBClient
import time
import subprocess
from datetime import datetime

# Configuración
INFLUX_HOST = "influx.solarsecure.lab"
INFLUX_DB = "solar_data"

# Cliente para conectarse a InfluxDB
client = InfluxDBClient(
    host=INFLUX_HOST,
    port=8086,
    database=INFLUX_DB
)

# --- FUNCIÓN PARA OBTENER USUARIOS ACTIVOS EN VPN (WIREGUARD) ---

def get_wg_stats():

    try:
        # Ejecuta el comando del sistema para obtener información de WireGuard
        result = subprocess.check_output(
            ["sudo", "wg", "show", "all", "dump"]
        ).decode("utf-8")

        # Divide la salida en líneas
        lines = result.strip().split("\n")

        clientes_conectados = 0

        # Recorre cada línea del resultado
        for line in lines:

            # Divide los campos separados por tabuladores
            data = line.split("\t")

            # Si tiene más de 4 campos, es un cliente (peer)
            if len(data) > 4:

                # Campo 5 = último handshake (timestamp en segundos)
                last_handshake = int(data[4])

                # Si el cliente ha tenido actividad en los últimos 3 minutos
                if (time.time() - last_handshake) < 180:

                    # Se considera activo
                    clientes_conectados += 1

        return clientes_conectados

    except:
        return 0


print(" Monitor de Infraestructura y VPN activo...")


# --- BUCLE PRINCIPAL DE MONITORIZACIÓN ---

while True:

    try:
        # --- RECOLECCIÓN DE MÉTRICAS DEL SISTEMA ---

        # Uso de CPU en porcentaje
        cpu = psutil.cpu_percent(interval=1)

        # Uso de RAM en porcentaje
        ram = psutil.virtual_memory().percent

        # Número de usuarios activos en la VPN
        vpn_users = get_wg_stats()

        # Uso del disco en porcentaje
        disco = psutil.disk_usage('/').percent


        # --- ESTRUCTURA DE DATOS PARA INFLUXDB ---

        json_body = [
            {
                "measurement": "estado_servidor",
                # Nombre de la métrica en la base de datos

                "fields": {
                    "cpu_uso": float(cpu),
                    "ram_uso": float(ram),
                    "vpn_activa": int(vpn_users),
                    "disco_uso": float(disco)
                }
            }
        ]


        # --- ENVÍO DE DATOS A INFLUXDB ---

        client.write_points(json_body)


        # --- LOG POR CONSOLA (PARA VERIFICAR QUE FUNCIONA) ---

        print(
            f"[{datetime.now().strftime('%H:%M:%S')}] "
            f"CPU: {cpu}% | RAM: {ram}% | Disco: {disco}% | VPN: {vpn_users}"
        )


        # Espera 10 segundos antes de la siguiente medición
        time.sleep(10)


    except Exception as e:
        # Si ocurre cualquier error, lo muestra y reintenta
        print(f" Error: {e}")

        # Espera 5 segundos antes de volver a intentar
        time.sleep(5)