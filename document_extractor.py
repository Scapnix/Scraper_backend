"""
Document extraction module for PDF and DOCX files.
Supports text extraction with optional OCR for scanned documents.
"""

import os
import io
import logging
from typing import List, Dict, Optional, Union
from pathlib import Path
import requests
from urllib.parse import urlparse
from datetime import datetime

# Document processing libraries (with fallbacks)
try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False
    logger.warning("pdfplumber not available - PDF text extraction will be limited")

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False
    logger.warning("PyMuPDF not available - PDF processing will be limited")

try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False
    logger.warning("python-docx not available - DOCX processing disabled")

try:
    import pytesseract
    PYTESSERACT_AVAILABLE = True
except ImportError:
    PYTESSERACT_AVAILABLE = False
    logger.warning("pytesseract not available - OCR disabled")

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False
    logger.warning("Pillow not available - image processing disabled")

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DocumentExtractor:
    """Extract text content from PDF and DOCX documents."""
    
    def __init__(self, enable_ocr: bool = True, tesseract_path: Optional[str] = None):
        """
        Initialize the document extractor.
        
        Args:
            enable_ocr: Whether to enable OCR for scanned documents
            tesseract_path: Path to tesseract executable (if not in PATH)
        """
        self.enable_ocr = enable_ocr
        if tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
    
    def _validate_download_url(self, url: str) -> tuple[bool, str, str]:
        """
        Validate if a URL points to a downloadable file by checking Content-Type.
        
        Args:
            url: URL to validate
            
        Returns:
            Tuple of (is_valid, content_type, error_message)
        """
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': '*/*',
                'Accept-Language': 'en-US,en;q=0.9',
                'Accept-Encoding': 'gzip, deflate, br',
                'Connection': 'keep-alive',
            }
            
            # Special handling for EIS.gov.lv URLs - they might require authentication
            if 'eis.gov.lv' in url and 'DownloadDocument' in url:
                # For EIS URLs, be more permissive - they might return 404 or require auth
                # but we should still try to download them
                return True, "application/octet-stream", "EIS download URL (authentication may be required)"
            
            # Make HEAD request to check content type
            response = requests.head(url, timeout=10, headers=headers, allow_redirects=True)
            response.raise_for_status()
            
            content_type = response.headers.get('content-type', '').lower()
            
            # Check if it's a valid document type
            valid_types = [
                'application/pdf',
                'application/msword',
                'application/vnd.openxmlformats-officedocument',
                'application/vnd.ms-excel',
                'application/vnd.openxmlformats-officedocument.spreadsheetml',
                'application/vnd.ms-powerpoint',
                'application/vnd.openxmlformats-officedocument.presentationml',
                'application/zip',
                'application/x-zip-compressed',
                'application/octet-stream',
                'text/plain',
                'text/csv'
            ]
            
            # Check for valid application/* types
            if content_type.startswith('application/'):
                # Allow all application/* types except HTML
                if 'html' not in content_type:
                    return True, content_type, ""
            
            # Check for specific valid types
            for valid_type in valid_types:
                if valid_type in content_type:
                    return True, content_type, ""
            
            # Reject HTML and other non-document types
            if content_type.startswith('text/html') or content_type == 'text/html':
                return False, content_type, "HTML page detected (likely popup/manual download required)"
            
            # If content type is empty or unknown, be cautious
            if not content_type:
                return False, content_type, "No content type detected"
            
            return False, content_type, f"Unsupported content type: {content_type}"
            
        except requests.exceptions.RequestException as e:
            # For EIS URLs, don't fail on request errors - they might need authentication
            if 'eis.gov.lv' in url and 'DownloadDocument' in url:
                return True, "application/octet-stream", f"EIS URL (request failed but may work with auth): {str(e)}"
            return False, "", f"Request failed: {str(e)}"
        except Exception as e:
            return False, "", f"Validation error: {str(e)}"
    
    def extract_from_file(self, file_path: Union[str, Path]) -> Dict[str, str]:
        """
        Extract text from a local file.
        
        Args:
            file_path: Path to the document file
            
        Returns:
            Dictionary with extracted text and metadata
        """
        file_path = Path(file_path)
        
        if not file_path.exists():
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": f"File not found: {file_path}"
            }
        
        try:
            suffix = file_path.suffix.lower()
            if suffix == '.pdf':
                return self._extract_pdf(file_path)
            elif suffix in ['.docx', '.doc']:
                return self._extract_docx(file_path)
            elif suffix in ['.txt', '.rtf']:
                return self._extract_text_file(file_path)
            elif suffix in ['.xlsx', '.xls']:
                return self._extract_excel(file_path)
            elif suffix in ['.pptx', '.ppt']:
                return self._extract_powerpoint(file_path)
            elif suffix in ['.zip', '.rar', '.7z', '.tar', '.gz']:
                return self._extract_archive(file_path)
            else:
                return {
                    "filename": file_path.name,
                    "text": "",
                    "status": "error",
                    "error": f"Unsupported file type: {file_path.suffix}"
                }
        except Exception as e:
            logger.error(f"Error extracting from {file_path}: {str(e)}")
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": str(e)
            }
    
    def extract_from_url(self, url: str, download_dir: str = "downloads", filename: str = None) -> Dict[str, str]:
        """
        Download and extract text from a document URL.
        
        Args:
            url: URL to the document
            download_dir: Directory to save downloaded files
            filename: Optional filename override
            
        Returns:
            Dictionary with extracted text and metadata, or None if URL is invalid
        """
        try:
            # Validate URL before attempting download
            is_valid, content_type, error_message = self._validate_download_url(url)
            
            if not is_valid:
                logger.warning(f"⚠️ Skipped popup/manual download needed: {url} - {error_message}")
                return {
                    "filename": filename or os.path.basename(urlparse(url).path) or "document",
                    "text": "",
                    "status": "skipped",
                    "error": error_message,
                    "url": url,
                    "content_type": content_type
                }
            
            logger.info(f"✅ Valid document URL detected: {url} (Content-Type: {content_type})")
            
            # Create download directory
            os.makedirs(download_dir, exist_ok=True)
            
            # Parse URL to get filename
            parsed_url = urlparse(url)
            if not filename:
                filename = os.path.basename(parsed_url.path)
                if not filename or '.' not in filename:
                    filename = f"document_{hash(url)}.pdf"  # Default to PDF
            
            file_path = os.path.join(download_dir, filename)
            
            # Download the file with proper headers
            logger.info(f"Downloading document from: {url}")
            headers = {
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': '*/*',
                'Accept-Language': 'en-US,en;q=0.9',
                'Accept-Encoding': 'gzip, deflate, br',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1',
            }
            
            response = requests.get(url, stream=True, timeout=30, headers=headers)
            response.raise_for_status()
            
            # Try to get filename from Content-Disposition header
            content_disposition = response.headers.get('Content-Disposition', '')
            if 'filename=' in content_disposition:
                import re
                match = re.search(r'filename[*]?=([^;]+)', content_disposition)
                if match:
                    header_filename = match.group(1).strip('"\'')
                    if header_filename:
                        filename = header_filename
                        file_path = os.path.join(download_dir, filename)
            
            # Determine file extension from content type if not present
            content_type = response.headers.get('content-type', '').lower()
            if '.' not in filename:
                if 'pdf' in content_type:
                    filename += '.pdf'
                elif 'word' in content_type or 'document' in content_type:
                    filename += '.docx'
                elif 'excel' in content_type or 'spreadsheet' in content_type:
                    filename += '.xlsx'
                elif 'powerpoint' in content_type or 'presentation' in content_type:
                    filename += '.pptx'
                elif 'text' in content_type:
                    filename += '.txt'
                elif 'zip' in content_type:
                    filename += '.zip'
                else:
                    filename += '.bin'
                file_path = os.path.join(download_dir, filename)
            
            # Generate unique filename with timestamp
            dir_path = os.path.dirname(file_path)
            filename = os.path.basename(file_path)
            name, ext = os.path.splitext(filename)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # Include milliseconds
            unique_filename = f"{name}_{timestamp}{ext}"
            file_path = os.path.join(dir_path, unique_filename)
            
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            file_size = os.path.getsize(file_path)
            logger.info(f"Downloaded document to: {file_path} ({file_size:,} bytes)")
            
            # Extract text from downloaded file
            result = self.extract_from_file(file_path)
            result["url"] = url
            result["file_size"] = file_size
            result["content_type"] = content_type
            
            # Clean up downloaded file
            try:
                os.remove(file_path)
            except Exception:
                pass  # Ignore cleanup errors
            
            return result
            
        except Exception as e:
            logger.error(f"Error downloading/extracting from {url}: {str(e)}")
            return {
                "filename": filename or os.path.basename(urlparse(url).path) or "document",
                "text": "",
                "status": "error",
                "error": str(e),
                "url": url
            }
    
    def _extract_pdf(self, file_path: Path) -> Dict[str, str]:
        """Extract text from PDF using available libraries."""
        text_content = ""
        
        try:
            # Try pdfplumber first (better for text-based PDFs)
            if PDFPLUMBER_AVAILABLE:
                with pdfplumber.open(file_path) as pdf:
                    for page_num, page in enumerate(pdf.pages, 1):
                        page_text = page.extract_text()
                        if page_text:
                            text_content += f"\n--- Page {page_num} ---\n"
                            text_content += page_text + "\n"
            else:
                logger.warning("pdfplumber not available, skipping PDF text extraction")
            
            # If no text extracted and OCR is enabled, try PyMuPDF with OCR
            if not text_content.strip() and self.enable_ocr and PYMUPDF_AVAILABLE:
                logger.info(f"No text found in PDF, attempting OCR: {file_path}")
                text_content = self._extract_pdf_with_ocr(file_path)
            
            return {
                "filename": file_path.name,
                "text": text_content.strip(),
                "status": "success" if text_content.strip() else "warning",
                "method": "pdfplumber" if text_content.strip() else "ocr"
            }
            
        except Exception as e:
            logger.error(f"Error with pdfplumber, trying PyMuPDF: {str(e)}")
            # Fallback to PyMuPDF
            try:
                doc = fitz.open(file_path)
                for page_num in range(len(doc)):
                    page = doc.load_page(page_num)
                    page_text = page.get_text()
                    if page_text:
                        text_content += f"\n--- Page {page_num + 1} ---\n"
                        text_content += page_text + "\n"
                doc.close()
                
                return {
                    "filename": file_path.name,
                    "text": text_content.strip(),
                    "status": "success" if text_content.strip() else "warning",
                    "method": "pymupdf"
                }
            except Exception as e2:
                logger.error(f"Error with PyMuPDF: {str(e2)}")
                return {
                    "filename": file_path.name,
                    "text": "",
                    "status": "error",
                    "error": f"Both pdfplumber and PyMuPDF failed: {str(e2)}"
                }
    
    def _extract_pdf_with_ocr(self, file_path: Path) -> str:
        """Extract text from PDF using OCR for scanned documents."""
        text_content = ""
        
        if not PYMUPDF_AVAILABLE or not PIL_AVAILABLE or not PYTESSERACT_AVAILABLE:
            logger.warning("OCR dependencies not available, skipping OCR extraction")
            return ""
        
        try:
            doc = fitz.open(file_path)
            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                
                # Convert page to image
                mat = fitz.Matrix(2.0, 2.0)  # Increase resolution
                pix = page.get_pixmap(matrix=mat)
                img_data = pix.tobytes("png")
                
                # Use OCR on the image
                image = Image.open(io.BytesIO(img_data))
                page_text = pytesseract.image_to_string(image, lang='eng')
                
                if page_text.strip():
                    text_content += f"\n--- Page {page_num + 1} (OCR) ---\n"
                    text_content += page_text + "\n"
            
            doc.close()
            return text_content
            
        except Exception as e:
            logger.error(f"OCR extraction failed: {str(e)}")
            return ""
    
    def _extract_docx(self, file_path: Path) -> Dict[str, str]:
        """Extract text from DOCX file."""
        if not DOCX_AVAILABLE:
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": "python-docx not available"
            }
        
        try:
            doc = Document(file_path)
            text_content = ""
            
            # Extract text from paragraphs
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text_content += paragraph.text + "\n"
            
            # Extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    row_text = []
                    for cell in row.cells:
                        if cell.text.strip():
                            row_text.append(cell.text.strip())
                    if row_text:
                        text_content += " | ".join(row_text) + "\n"
            
            return {
                "filename": file_path.name,
                "text": text_content.strip(),
                "status": "success" if text_content.strip() else "warning",
                "method": "python-docx"
            }
            
        except Exception as e:
            logger.error(f"Error extracting DOCX: {str(e)}")
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": str(e)
            }
    
    def extract_multiple_documents(self, document_sources: List[Union[str, Path]]) -> List[Dict[str, str]]:
        """
        Extract text from multiple documents.
        
        Args:
            document_sources: List of file paths or URLs
            
        Returns:
            List of extraction results
        """
        results = []
        
        for source in document_sources:
            if isinstance(source, str) and (source.startswith('http://') or source.startswith('https://')):
                # It's a URL
                result = self.extract_from_url(source)
            else:
                # It's a file path
                result = self.extract_from_file(source)
            
            results.append(result)
        
        return results
    
    def _extract_text_file(self, file_path: Path) -> Dict[str, str]:
        """Extract text from plain text files."""
        try:
            # Try different encodings
            encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
            text_content = ""
            
            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        text_content = f.read()
                    break
                except UnicodeDecodeError:
                    continue
            
            if not text_content:
                # Fallback to binary read
                with open(file_path, 'rb') as f:
                    content = f.read()
                    text_content = content.decode('utf-8', errors='ignore')
            
            return {
                "filename": file_path.name,
                "text": text_content.strip(),
                "status": "success" if text_content.strip() else "warning",
                "method": "text_file"
            }
            
        except Exception as e:
            logger.error(f"Error extracting text file: {str(e)}")
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": str(e)
            }
    
    def _extract_excel(self, file_path: Path) -> Dict[str, str]:
        """Extract text from Excel files."""
        try:
            import pandas as pd
            
            # Read Excel file
            excel_file = pd.ExcelFile(file_path)
            text_content = ""
            
            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
                text_content += f"\n--- Sheet: {sheet_name} ---\n"
                
                # Convert DataFrame to text
                for index, row in df.iterrows():
                    row_text = []
                    for col in df.columns:
                        if pd.notna(row[col]):
                            row_text.append(str(row[col]))
                    if row_text:
                        text_content += " | ".join(row_text) + "\n"
            
            return {
                "filename": file_path.name,
                "text": text_content.strip(),
                "status": "success" if text_content.strip() else "warning",
                "method": "pandas_excel"
            }
            
        except ImportError:
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": "pandas library required for Excel extraction"
            }
        except Exception as e:
            logger.error(f"Error extracting Excel file: {str(e)}")
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": str(e)
            }
    
    def _extract_powerpoint(self, file_path: Path) -> Dict[str, str]:
        """Extract text from PowerPoint files."""
        try:
            from pptx import Presentation
            
            prs = Presentation(file_path)
            text_content = ""
            
            for slide_num, slide in enumerate(prs.slides, 1):
                text_content += f"\n--- Slide {slide_num} ---\n"
                
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        text_content += shape.text + "\n"
            
            return {
                "filename": file_path.name,
                "text": text_content.strip(),
                "status": "success" if text_content.strip() else "warning",
                "method": "python-pptx"
            }
            
        except ImportError:
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": "python-pptx library required for PowerPoint extraction"
            }
        except Exception as e:
            logger.error(f"Error extracting PowerPoint file: {str(e)}")
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": str(e)
            }
    
    def _extract_archive(self, file_path: Path) -> Dict[str, str]:
        """Extract text from archive files (limited support)."""
        try:
            import zipfile
            
            if file_path.suffix.lower() == '.zip':
                text_content = ""
                with zipfile.ZipFile(file_path, 'r') as zip_ref:
                    file_list = zip_ref.namelist()
                    text_content += f"Archive contains {len(file_list)} files:\n"
                    
                    for file_info in file_list[:10]:  # Limit to first 10 files
                        text_content += f"- {file_info}\n"
                    
                    if len(file_list) > 10:
                        text_content += f"... and {len(file_list) - 10} more files\n"
                
                return {
                    "filename": file_path.name,
                    "text": text_content.strip(),
                    "status": "success",
                    "method": "zipfile_listing"
                }
            else:
                return {
                    "filename": file_path.name,
                    "text": f"Archive file: {file_path.name}",
                    "status": "warning",
                    "error": f"Limited support for {file_path.suffix} archives"
                }
                
        except Exception as e:
            logger.error(f"Error extracting archive: {str(e)}")
            return {
                "filename": file_path.name,
                "text": "",
                "status": "error",
                "error": str(e)
            }


# Example usage
def main():
    """Example usage of the DocumentExtractor."""
    extractor = DocumentExtractor(enable_ocr=True)
    
    # Example with local files
    test_files = [
        "sample.pdf",
        "sample.docx"
    ]
    
    for file_path in test_files:
        if os.path.exists(file_path):
            result = extractor.extract_from_file(file_path)
            print(f"File: {result['filename']}")
            print(f"Status: {result['status']}")
            print(f"Text length: {len(result['text'])}")
            print("-" * 50)


if __name__ == "__main__":
    main()
