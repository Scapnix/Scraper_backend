# ScrapeSummary Backend

Backend API and services for the ScrapeSummary web scraping and content aggregation platform.

## Features

- **Web Scraping**: Extract content from web pages and documents
- **AI Translation**: Translate content to English using Google Gemini
- **AI Summarization**: Generate structured project summaries
- **File Processing**: Support for PDF, DOC, TXT, and other formats
- **REST API**: Flask-based web API
- **Command Line Interface**: Full CLI for automation and scripting

## Quick Start

### 1. Setup Environment

```bash
python setup_env.py
```

This will create a `.env` file from the template. Edit it with your API keys and passwords.

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the Web API

```bash
python run_web.py
```

The API will be available at `http://127.0.0.1:5001`

### 4. Run Command Line Interface

```bash
python main.py --main-pages "https://example.com"
```

## Configuration

The application requires the following environment variables:

- `GEMINI_API_KEY`: Google Gemini API key (required)
- `SECRET_KEY`: Flask session secret (required)
- `ADMIN_PASSWORD`: Web interface password (required)

Optional:
- `DEEPL_API_KEY`: For high-quality translation
- `OPENAI_API_KEY`: For GPT-based translation

## API Endpoints

### Authentication
- `POST /login` - Login with admin password
- `GET /logout` - Logout and clear session

### Scraping
- `POST /scrape` - Start scraping workflow
- `POST /upload` - Upload documents
- `GET /outputs` - List output files
- `GET /download/<filename>` - Download output files

### Translation
- `POST /translate` - Translate all session files
- `POST /translate/<filename>` - Translate specific file
- `GET /translated` - List translated files
- `GET /download_translated/<type>/<filename>` - Download translated files

### Summarization
- `POST /summarize` - Generate project summaries
- `POST /summarize/<filename>` - Summarize specific file
- `GET /summaries` - List summary files
- `GET /download_summary/<filename>` - Download summary files
- `GET /download_pdf/<filename>` - Download PDF version of summary

## Command Line Usage

```bash
# Basic scraping
python main.py --main-pages "https://example.com"

# Multiple pages with subpages
python main.py --main-pages "https://site1.com,https://site2.com" --subpages "https://site1.com/about"

# Include uploaded documents
python main.py --main-pages "https://example.com" --uploaded-docs "doc1.pdf,doc2.docx"

# Use configuration file
python main.py --config config.json

# Run with GUI browser (for debugging)
python main.py --main-pages "https://example.com" --no-headless

# Disable OCR
python main.py --main-pages "https://example.com" --disable-ocr
```

## Architecture

### Core Components

- **ScrapeWorkflow**: Main orchestration class for scraping operations
- **WebScraper**: Browser automation and web content extraction
- **ContentAggregator**: Content processing and aggregation
- **DocumentExtractor**: Document parsing and text extraction
- **Translator**: AI-powered translation services
- **ProjectSummarizer**: AI-powered summarization using Gemini

### File Structure

```
├── app.py                  # Flask web application
├── config.py              # Configuration management
├── main.py                # Command-line interface
├── run_web.py             # Web server runner
├── setup_env.py           # Environment setup
├── scrape_workflow.py     # Main scraping logic
├── web_scraper.py         # Web scraping utilities
├── content_aggregator.py  # Content processing
├── document_extractor.py  # Document parsing
├── html_filter.py         # HTML content filtering
├── translator.py          # Translation services
├── project_summarizer.py  # AI summarization
├── environment_config.txt # Environment template
└── requirements.txt       # Python dependencies
```

## Development

### Adding New Features

1. Create new modules in the backend directory
2. Update `app.py` to add new API endpoints
3. Update `main.py` to add new CLI options
4. Update this README with new functionality

### Testing

```bash
# Test CLI functionality
python main.py --help

# Test web API
python run_web.py
# Then test endpoints with curl or Postman
```

## Dependencies

See `requirements.txt` for the complete list of Python dependencies. Key dependencies include:

- Flask: Web framework
- Selenium: Browser automation
- BeautifulSoup: HTML parsing
- Google Generative AI: AI summarization
- ReportLab: PDF generation
- python-dotenv: Environment management

## License

This project is part of the ScrapeSummary platform.
