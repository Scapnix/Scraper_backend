"""
Translation module for scraping workflow.
Translates text files from any language to English using multiple API fallbacks.
"""

import os
import re
import time
import logging
from typing import Optional
from pathlib import Path

# Third-party imports
try:
    from googletrans import Translator as GoogleTranslator
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False

try:
    import deepl
    DEEPL_AVAILABLE = True
except ImportError:
    DEEPL_AVAILABLE = False

try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class TranslationError(Exception):
    """Custom exception for translation errors."""
    pass


class ContentTranslator:
    """Content translator wrapper for web interface."""
    
    def __init__(self, target_language='en'):
        self.target_language = target_language
        self.translator = Translator()
    
    def translate_file(self, file_path):
        """Translate a single file and return result dict."""
        try:
            input_path = Path(file_path)
            if not input_path.exists():
                return {'success': False, 'error': 'File not found'}
            
            # Read the file
            with open(input_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            if not content.strip():
                return {'success': False, 'error': 'File is empty'}
            
            # Translate content
            translated_content = self.translator.translate_text(content, self.target_language)
            
            # Create output path
            output_path = input_path.parent / f"{input_path.stem}_translated{input_path.suffix}"
            
            # Save translated content
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(translated_content)
            
            return {
                'success': True,
                'input_file': str(input_path),
                'output_file': str(output_path),
                'translated_content': translated_content
            }
            
        except Exception as e:
            logger.error(f"Translation error: {e}")
            return {'success': False, 'error': str(e)}
    
    def translate_output_files(self, specific_files=None):
        """Translate output files and return results."""
        try:
            output_dir = Path("output")
            if not output_dir.exists():
                return {'success': False, 'error': 'Output directory not found', 'translated_files': [], 'errors': []}
            
            results = {
                'success': True,
                'translated_files': [],
                'errors': []
            }
            
            # Get files to translate
            if specific_files:
                files_to_translate = [output_dir / f for f in specific_files if (output_dir / f).exists()]
            else:
                files_to_translate = list(output_dir.glob("*.txt"))
            
            for file_path in files_to_translate:
                result = self.translate_file(file_path)
                if result['success']:
                    results['translated_files'].append(result)
                else:
                    results['errors'].append(f"Failed to translate {file_path.name}: {result.get('error', 'Unknown error')}")
            
            return results
            
        except Exception as e:
            logger.error(f"Batch translation error: {e}")
            return {'success': False, 'error': str(e), 'translated_files': [], 'errors': []}
    
    def create_comparison_file(self, original_path, translated_path):
        """Create a comparison HTML file."""
        try:
            # Read both files
            with open(original_path, 'r', encoding='utf-8') as f:
                original_content = f.read()
            
            with open(translated_path, 'r', encoding='utf-8') as f:
                translated_content = f.read()
            
            # Create comparison HTML
            html_content = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <title>Translation Comparison</title>
                <style>
                    body {{ font-family: Arial, sans-serif; margin: 20px; }}
                    .container {{ display: flex; gap: 20px; }}
                    .column {{ flex: 1; }}
                    h2 {{ color: #333; border-bottom: 2px solid #ccc; padding-bottom: 10px; }}
                    .content {{ white-space: pre-wrap; line-height: 1.6; }}
                    .original {{ background-color: #f9f9f9; padding: 15px; border-radius: 5px; }}
                    .translated {{ background-color: #e8f4fd; padding: 15px; border-radius: 5px; }}
                </style>
            </head>
            <body>
                <h1>Translation Comparison</h1>
                <div class="container">
                    <div class="column">
                        <h2>Original ({original_path.name})</h2>
                        <div class="content original">{original_content}</div>
                    </div>
                    <div class="column">
                        <h2>Translated ({translated_path.name})</h2>
                        <div class="content translated">{translated_content}</div>
                    </div>
                </div>
            </body>
            </html>
            """
            
            # Save comparison file
            comparison_dir = Path("translated") / "comparison"
            comparison_dir.mkdir(parents=True, exist_ok=True)
            
            comparison_path = comparison_dir / f"{original_path.stem}_comparison.html"
            with open(comparison_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
            
            return comparison_path
            
        except Exception as e:
            logger.error(f"Comparison file creation error: {e}")
            return None


class Translator:
    """Main translation class with multiple API fallbacks."""
    
    def __init__(self):
        self.google_translator = None
        self.deepl_translator = None
        self.openai_client = None
        
        # Initialize available translators
        self._init_google()
        self._init_deepl()
        self._init_openai()
    
    def _init_google(self):
        """Initialize Google Translate."""
        if GOOGLE_AVAILABLE:
            try:
                self.google_translator = GoogleTranslator()
                logger.info("Google Translate initialized successfully")
            except Exception as e:
                logger.warning(f"Failed to initialize Google Translate: {e}")
    
    def _init_deepl(self):
        """Initialize DeepL translator."""
        if DEEPL_AVAILABLE:
            try:
                api_key = os.getenv('DEEPL_API_KEY')
                if api_key:
                    self.deepl_translator = deepl.Translator(api_key)
                    logger.info("DeepL translator initialized successfully")
                else:
                    logger.warning("DeepL API key not found in environment variables")
            except Exception as e:
                logger.warning(f"Failed to initialize DeepL: {e}")
    
    def _init_openai(self):
        """Initialize OpenAI client."""
        if OPENAI_AVAILABLE:
            try:
                api_key = os.getenv('OPENAI_API_KEY')
                if api_key:
                    self.openai_client = openai.OpenAI(api_key=api_key)
                    logger.info("OpenAI client initialized successfully")
                else:
                    logger.warning("OpenAI API key not found in environment variables")
            except Exception as e:
                logger.warning(f"Failed to initialize OpenAI: {e}")
    
    def detect_language(self, text: str) -> str:
        """Detect the source language of the text."""
        if not text.strip():
            return "en"
        
        # Try Google Translate for language detection
        if self.google_translator:
            try:
                result = self.google_translator.detect(text[:500])
                return result.lang
            except Exception as e:
                logger.warning(f"Google language detection failed: {e}")
        
        # Fallback: simple heuristic detection
        return self._heuristic_language_detection(text)
    
    def _heuristic_language_detection(self, text: str) -> str:
        """Simple heuristic language detection as fallback."""
        sample = text[:200].lower()
        
        # Spanish indicators
        if any(word in sample for word in ['el ', 'la ', 'de ', 'que ', 'en ', 'un ', 'es ', 'se ']):
            return "es"
        
        # French indicators
        if any(word in sample for word in ['le ', 'la ', 'de ', 'du ', 'des ', 'et ', 'est ', 'que ']):
            return "fr"
        
        # German indicators
        if any(word in sample for word in ['der ', 'die ', 'das ', 'und ', 'ist ', 'ich ', 'nicht ', 'mit ']):
            return "de"
        
        # Italian indicators
        if any(word in sample for word in ['il ', 'la ', 'di ', 'che ', 'e ', 'un ', 'per ', 'con ']):
            return "it"
        
        # Portuguese indicators
        if any(word in sample for word in ['o ', 'a ', 'de ', 'que ', 'e ', 'um ', 'para ', 'com ']):
            return "pt"
        
        # Default to English
        return "en"
    
    def _split_text_into_chunks(self, text: str, max_chars: int = 1500) -> list[str]:
        """Split text into safe-size chunks for translation."""
        if len(text) <= max_chars:
            return [text]
        
        chunks = []
        current_chunk = ""
        
        # Split by sentences first
        sentences = re.split(r'(?<=[.!?])\s+', text)
        
        for sentence in sentences:
            if len(current_chunk) + len(sentence) > max_chars and current_chunk:
                chunks.append(current_chunk.strip())
                current_chunk = sentence
            else:
                current_chunk += " " + sentence if current_chunk else sentence
        
        if current_chunk.strip():
            chunks.append(current_chunk.strip())
        
        return chunks
    
    def translate_with_google(self, text: str, target_lang: str = "en") -> Optional[str]:
        """Translate text using Google Translate."""
        if not self.google_translator:
            return None
        
        try:
            result = self.google_translator.translate(text, dest=target_lang)
            return result.text
        except Exception as e:
            logger.warning(f"Google Translate failed: {e}")
            return None
    
    def translate_with_deepl(self, text: str, target_lang: str = "en") -> Optional[str]:
        """Translate text using DeepL."""
        if not self.deepl_translator:
            return None
        
        try:
            deepl_target = "EN-US" if target_lang == "en" else target_lang.upper()
            result = self.deepl_translator.translate_text(text, target_lang=deepl_target)
            return result.text
        except Exception as e:
            logger.warning(f"DeepL translation failed: {e}")
            return None
    
    def translate_with_openai(self, text: str, target_lang: str = "en") -> Optional[str]:
        """Translate text using OpenAI GPT."""
        if not self.openai_client:
            return None
        
        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": f"Translate the following text to {target_lang}. Return only the translation, no explanations."},
                    {"role": "user", "content": text}
                ],
                max_tokens=2000,
                temperature=0.3
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.warning(f"OpenAI translation failed: {e}")
            return None
    
    def translate_text(self, text: str, target_lang: str = "en") -> str:
        """
        Translate text using fallback chain: Google -> DeepL -> OpenAI -> Original.
        Always returns a string, never crashes.
        """
        if not text.strip():
            return text
        
        # Try Google Translate first
        result = self.translate_with_google(text, target_lang)
        if result:
            logger.info("Translation successful with Google Translate")
            return result
        
        # Try DeepL
        result = self.translate_with_deepl(text, target_lang)
        if result:
            logger.info("Translation successful with DeepL")
            return result
        
        # Try OpenAI
        result = self.translate_with_openai(text, target_lang)
        if result:
            logger.info("Translation successful with OpenAI")
            return result
        
        # All methods failed, return original text
        logger.warning("All translation methods failed, returning original text")
        return text


def translate_file(input_path: str) -> None:
    """
    Translate a text file from any language to English.
    
    Args:
        input_path: Path to the input text file in the output/ folder
    """
    try:
        # Validate input path
        input_file = Path(input_path)
        if not input_file.exists():
            raise FileNotFoundError(f"Input file not found: {input_path}")
        
        if not input_file.suffix.lower() == '.txt':
            logger.warning(f"File {input_path} is not a .txt file, proceeding anyway")
        
        # Read input file
        logger.info(f"Reading file: {input_path}")
        with open(input_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        if not content.strip():
            logger.warning("Input file is empty")
            return
        
        # Initialize translator
        translator = Translator()
        
        # Detect source language
        source_lang = translator.detect_language(content)
        logger.info(f"Detected source language: {source_lang}")
        
        if source_lang == "en":
            logger.info("Text is already in English, skipping translation")
            return
        
        # Split into chunks
        chunks = translator._split_text_into_chunks(content)
        logger.info(f"Split text into {len(chunks)} chunks for translation")
        
        # Translate each chunk
        translated_chunks = []
        for i, chunk in enumerate(chunks):
            logger.info(f"Translating chunk {i+1}/{len(chunks)}")
            translated_chunk = translator.translate_text(chunk, "en")
            translated_chunks.append(translated_chunk)
            time.sleep(0.5)  # Rate limiting
        
        # Reassemble translated text
        translated_content = "\n\n".join(translated_chunks)
        
        # Generate output filename in translated/text directory
        translated_dir = Path("translated/text")
        translated_dir.mkdir(parents=True, exist_ok=True)
        output_file = translated_dir / f"{input_file.stem}_en{input_file.suffix}"
        
        # Save translated file
        logger.info(f"Saving translated file: {output_file}")
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(translated_content)
        
        logger.info(f"Translation completed successfully: {output_file}")
        
    except Exception as e:
        logger.error(f"Translation failed: {e}")


if __name__ == "__main__":
    # Example usage
    example_file = "output/scraped_example.txt"
    
    # Check if example file exists, if not create a sample
    if not os.path.exists(example_file):
        os.makedirs("output", exist_ok=True)
        sample_content = """
        Este es un ejemplo de texto en español que necesita ser traducido al inglés.
        El módulo de traducción debería detectar automáticamente el idioma y traducir el contenido.
        """
        with open(example_file, 'w', encoding='utf-8') as f:
            f.write(sample_content)
        print(f"Created sample file: {example_file}")
    
    # Run translation
    print(f"Translating file: {example_file}")
    translate_file(example_file)
