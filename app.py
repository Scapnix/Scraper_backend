#!/usr/bin/env python3
"""
Flask web application for the web scraping workflow.
Provides a clean, minimal Apple-style interface for URL input and file uploads.
"""

import asyncio
import os
import json
import logging
import re
import uuid
from pathlib import Path
from typing import List, Dict, Any
from werkzeug.utils import secure_filename
from flask import Flask, render_template, request, jsonify, send_file, redirect, url_for, session
from flask_cors import CORS

from scrape_workflow import ScrapeWorkflow
from translator import translate_file
from project_summarizer import ProjectSummarizer
import config
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.colors import Color, blue, darkblue, black
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__, static_folder='../frontend/static', template_folder='../frontend/templates')
CORS(app)
app.config['SECRET_KEY'] = config.SECRET_KEY
app.config['UPLOAD_FOLDER'] = config.UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = config.MAX_CONTENT_LENGTH

# Session key for tracking current session files
SESSION_FILES_KEY = 'current_session_files'
SESSION_FILE_PATH = 'current_session.json'

# Set environment variable for Gemini API
os.environ['GEMINI_API_KEY'] = config.GEMINI_API_KEY

# Create directories
os.makedirs(config.UPLOAD_FOLDER, exist_ok=True)
os.makedirs(config.OUTPUT_DIR, exist_ok=True)
os.makedirs(config.TRANSLATED_DIR, exist_ok=True)
os.makedirs(config.SUMMARIES_DIR, exist_ok=True)

# Allowed file extensions
ALLOWED_EXTENSIONS = config.ALLOWED_EXTENSIONS

def allowed_file(filename):
    """Check if file extension is allowed."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_current_session_files():
    """Get current session files from file-based storage."""
    try:
        if os.path.exists(SESSION_FILE_PATH):
            with open(SESSION_FILE_PATH, 'r') as f:
                data = json.load(f)
                return set(data.get('files', []))
    except (json.JSONDecodeError, IOError):
        pass
    return set()

def set_current_session_files(files):
    """Set current session files in file-based storage."""
    try:
        data = {'files': list(files)}
        with open(SESSION_FILE_PATH, 'w') as f:
            json.dump(data, f)
    except IOError:
        pass

def add_to_session_files(filename):
    """Add a file to current session files."""
    current_files = get_current_session_files()
    current_files.add(filename)
    set_current_session_files(current_files)

def clear_session_files():
    """Clear current session files."""
    set_current_session_files(set())

def login_required(f):
    """Decorator to require authentication for routes."""
    from functools import wraps
    
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('authenticated'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Login page and authentication."""
    if request.method == 'GET':
        # If already authenticated, redirect to main page
        if session.get('authenticated'):
            return redirect(url_for('index'))
        return render_template('login.html')
    
    # Handle POST request (login attempt)
    data = request.get_json()
    password = data.get('password', '')
    
    if password == config.ADMIN_PASSWORD:
        session['authenticated'] = True
        return jsonify({'success': True, 'message': 'Login successful'})
    else:
        return jsonify({'success': False, 'message': 'Invalid password'}), 401

@app.route('/logout')
def logout():
    """Logout and clear session."""
    session.clear()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    """Main page with the scraping interface."""
    return render_template('index.html')


@app.route('/clear_session', methods=['POST'])
@login_required
def clear_session():
    """Clear current session files."""
    clear_session_files()
    return jsonify({'success': True, 'message': 'Session cleared successfully'})

@app.route('/scrape', methods=['POST'])
@login_required
def scrape():
    """Handle scraping request."""
    try:
        data = request.get_json()
        print(f"DEBUG: Received data: {data}")
        
        # Extract URLs
        main_urls = [url.strip() for url in data.get('main_urls', '').split('\n') if url.strip()]
        sub_urls = [url.strip() for url in data.get('sub_urls', '').split('\n') if url.strip()]
        
        # Get uploaded files
        uploaded_files = data.get('uploaded_files', [])
        
        # Check if combined output is requested
        combined_output_raw = data.get('combined_output', False)
        combined_output = bool(combined_output_raw) if combined_output_raw is not None else False
        
        if not main_urls:
            return jsonify({'error': 'At least one main URL is required'}), 400
        
        # Get list of files that existed before scraping
        output_dir = Path("output")
        files_before = set()
        if output_dir.exists():
            files_before = {f.name for f in output_dir.glob("*") if f.is_file()}
        print(f"DEBUG: Files before scraping: {files_before}")
        
        # Create pages configuration
        pages_config = []
        for main_url in main_urls:
            page_config = {
                "main_page_url": main_url,
                "subpage_urls": sub_urls.copy(),
                "uploaded_documents": uploaded_files.copy()
            }
            pages_config.append(page_config)
        
        # Run scraping workflow
        async def run_scraping():
            workflow = ScrapeWorkflow(
                headless=True,
                enable_ocr=True
            )
            
            if combined_output:
                # Use combined processing for all URLs
                results = await workflow.process_multiple_pages_combined(pages_config)
                is_combined = True
            else:
                # Use individual processing
                results = await workflow.process_multiple_pages(pages_config)
                is_combined = False
            
            # Save results
            workflow.save_results(
                results,
                output_dir="output",
                save_json=False,
                save_text=True,
                combined=is_combined
            )
            
            return results, is_combined
        
        # Run the async workflow
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            results, is_combined = loop.run_until_complete(run_scraping())
        except Exception as e:
            if "POPUP_DETECTED" in str(e):
                # Handle popup detection - return error message to user
                return jsonify({
                    'error': 'popup_detected',
                    'message': 'Manual download required - popup detected during scraping',
                    'details': 'The scraper detected a popup when trying to download a file. Please manually download the required files and upload them to the website.'
                }), 400
            else:
                # Re-raise other exceptions
                raise e
        finally:
            loop.close()
        
        # Check if results contain popup detection error
        if isinstance(results, dict) and results.get("error") == "popup_detected":
            return jsonify({
                'error': 'popup_detected',
                'message': 'Manual download required - popup detected during scraping',
                'details': 'The scraper detected a popup when trying to download a file. Please manually download the required files and upload them to the website.'
            }), 400
        
        # Check if results contain EIS system error
        if isinstance(results, dict) and results.get("error") == "eis_system_error":
            return jsonify({
                'error': 'eis_system_error',
                'message': 'EIS website is blocking automated access',
                'details': 'The EIS website is returning a system error page. This usually means the website is blocking automated access or the session has expired. Please try again later or access the page manually.'
            }), 400
        
        # Get statistics
        if is_combined:
            # For combined results, the structure is different
            stats = {
                "total_pages": results["statistics"]["total_main_pages"],
                "total_sources": results["statistics"]["total_sources"],
                "total_text_length": results["statistics"]["total_text_length"],
                "combined_output": True,
                "output_files": []
            }
        else:
            # For individual results
            stats = {
                "total_pages": len(results),
                "total_sources": sum(data["statistics"]["total_sources"] for data in results.values()),
                "total_text_length": sum(data["statistics"]["total_text_length"] for data in results.values()),
                "combined_output": False,
                "output_files": []
            }
        
        # Clear previous session files and track new ones
        clear_session_files()
        print(f"DEBUG: Cleared session files. Current session: {get_current_session_files()}")
        
        # List output files and only add newly created ones to session
        if output_dir.exists():
            for file_path in output_dir.glob("*"):
                if file_path.is_file():
                    # Only add to session if this is a new file (not in files_before)
                    if file_path.name not in files_before:
                        add_to_session_files(file_path.name)
                        print(f"DEBUG: Added NEW file {file_path.name} to session. Current session: {get_current_session_files()}")
                    
                    # Always add to stats for display
                    stats["output_files"].append({
                        "name": file_path.name,
                        "size": file_path.stat().st_size,
                        "url": f"/download/{file_path.name}"
                    })
        
        return jsonify({
            'success': True,
            'message': 'Scraping completed successfully',
            'statistics': stats,
            'results': results
        })
        
    except Exception as e:
        logger.error(f"Scraping error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/upload', methods=['POST'])
@login_required
def upload_file():
    """Handle file upload."""
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        return jsonify({
            'success': True,
            'filename': filename,
            'filepath': filepath
        })
    
    return jsonify({'error': 'Invalid file type'}), 400

@app.route('/download/<filename>')
@login_required
def download_file(filename):
    """Download output files."""
    file_path = Path("output") / filename
    if file_path.exists():
        return send_file(file_path, as_attachment=True)
    return jsonify({'error': 'File not found'}), 404

@app.route('/outputs')
@login_required
def list_outputs():
    """List current session output files only."""
    output_dir = Path("output")
    files = []
    current_session_files = get_current_session_files()
    print(f"DEBUG: /outputs endpoint - Current session files: {current_session_files}")
    
    if output_dir.exists():
        all_files = list(output_dir.glob("*"))
        print(f"DEBUG: All files in output directory: {[f.name for f in all_files if f.is_file()]}")
        
        for file_path in output_dir.glob("*"):
            if file_path.is_file() and file_path.name in current_session_files:
                print(f"DEBUG: Including file {file_path.name} in response")
                files.append({
                    "name": file_path.name,
                    "size": file_path.stat().st_size,
                    "modified": file_path.stat().st_mtime,
                    "url": f"/download/{file_path.name}"
                })
    
    print(f"DEBUG: Returning {len(files)} files")
    return jsonify({'files': files})

@app.route('/translate', methods=['POST'])
@login_required
def translate_files():
    """Translate current session output files to English."""
    try:
        # Get current session files
        current_session_files = get_current_session_files()
        translated_files = []
        errors = []
        
        # Translate each file using the new translator module
        for filename in current_session_files:
            try:
                file_path = f"output/{filename}"
                if os.path.exists(file_path):
                    # Use the new translate_file function
                    translate_file(file_path)
                    
                    # Check if translated file was created
                    translated_filename = filename.replace('.txt', '_en.txt')
                    translated_path = f"translated/text/{translated_filename}"
                    
                    if os.path.exists(translated_path):
                        translated_files.append(translated_filename)
                    else:
                        errors.append(f"Translation failed for {filename}")
                else:
                    errors.append(f"File not found: {filename}")
            except Exception as e:
                errors.append(f"Error translating {filename}: {str(e)}")
        
        success = len(translated_files) > 0
        message = f"Translation completed. {len(translated_files)} files translated successfully."
        if errors:
            message += f" {len(errors)} errors occurred."
        
        return jsonify({
            'success': success,
            'message': message,
            'translated_files': translated_files,
            'errors': errors
        })
        
    except Exception as e:
        logger.error(f"Translation error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/translate/<filename>')
@login_required
def translate_single_file(filename):
    """Translate a specific file."""
    try:
        file_path = f"output/{filename}"
        if not os.path.exists(file_path):
            return jsonify({'error': 'File not found'}), 404
        
        # Use the new translate_file function
        translate_file(file_path)
        
        # Check if translated file was created
        translated_filename = filename.replace('.txt', '_en.txt')
        translated_path = f"translated/text/{translated_filename}"
        
        if os.path.exists(translated_path):
            return jsonify({
                'success': True,
                'message': 'File translated successfully',
                'translated_file': translated_filename
            })
        else:
            return jsonify({'error': 'Translation failed'}), 500
            
    except Exception as e:
        logger.error(f"Single file translation error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/translated')
@login_required
def list_translated_files():
    """List current session translated files only."""
    translated_dir = Path("translated")
    files = {
        'json_files': [],
        'text_files': [],
        'comparison_files': []
    }
    current_session_files = get_current_session_files()
    
    if translated_dir.exists():
        # JSON files - only show those from current session
        json_dir = translated_dir / "json"
        if json_dir.exists():
            for file_path in json_dir.glob("*"):
                if file_path.is_file():
                    # Check if this translated file corresponds to a current session file
                    base_name = file_path.name.replace('_translated.json', '')
                    if any(base_name in session_file for session_file in current_session_files):
                        files['json_files'].append({
                            "name": file_path.name,
                            "size": file_path.stat().st_size,
                            "modified": file_path.stat().st_mtime,
                            "url": f"/download_translated/json/{file_path.name}"
                        })
        
        # Text files - only show those from current session
        text_dir = translated_dir / "text"
        if text_dir.exists():
            for file_path in text_dir.glob("*"):
                if file_path.is_file():
                    # Check if this translated file corresponds to a current session file
                    base_name = file_path.name.replace('_en.txt', '')
                    if any(base_name in session_file for session_file in current_session_files):
                        files['text_files'].append({
                            "name": file_path.name,
                            "size": file_path.stat().st_size,
                            "modified": file_path.stat().st_mtime,
                            "url": f"/download_translated/text/{file_path.name}"
                        })
        
        # Comparison files - only show those from current session
        comparison_dir = translated_dir / "comparison"
        if comparison_dir.exists():
            for file_path in comparison_dir.glob("*"):
                if file_path.is_file():
                    # Check if this comparison file corresponds to a current session file
                    base_name = file_path.name.replace('_comparison.html', '')
                    if any(base_name in session_file for session_file in current_session_files):
                        files['comparison_files'].append({
                            "name": file_path.name,
                            "size": file_path.stat().st_size,
                            "modified": file_path.stat().st_mtime,
                            "url": f"/download_translated/comparison/{file_path.name}"
                        })
    
    return jsonify(files)

@app.route('/download_translated/<file_type>/<filename>')
@login_required
def download_translated_file(file_type, filename):
    """Download translated files."""
    if file_type not in ['json', 'text', 'comparison']:
        return jsonify({'error': 'Invalid file type'}), 400
    
    file_path = Path("translated") / file_type / filename
    if file_path.exists():
        return send_file(file_path, as_attachment=True)
    return jsonify({'error': 'File not found'}), 404

@app.route('/view_comparison/<filename>')
@login_required
def view_comparison(filename):
    """View comparison file in browser."""
    file_path = Path("translated") / "comparison" / filename
    if file_path.exists():
        return send_file(file_path)
    return jsonify({'error': 'Comparison file not found'}), 404

@app.route('/summarize', methods=['POST'])
@login_required
def summarize_files():
    """Summarize current session translated files using Gemini API."""
    try:
        # Initialize summarizer with environment variable
        summarizer = ProjectSummarizer()
        
        # Summarize only current session translated files
        current_session_files = get_current_session_files()
        results = summarizer.summarize_translated_files(specific_files=list(current_session_files))
        
        # Add created summary files to current session
        if results['success'] and results['summarized_files']:
            for summary_file in results['summarized_files']:
                summary_filename = summary_file['output_file'].split('/')[-1]
                add_to_session_files(summary_filename)
                print(f"DEBUG: Added summary file {summary_filename} to session")
        
        # Create combined summary if we have multiple summaries
        combined_result = None
        if results['success'] and len(results['summarized_files']) > 1:
            combined_result = summarizer.create_combined_summary(results['summarized_files'])
            if combined_result and combined_result.get('success'):
                combined_filename = combined_result['output_file'].split('/')[-1]
                add_to_session_files(combined_filename)
                print(f"DEBUG: Added combined summary file {combined_filename} to session")
        
        return jsonify({
            'success': results['success'],
            'message': 'Summarization completed successfully' if results['success'] else 'Summarization completed with errors',
            'summarized_files': results['summarized_files'],
            'combined_summary': combined_result,
            'errors': results['errors']
        })
        
    except Exception as e:
        logger.error(f"Summarization error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/summarize/<filename>')
@login_required
def summarize_single_file(filename):
    """Summarize a specific translated file."""
    try:
        # Look for the file in translated directories
        file_path = None
        for subdir in ['text', 'json']:
            potential_path = Path("translated") / subdir / filename
            if potential_path.exists():
                file_path = potential_path
                break
        
        if not file_path:
            return jsonify({'error': 'Translated file not found'}), 404
        
        # Initialize summarizer with environment variable
        summarizer = ProjectSummarizer()
        
        # Summarize the file
        result = summarizer.summarize_file(file_path)
        
        if result['success']:
            return jsonify({
                'success': True,
                'message': 'File summarized successfully',
                'summary_result': result
            })
        else:
            return jsonify({'error': result.get('error', 'Summarization failed')}), 500
            
    except Exception as e:
        logger.error(f"Single file summarization error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/summaries')
@login_required
def list_summaries():
    """List current session summary files only."""
    summaries_dir = Path("summaries")
    files = []
    current_session_files = get_current_session_files()
    
    if summaries_dir.exists():
        for file_path in summaries_dir.glob("*.md"):
            if file_path.is_file():
                # Check if this summary file corresponds to a current session file
                base_name = file_path.name.replace('_summary.md', '')
                if any(base_name in session_file for session_file in current_session_files):
                    files.append({
                        "name": file_path.name,
                        "size": file_path.stat().st_size,
                        "modified": file_path.stat().st_mtime,
                        "url": f"/download_summary/{file_path.name}"
                    })
    
    return jsonify({'files': files})

@app.route('/download_summary/<filename>')
@login_required
def download_summary(filename):
    """Download summary files."""
    file_path = Path("summaries") / filename
    if file_path.exists():
        return send_file(file_path, as_attachment=True)
    return jsonify({'error': 'Summary file not found'}), 404

@app.route('/view_summary/<filename>')
@login_required
def view_summary(filename):
    """View summary file in browser."""
    file_path = Path("summaries") / filename
    if file_path.exists():
        return send_file(file_path)
    return jsonify({'error': 'Summary file not found'}), 404

@app.route('/download_pdf/<filename>')
@login_required
def download_pdf(filename):
    """Convert summary to PDF and download."""
    try:
        # Read the markdown file
        md_file_path = Path("summaries") / filename
        if not md_file_path.exists():
            return jsonify({'error': 'Summary file not found'}), 404
        
        with open(md_file_path, 'r', encoding='utf-8') as f:
            markdown_content = f.read()
        
        # Generate PDF
        pdf_filename = filename.replace('.md', '.pdf')
        pdf_path = Path("summaries") / pdf_filename
        
        # Create PDF with ReportLab
        create_pdf_from_markdown(markdown_content, str(pdf_path))
        
        return send_file(pdf_path, as_attachment=True, download_name=pdf_filename)
        
    except Exception as e:
        logger.error(f"PDF generation error: {str(e)}")
        return jsonify({'error': f'PDF generation failed: {str(e)}'}), 500

def create_pdf_from_markdown(markdown_content, output_path):
    """Create a PDF from markdown content using ReportLab."""
    # Create the PDF document
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=72,
        leftMargin=72,
        topMargin=72,
        bottomMargin=18
    )
    
    # Get styles
    styles = getSampleStyleSheet()
    
    # Create custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        textColor=darkblue,
        alignment=TA_CENTER
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=16,
        spaceAfter=12,
        spaceBefore=20,
        textColor=blue,
        leftIndent=0
    )
    
    body_style = ParagraphStyle(
        'CustomBody',
        parent=styles['Normal'],
        fontSize=11,
        spaceAfter=6,
        alignment=TA_JUSTIFY,
        leftIndent=0
    )
    
    list_style = ParagraphStyle(
        'CustomList',
        parent=styles['Normal'],
        fontSize=11,
        spaceAfter=4,
        leftIndent=20,
        bulletIndent=10
    )
    
    # Parse markdown and create story
    story = []
    lines = markdown_content.split('\n')
    
    for line in lines:
        line = line.strip()
        
        if not line:
            story.append(Spacer(1, 6))
            continue
            
        # Handle headers
        if line.startswith('# '):
            story.append(Paragraph(line[2:], title_style))
            story.append(Spacer(1, 12))
        elif line.startswith('## '):
            story.append(Paragraph(line[3:], heading_style))
            story.append(Spacer(1, 8))
        elif line.startswith('### '):
            story.append(Paragraph(line[4:], heading_style))
            story.append(Spacer(1, 6))
        # Handle list items
        elif line.startswith('- '):
            # Clean up the list item text
            list_text = line[2:].strip()
            # Handle bold text in list items
            list_text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', list_text)
            story.append(Paragraph(f"• {list_text}", list_style))
        # Handle regular text
        else:
            # Handle bold text
            line = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', line)
            if line:
                story.append(Paragraph(line, body_style))
    
    # Build the PDF
    doc.build(story)

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5001)
