#!/usr/bin/env bash
# backend/init_db/01_create_databases.sh
# Runs once on first container startup to create per-service databases
# and enable the TimescaleDB extension on the metrics DB.
set -e

echo "Creating PingU databases..."

for db in pingu_auth pingu_config pingu_metrics pingu_alerting; do
    psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" \
         -tc "SELECT 1 FROM pg_database WHERE datname = '$db'" \
    | grep -q 1 || \
    psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" \
         -c "CREATE DATABASE $db"
    echo "  OK: $db"
done

# Enable TimescaleDB on the metrics database
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d pingu_metrics \
     -c "CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;"

echo "Database initialisation complete."
