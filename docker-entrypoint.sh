#!/bin/bash
set -e

# Run database migrations before starting the server
echo "Running database migrations..."
cd /app
python -m alembic -c database/alembic.ini upgrade head

# Start the server
echo "Starting uvicorn server..."
exec "$@"
