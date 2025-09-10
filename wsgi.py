#!/usr/bin/env python3
"""
WSGI entry point for deployment on Render or other WSGI servers.
"""

import os
import sys
from pathlib import Path

# Add the current directory to Python path
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir))

# Import the Flask app
from app import app

# This is the WSGI application that servers like Gunicorn will use
application = app

if __name__ == "__main__":
    # For local testing
    app.run(debug=False, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
