#!/usr/bin/env python3
"""
Simple script to run the web application.
"""

import os
import sys
from pathlib import Path

# Add the current directory to Python path
sys.path.insert(0, str(Path(__file__).parent))

import config
from app import app

if __name__ == '__main__':
    print("Starting ScrapeSummary Web Interface...")
    print(f"Open your browser and go to: http://{config.FLASK_HOST}:{config.FLASK_PORT}")
    print("Press Ctrl+C to stop the server")
    
    app.run(
        debug=config.FLASK_DEBUG,
        host=config.FLASK_HOST,
        port=config.FLASK_PORT,
        use_reloader=False  # Disable reloader to avoid issues with async code
    )
