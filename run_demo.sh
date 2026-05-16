#!/bin/bash

echo ""
echo "┌─────────────────────────────────────────────────┐"
echo "│   ◈ ORACLE — AI Agent Flight Recorder           │"
echo "│   Forensic Interrogation Platform               │"
echo "└─────────────────────────────────────────────────┘"
echo ""

# Check for .env
if [ ! -f .env ]; then
  echo "⚠  .env file not found. Copying from .env.example..."
  cp .env.example .env
  echo "✓  Created .env — please add your GEMINI_API_KEY"
  echo ""
fi

echo "Starting ORACLE..."
docker compose up -d --build

echo ""
echo "Waiting for services to initialize..."
sleep 8

# Health check
for i in 1 2 3 4 5; do
  if curl -s http://localhost:8080/health > /dev/null 2>&1; then
    echo "✓ Backend healthy"
    break
  fi
  echo "  Waiting for backend... ($i/5)"
  sleep 3
done

echo ""
echo "┌─────────────────────────────────────────────────┐"
echo "│   ORACLE is ready!                              │"
echo "│                                                 │"
echo "│   Dashboard:  http://localhost:3000             │"
echo "│   API:        http://localhost:8080             │"
echo "│   API Docs:   http://localhost:8080/docs        │"
echo "│   Ledger:     http://localhost:8080/ledger      │"
echo "└─────────────────────────────────────────────────┘"
echo ""
echo "Demo order:"
echo ""
echo "  1. Click '📈 The Rogue Trader' — watch bad decision at T+47s"
echo "  2. Drag timeline scrubber to T+47 — see agent state"
echo "  3. Click 'ASK GEMINI ABOUT THIS MOMENT →'"
echo "  4. Watch forensic analysis stream in purple"
echo "  5. Click 'GENERATE POLICY FIX (BLUE TEAM)'"
echo "  6. Click 'APPLY POLICY' to persist the fix"
echo "  7. Click 'EXPORT REPORT' → download forensic PDF"
echo ""
echo "  Scenario 2: 👻 The Data Ghost — HR PII leak"
echo "  Scenario 3: ⚖️  The Compliance Ghost — GDPR x15"
echo ""
