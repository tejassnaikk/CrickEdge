#!/bin/bash
# deploy.sh — EC2 setup script for CrickEdge backend
# Run this ONCE after SSH-ing into your t2.micro instance:
#   ssh -i your-key.pem ec2-user@<ec2-public-ip>
#   chmod +x deploy.sh && ./deploy.sh

set -e

echo "=============================="
echo " CrickEdge — EC2 Setup Script"
echo "=============================="

# Detect OS (Amazon Linux 2023 vs Ubuntu)
if command -v apt-get &>/dev/null; then
    PKG="apt"
    sudo apt-get update -y
    sudo apt-get install -y python3 python3-pip git
elif command -v yum &>/dev/null; then
    PKG="yum"
    sudo yum update -y
    sudo yum install -y python3 python3-pip git
else
    echo "ERROR: Unsupported OS. Install Python 3, pip, and git manually."
    exit 1
fi

echo "[1/6] System packages installed."

# Clone repo (or pull if already cloned)
REPO_URL="https://github.com/tejassnaikk/CrickEdge.git"
REPO_DIR="$HOME/CrickEdge"

if [ -d "$REPO_DIR/.git" ]; then
    echo "[2/6] Repo exists — pulling latest..."
    cd "$REPO_DIR" && git pull
else
    echo "[2/6] Cloning repo..."
    git clone "$REPO_URL" "$REPO_DIR"
    cd "$REPO_DIR"
fi

echo "[3/6] Installing Python dependencies..."
pip3 install -r backend/requirements.txt --quiet

# Set up environment file
if [ ! -f "$REPO_DIR/backend/.env" ]; then
    cp "$REPO_DIR/backend/.env.example" "$REPO_DIR/backend/.env"
    echo ""
    echo "  *** ACTION REQUIRED ***"
    echo "  Edit $REPO_DIR/backend/.env and add your ODDS_API_KEY."
    echo "  You can get a free key at https://the-odds-api.com"
    echo ""
fi

# Generate models with synthetic data if models don't exist
if [ ! -f "$REPO_DIR/models/ipl_model.pkl" ]; then
    echo "[4/6] Training models with synthetic data (first-run)..."
    cd "$REPO_DIR"
    pip3 install -r requirements.txt --quiet
    python3 test_pipeline.py
else
    echo "[4/6] Models already exist — skipping training."
fi

echo "[5/6] Starting backend..."
cd "$REPO_DIR/backend"

# Kill any existing uvicorn process
pkill -f "uvicorn main:app" 2>/dev/null || true
sleep 1

# Start in background, writing logs to ~/crickedge.log
nohup uvicorn main:app --host 0.0.0.0 --port 8000 > ~/crickedge.log 2>&1 &
UVICORN_PID=$!

sleep 3
if kill -0 "$UVICORN_PID" 2>/dev/null; then
    echo "[6/6] Backend started. PID: $UVICORN_PID"
    echo ""
    # Fetch public IP
    PUBLIC_IP=$(curl -s http://169.254.169.254/latest/meta-data/public-ipv4 2>/dev/null || echo "<your-ec2-ip>")
    echo "  Backend URL:  http://$PUBLIC_IP:8000"
    echo "  Health check: http://$PUBLIC_IP:8000/health"
    echo "  Logs:         tail -f ~/crickedge.log"
    echo ""
    echo "  Next step: Update VITE_API_URL in Vercel to http://$PUBLIC_IP:8000"
    echo "  then redeploy the frontend."
else
    echo "ERROR: Backend failed to start. Check ~/crickedge.log"
    exit 1
fi

echo "=============================="
echo " Setup complete!"
echo "=============================="
