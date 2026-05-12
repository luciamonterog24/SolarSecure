#!/bin/bash

FECHA=$(date +%Y-%m-%d_%H-%M)
DEST="/home/admin-core-srv/backups/full/$FECHA"

mkdir -p $DEST

echo " Backup completo iniciado..."

# --- CONFIGURACIÓN ---
rsync -av --exclude 'influxdb_data' \
           --exclude 'storage' \
           ~/frigate $DEST/

rsync -av ~/prometheus $DEST/

# --- PIHOLE ---
sudo rsync -av ~/pihole $DEST/

# --- GRAFANA ---
echo " Backup Grafana DB..."
docker exec grafana cp /var/lib/grafana/grafana.db /tmp/grafana.db
docker cp grafana:/tmp/grafana.db $DEST/

# --- INFLUXDB ---
echo " Backup InfluxDB..."
docker exec influxdb influxd backup -portable $DEST/influxdb

# --- LIMPIEZA ---
find /home/admin-core-srv/backups/full/* -mtime +7 -exec rm -rf {} \;

echo " Backup completo terminado"