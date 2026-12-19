#!/usr/bin/env bash
set -e
# Production server: MediaMTX ingest + nginx/TLS + the server's external network.
DC="docker compose -f docker-compose.yml -f deployment/docker-compose.prod-override.yml --profile live --profile prod"

echo "[+] Starting Pushkaralu CCTV & Drone Monitoring stack..."
$DC up -d

echo "[+] Service status:"
$DC ps
