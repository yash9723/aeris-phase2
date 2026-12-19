#!/usr/bin/env bash
set -e
# Production server: MediaMTX ingest + nginx/TLS + the server's external network.
DC="docker compose -f docker-compose.yml -f deployment/docker-compose.prod-override.yml --profile live --profile prod"

echo "[+] Pulling latest repository updates..."
git pull

echo "[+] Rebuilding Docker containers..."
$DC build

echo "[+] Restarting services..."
$DC up -d

echo "[+] Update complete. Current status:"
$DC ps
