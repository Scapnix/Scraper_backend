#!/usr/bin/env python3
"""
Configuration file for the ScrapeSummary application.
Loads configuration from environment variables with secure defaults.
"""

import os
from pathlib import Path

# Load environment variables from .env file if it exists
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # dotenv not available, continue without it
    pass

# =============================================================================
# API KEYS (Required)
# =============================================================================

# Gemini API Configuration (Required for summarization)
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
if not GEMINI_API_KEY:
    raise ValueError(
        "GEMINI_API_KEY environment variable is required. "
        "Please set it in your .env file or environment."
    )

# =============================================================================
# FLASK APPLICATION SECURITY (Required)
# =============================================================================

# Flask Secret Key (Required for session management)
SECRET_KEY = os.getenv('SECRET_KEY')
if not SECRET_KEY:
    raise ValueError(
        "SECRET_KEY environment variable is required. "
        "Please set it in your .env file or environment."
    )

# Admin Password (Required for web interface access)
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD')
if not ADMIN_PASSWORD:
    raise ValueError(
        "ADMIN_PASSWORD environment variable is required. "
        "Please set it in your .env file or environment."
    )

# =============================================================================
# APPLICATION CONFIGURATION
# =============================================================================

# Upload Configuration
UPLOAD_FOLDER = os.getenv('UPLOAD_FOLDER', '../uploads')
MAX_CONTENT_LENGTH = int(os.getenv('MAX_CONTENT_LENGTH', 100 * 1024 * 1024))  # 100MB max file size

# Directory Configuration
OUTPUT_DIR = os.getenv('OUTPUT_DIR', '../output')
TRANSLATED_DIR = os.getenv('TRANSLATED_DIR', '../translated')
SUMMARIES_DIR = os.getenv('SUMMARIES_DIR', '../summaries')

# =============================================================================
# WEB SERVER CONFIGURATION
# =============================================================================

# Flask Development Server Settings
FLASK_HOST = os.getenv('FLASK_HOST', '127.0.0.1')
FLASK_PORT = int(os.getenv('FLASK_PORT', 5001))
FLASK_DEBUG = os.getenv('FLASK_DEBUG', 'True').lower() in ('true', '1', 'yes', 'on')

# =============================================================================
# BROWSER AUTOMATION (Optional)
# =============================================================================

# Tesseract OCR Path (Optional - for document OCR)
TESSERACT_PATH = os.getenv('TESSERACT_PATH')

# =============================================================================
# LOGGING CONFIGURATION
# =============================================================================

# Log Level
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')

# =============================================================================
# FILE HANDLING
# =============================================================================

# Allowed file extensions
ALLOWED_EXTENSIONS = {
    'pdf', 'doc', 'docx', 'txt', 'rtf', 'xls', 'xlsx', 'ppt', 'pptx', 
    'odt', 'ods', 'odp', 'pages', 'numbers', 'key'
}

# =============================================================================
# VALIDATION
# =============================================================================

def validate_config():
    """Validate that all required configuration is present."""
    required_vars = ['GEMINI_API_KEY', 'SECRET_KEY', 'ADMIN_PASSWORD']
    missing_vars = [var for var in required_vars if not globals().get(var)]
    
    if missing_vars:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing_vars)}. "
            "Please check your .env file or environment configuration."
        )
    
    # Create required directories
    for directory in [UPLOAD_FOLDER, OUTPUT_DIR, TRANSLATED_DIR, SUMMARIES_DIR]:
        Path(directory).mkdir(exist_ok=True)
    
    return True

# Validate configuration on import
validate_config()
