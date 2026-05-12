# Importación de librerías
import paho.mqtt.client as mqtt
import subprocess

# Configuración
MQTT_BROKER = "mqtt.solarsecure.lab"

# funciones para no repetir código

def gestionar_servicio(nombre, accion):
    """
    Lanza un comando docker: 'docker start nombre' o 'docker stop nombre'.
    """
    subprocess.run(["docker", accion, nombre], capture_output=True)

def esta_corriendo(nombre):
    """
    Pregunta a Docker si el contenedor está activo.
    Retorna True si está funcionando, False si está parado.
    """
    check = subprocess.run(
        ["docker", "inspect", "-f", "{{.State.Running}}", nombre],
        capture_output=True, text=True
    )
    return "true" in check.stdout

# procesamiento de mensajes

def on_message(client, userdata, msg):

    try:
        # Decodificamos el mensaje (que viene como texto) y lo pasamos a número decimal
        pct = float(msg.payload.decode())

        # modo crítico por debajo del 15%
        # Prioridad absoluta: Ahorrar energía para que no se apague el servidor Core.
        if pct < 15.0:
            print(f" [!] ALERTA: Batería Crítica ({pct}%). Aplicando apagado de emergencia.")
            gestionar_servicio("frigate", "stop")
            gestionar_servicio("grafana", "stop")

        # modo ahorro, entre el 15% y el 40%
        # Prioridad: Mantener la seguridad activa, pero sacrificar el dashboard visual.
        elif 15.0 <= pct < 40.0:
            print(f" [-] MODO AHORRO ({pct}%). Optimizando consumo.")
            if not esta_corriendo("frigate"):
                gestionar_servicio("frigate", "start")

            # mantengo Grafana apagado para seguir ahorrando un poco de CPU
            gestionar_servicio("grafana", "stop")

        # modo normal por encima del 40%
        else:
            if not esta_corriendo("frigate") or not esta_corriendo("grafana"):
                print(f" [+] MODO NORMAL ({pct}%). Restableciendo todos los servicios.")
                gestionar_servicio("frigate", "start")
                gestionar_servicio("grafana", "start")

    except Exception as e:
        print(f" Error en el procesamiento de la lógica: {e}")

# conexión mqtt

# crea el cliente
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

# le decimos qué función debe ejecutar cuando reciba un mensaje
client.on_message = on_message

# nos conectamos al broker
client.connect(MQTT_BROKER, 1883)

# nos suscribimos al canal de la batería
client.subscribe("energia/bateria")

print(">>> Cerebro de Automatización SolarSecure: Activo y escuchando...")

client.loop_forever()