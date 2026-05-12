# Importación de librerías
import os
import paho.mqtt.client as mqtt
import requests
import json
import telebot
from telebot import types
from influxdb import InfluxDBClient
import time
import threading
import sys

# --- CONFIGURACIÓN ---

TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
FRIGATE_URL = "http://frigate.solarsecure.lab:5000"
MQTT_BROKER = "mqtt.solarsecure.lab"

if not TOKEN or not CHAT_ID:
    print(" ERROR: Variables de entorno no cargadas")
    exit(1)

# Configuración InfluxDB
INFLUX_HOST = 'influx.solarsecure.lab'
INFLUX_PORT = 8086
INFLUX_DB = 'solar_data'
# Datos para conectarse a la base de datos donde guardas la batería

bot = telebot.TeleBot(TOKEN)
# Inicializa el bot de Telegram

eventos_procesados = set()
# Lista para guardar IDs de eventos ya enviados (evitar duplicados)


# --- FUNCIONES DEL BOT (INTERACCIÓN) ---

@bot.message_handler(commands=['start', 'menu'])
def send_welcome(message):

    # Crea un teclado con botones en Telegram
    markup = types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)

    # Botones disponibles
    btn_status = types.KeyboardButton('🔋 Estado Batería')
    btn_cam = types.KeyboardButton('📸 Captura Actual')

    # Añade los botones al teclado
    markup.add(btn_status, btn_cam)

    # Mensaje inicial del bot
    bot.send_message(
        message.chat.id,
        "🌞 *SolarSecure Bot Activo*\nSistema de seguridad y energía monitorizado.",
        reply_markup=markup,
        parse_mode="Markdown"
    )


# --- CONSULTA DE BATERÍA DESDE INFLUXDB ---

@bot.message_handler(func=lambda message: message.text == '🔋 Estado Batería')
def battery_status(message):

    try:
        # Conexión a InfluxDB
        client_influx = InfluxDBClient(host=INFLUX_HOST, port=INFLUX_PORT)
        client_influx.switch_database(INFLUX_DB)

        # Consulta el último valor guardado en "nivel_bateria"
        query = 'SELECT valor FROM "nivel_bateria" ORDER BY time DESC LIMIT 1'

        res_bat = client_influx.query(query)
        puntos_bat = list(res_bat.get_points())

        # Si hay datos en la base de datos
        if puntos_bat:

            # Extrae el porcentaje de batería
            porcentaje = puntos_bat[0]['valor']

            # Lógica para iconos según nivel
            if porcentaje > 70:
                icono = "🟢"
            elif porcentaje > 25:
                icono = "🟡"
            else:
                icono = "🔴"

            # Mensaje formateado
            texto = (
                f" *REPORTE DE ENERGÍA*\n\n"
                f"{icono} *Batería:* {porcentaje}%\n"
                f" *Hora:* {time.strftime('%H:%M:%S')}\n"
                f" _Consulta exitosa en InfluxDB_"
            )

            # Respuesta al usuario
            bot.reply_to(message, texto, parse_mode="Markdown")

        else:
            # Si no hay datos en la base de datos
            bot.reply_to(message, " No se encontraron registros en 'nivel_bateria'.")

    except Exception as e:
        # Manejo de errores
        print(f"Error InfluxDB: {e}")
        bot.reply_to(message, f" Error al consultar la base de datos.")


# --- CAPTURA ACTUAL DE LA CÁMARA (FRIGATE) ---

@bot.message_handler(func=lambda message: message.text == '📸 Captura Actual')
def send_live_snap(message):

    try:
        # Pide a Frigate la última imagen de la cámara
        foto_res = requests.get(
            f"{FRIGATE_URL}/api/camara_solar/latest.jpg",
            timeout=5
        )

        # Si la imagen se obtiene correctamente
        if foto_res.status_code == 200:

            # Envía la foto al usuario
            bot.send_photo(
                message.chat.id,
                foto_res.content,
                caption="📸 Vista actual de la cámara"
            )

        else:
            # Si falla Frigate
            bot.reply_to(message, " Frigate no pudo generar la captura.")

    except Exception as e:
        # Error de conexión o petición
        bot.reply_to(message, f" Error de cámara: {e}")


# --- LÓGICA MQTT (ALERTAS DE FRIGATE) ---

def on_message(client, userdata, message):

    try:
        # Convierte el mensaje recibido (JSON) en diccionario
        data = json.loads(message.payload.decode('utf-8'))

        # Parte importante del evento
        after = data.get('after', {})
        event_type = data.get("type")

        # ID del evento (único)
        event_id = after.get('id')

        # Tipo de objeto detectado (person, car, etc)
        objeto = after.get('label')

        # Solo actúa si es persona o coche y no se ha enviado antes
        if (
            event_type == "new"
            and objeto in ["person", "car"]
            and event_id not in eventos_procesados
        ):

            # URL de la imagen del evento
            foto_url = f"{FRIGATE_URL}/api/events/{event_id}/snapshot.jpg"
            print(f"Evento detectado: {objeto} | ID: {event_id}")

            foto_res = requests.get(foto_url, timeout=10)

            # Si la imagen se obtiene correctamente
            if foto_res.status_code == 200:

                # Envía alerta con foto al Telegram
                print("Enviando alerta a Telegram...")
                bot.send_photo(
                    CHAT_ID,
                    foto_res.content,
                    caption=f" ALERTA: {objeto.upper()} detectado"
                )

                # Guarda el evento para no repetirlo
                eventos_procesados.add(event_id)

    except Exception as e:
        # Error procesando el mensaje MQTT
        print(f"Error procesando MQTT: {e}")


# --- ARRANQUE DEL SISTEMA ---

try:

    # 1. CONFIGURACIÓN MQTT

    mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    # Cuando llegue un mensaje, ejecuta on_message
    mqtt_client.on_message = on_message

    # Conecta al broker MQTT
    mqtt_client.connect(MQTT_BROKER, 1883)

    # Se suscribe al topic de eventos de Frigate
    mqtt_client.subscribe("frigate/events")

    # Empieza a escuchar en segundo plano
    mqtt_client.loop_start()

    print(" Bot operativo y conectado a MQTT/InfluxDB.")

    # 2. BOT TELEGRAM (ESCUCHA INFINITA)

    bot.infinity_polling()
    # Mantiene el bot siempre activo esperando mensajes

except KeyboardInterrupt:
    print("\n Apagando bot...")
    sys.exit(0)