# Importación de librerías
import paho.mqtt.client as mqtt
from influxdb import InfluxDBClient
from datetime import datetime
import json

# Configuración
MQTT_BROKER = "mqtt.solarsecure.lab"
INFLUX_HOST = "influx.solarsecure.lab"
INFLUX_DB = "solar_data"
# Datos de conexión a la base de datos InfluxDB

# Cliente para conectarse a InfluxDB
db_client = InfluxDBClient(
    host=INFLUX_HOST,
    port=8086,
    database=INFLUX_DB
)


# --- FUNCIÓN QUE SE EJECUTA CUANDO LLEGA UN MENSAJE MQTT ---

def on_message(client, userdata, msg):

    # Guarda la fecha actual formateada (para logs y almacenamiento)
    fecha_formateada = datetime.now().strftime('%d/%m/%Y %H:%M:%S')

    try:

        # --- CASO 1: DATOS DE BATERÍA ---

        if msg.topic == "energia/bateria":

            # Convierte el mensaje recibido a número decimal
            pct = float(msg.payload.decode())

            # Estructura del dato para InfluxDB
            dato = [
                {
                    "measurement": "nivel_bateria",
                    "fields": {
                        "valor": pct
                    }
                }
            ]

            # Guarda el dato en la base de datos
            db_client.write_points(dato)


        # --- CASO 2: EVENTOS DE SEGURIDAD (FRIGATE) ---

        elif msg.topic == "frigate/events":

            # Convierte el mensaje JSON en diccionario
            data = json.loads(msg.payload.decode())

            # Tipo de evento
            tipo_evento = data.get('type')

            # Solo procesa eventos de inicio o fin
            if tipo_evento in ['new', 'end']:

                # Información del evento
                after = data.get('after', {})

                label = after.get('label', 'unknown')
                # Tipo de objeto detectado (persona, coche, etc)

                camera = after.get('camera', 'unknown')
                # Cámara que detecta

                score = after.get('top_score', 0)
                # Nivel de confianza de la detección

                # Si el evento empieza → 1 (presencia)
                # Si termina → 0 (ausencia)
                valor_final = 1 if tipo_evento == 'new' else 0


                # Estructura del dato para InfluxDB
                dato_seguridad = [
                    {
                        "measurement": "detecciones",

                        # Etiquetas para filtrar luego en Grafana
                        "tags": {
                            "objeto": label,
                            "camara": camera
                        },

                        # Valores que se guardan
                        "fields": {
                            "valor": int(valor_final),       # 1 o 0
                            "confianza": float(score),       # precisión IA
                            "fecha_lectura": fecha_formateada
                        }
                    }
                ]

                # Guarda en la base de datos
                db_client.write_points(dato_seguridad)

                # Mensaje por consola para debug
                estado = "DENTRO" if valor_final == 1 else "FUERA"

                print(f" [{fecha_formateada}]  {label.upper()} en {camera}: {estado}")


    except Exception as e:
        # Manejo de errores
        print(f"  Error: {e}")


# --- CONFIGURACIÓN DEL CLIENTE MQTT ---

# Crea el cliente MQTT
mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

# Define la función que se ejecuta al recibir mensajes
mqtt_client.on_message = on_message

# Conecta con el broker MQTT
mqtt_client.connect(MQTT_BROKER, 1883)

# Se suscribe a dos topics:
# - batería
# - eventos de seguridad
mqtt_client.subscribe([
    ("energia/bateria", 0),
    ("frigate/events", 0)
])


# --- ARRANQUE DEL SISTEMA ---

print(" Escribano Dual Pro activo. Pulso de seguridad sincronizado...")

# Bucle infinito escuchando mensajes
mqtt_client.loop_forever()