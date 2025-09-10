#!/usr/bin/env python3
"""
Test script to verify all imports work correctly.
"""

import sys
import os

def test_imports():
    """Test all critical imports."""
    try:
        print("Testing imports...")
        
        # Test basic imports
        import asyncio
        import json
        import logging
        import re
        import uuid
        from pathlib import Path
        from typing import List, Dict, Any
        print("✓ Basic imports successful")
        
        # Test Flask imports
        from flask import Flask, render_template, request, jsonify, send_file, redirect, url_for, session
        from flask_cors import CORS
        from werkzeug.utils import secure_filename
        print("✓ Flask imports successful")
        
        # Test reportlab imports
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
        from reportlab.lib.colors import Color, blue, darkblue, black
        from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
        print("✓ ReportLab imports successful")
        
        # Test playwright imports
        from playwright.async_api import async_playwright, Page, Browser
        print("✓ Playwright imports successful")
        
        # Test document processing imports
        import pdfplumber
        import fitz  # PyMuPDF
        from docx import Document
        import pytesseract
        from PIL import Image
        print("✓ Document processing imports successful")
        
        # Test other dependencies
        import requests
        from bs4 import BeautifulSoup
        import google.generativeai as genai
        print("✓ Other dependencies successful")
        
        # Test local imports
        import config
        from html_filter import HTMLFilter
        print("✓ Local module imports successful")
        
        print("\n🎉 All imports successful! The application should deploy correctly.")
        return True
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False

if __name__ == "__main__":
    success = test_imports()
    sys.exit(0 if success else 1)
