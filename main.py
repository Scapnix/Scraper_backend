#!/usr/bin/env python3
"""
Main entry point for the web scraping workflow.
Provides a command-line interface and example usage.
"""

import asyncio
import argparse
import json
import logging
from typing import List, Dict, Any
from pathlib import Path

from scrape_workflow import ScrapeWorkflow

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Web scraping workflow for content aggregation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Scrape a single page
  python main.py --main-pages "https://example.com"
  
  # Scrape multiple pages with subpages
  python main.py --main-pages "https://example.com,https://test.com" --subpages "https://example.com/about,https://example.com/contact"
  
  # Include uploaded documents
  python main.py --main-pages "https://example.com" --uploaded-docs "doc1.pdf,doc2.docx"
  
  # Use configuration file
  python main.py --config config.json
        """
    )
    
    # Input options
    parser.add_argument(
        "--main-pages",
        type=str,
        help="Comma-separated list of main page URLs"
    )
    parser.add_argument(
        "--subpages",
        type=str,
        help="Comma-separated list of subpage URLs"
    )
    parser.add_argument(
        "--uploaded-docs",
        type=str,
        help="Comma-separated list of uploaded document paths"
    )
    parser.add_argument(
        "--config",
        type=str,
        help="Path to JSON configuration file"
    )
    
    # Output options
    parser.add_argument(
        "--output-dir",
        type=str,
        default="output",
        help="Output directory for results (default: output)"
    )
    parser.add_argument(
        "--save-json",
        action="store_true",
        default=True,
        help="Save results in JSON format (default: True)"
    )
    parser.add_argument(
        "--save-text",
        action="store_true",
        default=True,
        help="Save results in text format (default: True)"
    )
    parser.add_argument(
        "--no-json",
        action="store_true",
        help="Don't save JSON format"
    )
    parser.add_argument(
        "--no-text",
        action="store_true",
        help="Don't save text format"
    )
    
    # Processing options
    parser.add_argument(
        "--headless",
        action="store_true",
        default=True,
        help="Run browser in headless mode (default: True)"
    )
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Run browser with GUI"
    )
    parser.add_argument(
        "--enable-ocr",
        action="store_true",
        default=True,
        help="Enable OCR for scanned documents (default: True)"
    )
    parser.add_argument(
        "--disable-ocr",
        action="store_true",
        help="Disable OCR for scanned documents"
    )
    parser.add_argument(
        "--tesseract-path",
        type=str,
        help="Path to tesseract executable"
    )
    
    # Other options
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )
    
    return parser.parse_args()


def load_config(config_path: str) -> List[Dict[str, Any]]:
    """Load configuration from JSON file."""
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        # Handle different config formats
        if isinstance(config, list):
            return config
        elif isinstance(config, dict) and "pages" in config:
            return config["pages"]
        else:
            raise ValueError("Invalid config format. Expected list or dict with 'pages' key.")
    
    except Exception as e:
        logger.error(f"Error loading config file {config_path}: {str(e)}")
        raise


def create_pages_config_from_args(args) -> List[Dict[str, Any]]:
    """Create pages configuration from command line arguments."""
    if not args.main_pages:
        raise ValueError("No main pages specified. Use --main-pages or --config.")
    
    main_pages = [url.strip() for url in args.main_pages.split(',') if url.strip()]
    subpages = [url.strip() for url in args.subpages.split(',')] if args.subpages else []
    uploaded_docs = [path.strip() for path in args.uploaded_docs.split(',')] if args.uploaded_docs else []
    
    # Create configuration for each main page
    pages_config = []
    for main_page in main_pages:
        page_config = {
            "main_page_url": main_page,
            "subpage_urls": subpages.copy(),  # All subpages apply to all main pages
            "uploaded_documents": uploaded_docs.copy()
        }
        pages_config.append(page_config)
    
    return pages_config


async def run_workflow(pages_config: List[Dict[str, Any]], args) -> Dict[str, Any]:
    """Run the complete scraping workflow."""
    # Initialize workflow
    workflow = ScrapeWorkflow(
        headless=args.headless and not args.no_headless,
        enable_ocr=args.enable_ocr and not args.disable_ocr,
        tesseract_path=args.tesseract_path
    )
    
    # Process pages
    logger.info(f"Starting workflow for {len(pages_config)} main pages...")
    results = await workflow.process_multiple_pages(pages_config)
    
    # Save results
    save_json = args.save_json and not args.no_json
    save_text = args.save_text and not args.no_text
    
    if save_json or save_text:
        workflow.save_results(
            results,
            output_dir=args.output_dir,
            save_json=save_json,
            save_text=save_text
        )
    
    return results


def print_results_summary(results: Dict[str, Any]):
    """Print a summary of the processing results."""
    print("\n" + "="*60)
    print("PROCESSING SUMMARY")
    print("="*60)
    
    total_pages = len(results)
    total_sources = sum(data["statistics"]["total_sources"] for data in results.values())
    total_text_length = sum(data["statistics"]["total_text_length"] for data in results.values())
    
    print(f"Total main pages processed: {total_pages}")
    print(f"Total sources aggregated: {total_sources}")
    print(f"Total text length: {total_text_length:,} characters")
    print(f"Average text per page: {total_text_length // total_pages if total_pages > 0 else 0:,} characters")
    
    print("\nPer-page breakdown:")
    for url, data in results.items():
        stats = data["statistics"]
        print(f"  {url}")
        print(f"    - Sources: {stats['total_sources']}")
        print(f"    - Text length: {stats['total_text_length']:,} characters")
        print(f"    - Subpages: {stats['subpages_count']}")
        print(f"    - Documents: {stats['documents_count']}")
        print(f"    - Uploaded docs: {stats['uploaded_documents_count']}")


async def main():
    """Main entry point."""
    args = parse_arguments()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    try:
        # Load configuration
        if args.config:
            pages_config = load_config(args.config)
        else:
            pages_config = create_pages_config_from_args(args)
        
        # Run workflow
        results = await run_workflow(pages_config, args)
        
        # Print summary
        print_results_summary(results)
        
        logger.info("Workflow completed successfully!")
        
    except Exception as e:
        logger.error(f"Workflow failed: {str(e)}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
