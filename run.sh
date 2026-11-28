#!/bin/bash

echo ""
echo "====================================================="
echo "  SMART PARKING IoT SYSTEM — Ms Lohar 2026"
echo "====================================================="
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] Python3 not found. Install it first."
    exit 1
fi

echo "[1/3] Installing dependencies..."
pip3 install -r requirements.txt --quiet

echo "[2/3] Dependencies ready!"
echo "[3/3] Starting server..."
echo ""
echo "  Open browser: http://127.0.0.1:5000"
echo "  Press Ctrl+C to stop."
echo ""

python3 app.py
