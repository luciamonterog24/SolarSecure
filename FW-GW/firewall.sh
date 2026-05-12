#!/bin/bash

# Limpieza de reglas
iptables -F
iptables -t nat -F
iptables -X

# Política por defecto
iptables -P INPUT DROP
iptables -P FORWARD DROP
iptables -P OUTPUT ACCEPT

# Variables
WAN="ens33"
MGMT="ens34"
LAN="ens35"
IOT="ens39"
DMZ="ens40"

MGMT_NET="192.168.198.0/24"
LAN_NET="192.168.10.0/24"
DMZ_NET="192.168.30.0/24"

CORE_IP="192.168.10.10"
NGINX_DMZ_IP="192.168.30.10"

# Mantenimiento de estados
iptables -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Loopback
iptables -A INPUT -i lo -j ACCEPT

############################################
# REGLAS DE INPUT
############################################

# SSH solo desde la red de administración
iptables -A INPUT -i $MGMT -s $MGMT_NET -p tcp --dport 22 -j ACCEPT

# Prometheus desde core-srv
iptables -A INPUT -i $LAN -s $CORE_IP -p tcp --dport 9100 -j ACCEPT

# Ping al firewall solo desde MGMT para diagnóstico
iptables -A INPUT -i $MGMT -p icmp -j ACCEPT

# WireGuard VPN desde Internet
iptables -A INPUT -i $WAN -p udp --dport 51820 -j ACCEPT

# Permitir SSH desde la VPN
iptables -A INPUT -i wg0 -p tcp --dport 22 -j ACCEPT

############################################
# REGLAS DE FORWARD
############################################

# --- ZONA VPN  ---
# Permitir que la VPN acceda a la LAN y a la DMZ
iptables -A FORWARD -i wg0 -o $LAN -j ACCEPT
iptables -A FORWARD -i wg0 -o $DMZ -j ACCEPT

# Permitir consultas DNS desde la VPN hacia el Core
iptables -A FORWARD -i wg0 -o $LAN -p udp --dport 53 -d $CORE_IP -j ACCEPT
iptables -A FORWARD -i $LAN -o wg0 -p udp --sport 53 -s $CORE_IP -j ACCEPT

# Permitir acceso a Grafana desde la VPN
iptables -A FORWARD -i wg0 -o $LAN -p tcp --dport 3000 -d $CORE_IP -j ACCEPT
# Permitir que el Proxy de la DMZ llegue a Grafana en el Core
iptables -A FORWARD -i $DMZ -o $LAN -p tcp --dport 3000 -d $CORE_IP -j ACCEPT

# Permitir tráfico entre clientes VPN (si fuera necesario) y asegurar flujo
iptables -A FORWARD -i wg0 -o wg0 -j ACCEPT

# --- ZONA MGMT (ADMINISTRACIÓN) ---
# Acceso total de administración a las redes internas
iptables -A FORWARD -i $MGMT -o $LAN -j ACCEPT
iptables -A FORWARD -i $MGMT -o $DMZ -j ACCEPT
iptables -A FORWARD -i $MGMT -o $IOT -j ACCEPT

# --- ZONA DMZ (ACCESO A SERVICIOS) ---
# Permitir que el NGINX de la DMZ pida datos al CORE en la LAN (Puerto de Frigate)
iptables -A FORWARD -i $DMZ -o $LAN -p tcp -d $CORE_IP --dport 5000 -j ACCEPT
iptables -A FORWARD -i $DMZ -o $LAN -p tcp -d $CORE_IP --dport 8080 -j ACCEPT

# El NGINX necesita salir a Internet para actualizaciones/mantenimiento
iptables -A FORWARD -i $DMZ -o $WAN -j ACCEPT

# --- ZONA LAN ---
# El CORE necesita salir a Internet (Alertas de Telegram, API Meteorológica)
iptables -A FORWARD -i $LAN -o $WAN -j ACCEPT

# --- ZONA IOT (CÁMARAS Y SENSORES) ---
# Solo salida a Internet (actualizaciones) y bloqueo total hacia redes internas
iptables -A FORWARD -i $IOT -o $WAN -j ACCEPT
iptables -A FORWARD -i $IOT -o $LAN -j DROP

############################################
# REGLAS DE NAT
############################################

# Todo lo que salga por la WAN se traduce a la IP de tu firewall
iptables -t nat -A POSTROUTING -o $WAN -j SNAT --to-source 192.168.1.128

# DNAT: Publicar NGINX (HTTP/80)
iptables -t nat -A PREROUTING -i $WAN -p tcp --dport 80 -j DNAT --to-destination $NGINX_DMZ_IP:80
iptables -A FORWARD -i $WAN -o $DMZ -p tcp -d $NGINX_DMZ_IP --dport 80 -j ACCEPT

# DNAT: Publicar NGINX (HTTPS/443)
iptables -t nat -A PREROUTING -i $WAN -p tcp --dport 443 -j DNAT --to-destination $NGINX_DMZ_IP:443
iptables -A FORWARD -i $WAN -o $DMZ -p tcp -d $NGINX_DMZ_IP --dport 443 -j ACCEPT

# Reglas de bloqueo explícito
iptables -A INPUT -j DROP
iptables -A FORWARD -j DROP

echo "Firewall aplicado"