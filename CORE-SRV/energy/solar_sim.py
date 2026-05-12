# Importación de librerías
import requests
import time
import paho.mqtt.client as mqtt
from datetime import datetime
from influxdb import InfluxDBClient

# Configuración
LAT, LON = 37.28, -6.05  # Coordenadas de Coria del Río aprox
BATTERY_CAPACITY = 2400  # Capacidad total de la batería
CONSUMPTION_W = 119  # Estimación de lo que consumiría mi sistema
MQTT_BROKER = "mqtt.solarsecure.lab"  # IP del contenedor mqtt
INFLUX_HOST = "influx.solarsecure.lab"  # IP del contenedor InfluxDB

# Función para recuperar el último nivel de batería
def get_last_battery_value():
    # Busca en la BBDD el último porcentaje registrado y lo convierte en Wh
    try:
        # Conexión con la bbdd
        db = InfluxDBClient(
            host=INFLUX_HOST,
            port=8086,
            database='solar_data'
        )

        # Consulta el último valor guardado en nivel_batería
        result = list(
            db.query(
                'SELECT last(valor) FROM nivel_bateria'
            ).get_points()
        )

        # Y si hay datos guardados:
        if result:
            # Convierte porcentaje en Wh reales
            return (result[0]['last'] * BATTERY_CAPACITY) / 100

    except:
        pass

    # Y si la base de datos está vacía o hay un error, arranca con la batería al 44%
    return 1056.0

# Función principal del sensor solar
def run_sensor():

    # Crea el cliente MQTT
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    # Conecta con Mosquitto
    client.connect(MQTT_BROKER, 1883)

    # Recupera el estado anterior "real" de la batería
    battery_wh = get_last_battery_value()

    while True:

        # Obtener radiación solar real de la API
        rad = requests.get(
            f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&current=shortwave_radiation&timezone=Europe/Madrid"
        ).json()['current']['shortwave_radiation']

        # 'rad' devuelve la radiación solar actual en W/m²
        # 0 de noche, 300 nublado, 800 sol fuerte

        # Cálculo de carga de batería
        battery_wh = max(
            0,  # Mínimo 0%
            min(
                BATTERY_CAPACITY,  # Máximo 2400Wh
                battery_wh +
                ((rad * 2.1 * 2 * 0.20) / 60)  # Energía producida por placas en 1 minuto
                -
                (CONSUMPTION_W / 60)  # Energía consumida por el sistema en 1 minuto
            )
        )

        # Explicación:
        # rad = radiación solar actual
        # 2.1 = es la potencia de la placa
        # 2 = es el número de paneles solares
        # 0.20 = rendimiento del 20%
        # /60 = porque calculamos cada minuto

        # Pasar a porcentaje
        pct = round(
            (battery_wh / BATTERY_CAPACITY) * 100,
            1
        )
        # Convierte los Wh a %

        # Envía los datos por MQTT
        client.publish("energia/bateria", pct)

        # Y muestra por pantalla
        print(f" [{datetime.now().strftime('%d/%m/%Y %H:%M')}] Enviando: {pct}%")

        time.sleep(60)

if __name__ == "__main__":
    run_sensor()