import os
import sys
from pathlib import Path

# Add the project root to sys.path so backend imports work
sys.path.append(str(Path(__file__).parent.parent))

from backend.main import app

# Vercel needs the app to be named 'app'
# This file serves as the entry point for Vercel Serverless Functions
