"""
Main workflow orchestrator for web scraping and content aggregation.
Handles the complete pipeline from URLs to aggregated text output.
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional, Union
from pathlib import Path
import argparse
import json
from datetime import datetime

from web_scraper import WebScraper
from document_extractor import DocumentExtractor
from content_aggregator import ContentAggregator

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class ScrapeWorkflow:
    """Main workflow orchestrator for the complete scraping pipeline."""
    
    def __init__(
        self,
        headless: bool = True,
        enable_ocr: bool = True,
        tesseract_path: Optional[str] = None,
        download_dir: str = "downloads"
    ):
        """
        Initialize the scraping workflow.
        
        Args:
            headless: Run browser in headless mode
            enable_ocr: Enable OCR for scanned documents
            tesseract_path: Path to tesseract executable
            download_dir: Directory for temporary downloads
        """
        self.headless = headless
        self.enable_ocr = enable_ocr
        self.tesseract_path = tesseract_path
        self.download_dir = download_dir
        
        # Initialize components
        self.document_extractor = DocumentExtractor(
            enable_ocr=enable_ocr,
            tesseract_path=tesseract_path
        )
        self.content_aggregator = ContentAggregator()
    
    async def process_single_page(
        self,
        main_page_url: str,
        subpage_urls: List[str] = None,
        uploaded_documents: List[Union[str, Path]] = None
    ) -> Dict[str, Any]:
        """
        Process a single main page with its subpages and documents.
        
        Args:
            main_page_url: The main page URL to scrape
            subpage_urls: List of subpage URLs to scrape
            uploaded_documents: List of uploaded document paths
            
        Returns:
            Aggregated content structure
        """
        if subpage_urls is None:
            subpage_urls = []
        if uploaded_documents is None:
            uploaded_documents = []
        
        logger.info(f"Processing main page: {main_page_url}")
        
        async with WebScraper(headless=self.headless) as scraper:
            # Scrape main page
            logger.info("Scraping main page...")
            main_page_data = await scraper.scrape_page(main_page_url)
            
            # Scrape subpages
            subpages_data = []
            if subpage_urls:
                logger.info(f"Scraping {len(subpage_urls)} subpages...")
                subpages_data = await scraper.scrape_multiple_pages(subpage_urls)
            
            # Extract documents from web pages
            all_document_links = []
            if main_page_data.get("status") == "success":
                all_document_links.extend(main_page_data.get("document_links", []))
            
            for subpage in subpages_data:
                if subpage.get("status") == "success":
                    all_document_links.extend(subpage.get("document_links", []))
            
            # Process document references from web pages (no downloads)
            documents_data = []
            if all_document_links:
                logger.info(f"Processing {len(all_document_links)} document references from web pages...")
                for doc_link in all_document_links:
                    # All document links are now just references - no downloads
                    if doc_link.get("type") == "document_reference":
                        # Create a document reference entry without downloading
                        result = {
                            "filename": doc_link.get("filename", "unknown"),
                            "text": f"Document reference: {doc_link.get('text', 'Unknown document')}",
                            "status": "reference_only",
                            "link_text": doc_link.get("text", ""),
                            "link_type": "document_reference",
                            "url": doc_link.get("url", ""),
                            "file_size": 0,
                            "error": None
                        }
                        documents_data.append(result)
                        logger.info(f"Added document reference: {doc_link.get('text', 'Unknown')} - {doc_link.get('url', '')}")
                    else:
                        # Handle any legacy types that might still exist
                        logger.warning(f"Skipping legacy document type: {doc_link.get('type', 'unknown')} - {doc_link.get('filename', 'Unknown')}")
                        continue
            
            # Extract uploaded documents
            uploaded_docs_data = []
            if uploaded_documents:
                logger.info(f"Extracting {len(uploaded_documents)} uploaded documents...")
                uploaded_docs_data = self.document_extractor.extract_multiple_documents(uploaded_documents)
            
            # Aggregate all content
            logger.info("Aggregating content...")
            result = self.content_aggregator.aggregate_main_page(
                main_page_url,
                main_page_data,
                subpages_data,
                documents_data,
                uploaded_docs_data
            )
            
            return result
    
    async def process_multiple_pages(
        self,
        pages_config: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Process multiple main pages with their respective subpages and documents.
        
        Args:
            pages_config: List of page configurations, each containing:
                - main_page_url: str
                - subpage_urls: List[str] (optional)
                - uploaded_documents: List[str/Path] (optional)
        
        Returns:
            Dictionary with all aggregated pages
        """
        logger.info(f"Processing {len(pages_config)} main pages...")
        
        results = {}
        
        for i, page_config in enumerate(pages_config, 1):
            logger.info(f"Processing page {i}/{len(pages_config)}: {page_config['main_page_url']}")
            
            result = await self.process_single_page(
                page_config["main_page_url"],
                page_config.get("subpage_urls", []),
                page_config.get("uploaded_documents", [])
            )
            
            results[page_config["main_page_url"]] = result
        
        return results
    
    async def process_multiple_pages_combined(
        self,
        pages_config: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Process multiple main pages and combine all content into a single output.
        
        Args:
            pages_config: List of page configurations, each containing:
                - main_page_url: str
                - subpage_urls: List[str] (optional)
                - uploaded_documents: List[str/Path] (optional)
        
        Returns:
            Single combined result with all content aggregated
        """
        logger.info(f"Processing {len(pages_config)} main pages for combined output...")
        
        # Process all pages individually first
        individual_results = {}
        for i, page_config in enumerate(pages_config, 1):
            logger.info(f"Processing page {i}/{len(pages_config)}: {page_config['main_page_url']}")
            
            result = await self.process_single_page(
                page_config["main_page_url"],
                page_config.get("subpage_urls", []),
                page_config.get("uploaded_documents", [])
            )
            
            individual_results[page_config["main_page_url"]] = result
        
        # Combine all results into a single output
        combined_result = self.content_aggregator.combine_multiple_pages(individual_results)
        
        return combined_result
    
    def save_results(
        self,
        results: Dict[str, Any],
        output_dir: str = "output",
        save_json: bool = True,
        save_text: bool = True,
        combined: bool = False
    ) -> None:
        """
        Save aggregated results to files.
        
        Args:
            results: Aggregated results dictionary
            output_dir: Directory to save output files
            save_json: Whether to save JSON format
            save_text: Whether to save text format
            combined: Whether this is a combined result (single file) or individual results
        """
        # Create output directory
        Path(output_dir).mkdir(exist_ok=True)
        
        if combined:
            # Save as single combined file
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # Include milliseconds
            base_filename = f"combined_output_{timestamp}"
            
            if save_json:
                json_file = Path(output_dir) / f"{base_filename}.json"
                with open(json_file, 'w', encoding='utf-8') as f:
                    json.dump(results, f, indent=2, ensure_ascii=False)
                logger.info(f"Saved combined JSON output: {json_file}")
            
            if save_text:
                text_file = Path(output_dir) / f"{base_filename}.txt"
                with open(text_file, 'w', encoding='utf-8') as f:
                    f.write(results["aggregated_text"])
                logger.info(f"Saved combined text output: {text_file}")
        else:
            # Save individual files for each URL
            for main_url, data in results.items():
                # Create safe filename from URL with timestamp for uniqueness
                safe_filename = self._url_to_filename(main_url)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # Include milliseconds
                unique_filename = f"{safe_filename}_{timestamp}"
                
                if save_json:
                    json_file = Path(output_dir) / f"{unique_filename}.json"
                    with open(json_file, 'w', encoding='utf-8') as f:
                        json.dump(data, f, indent=2, ensure_ascii=False)
                    logger.info(f"Saved JSON output: {json_file}")
                
                if save_text:
                    text_file = Path(output_dir) / f"{unique_filename}.txt"
                    with open(text_file, 'w', encoding='utf-8') as f:
                        f.write(data["aggregated_text"])
                    logger.info(f"Saved text output: {text_file}")
    
    def _url_to_filename(self, url: str) -> str:
        """Convert URL to safe filename."""
        import re
        from urllib.parse import urlparse
        
        parsed = urlparse(url)
        domain = parsed.netloc.replace('www.', '')
        path = parsed.path.replace('/', '_').strip('_')
        
        if not path:
            path = 'index'
        
        # Remove invalid filename characters
        safe_name = re.sub(r'[<>:"/\\|?*]', '_', f"{domain}_{path}")
        return safe_name[:100]  # Limit length
    
    def get_statistics(self, results: Dict[str, Any]) -> Dict[str, Any]:
        """Get statistics for the processing results."""
        total_pages = len(results)
        total_sources = sum(data["statistics"]["total_sources"] for data in results.values())
        total_text_length = sum(data["statistics"]["total_text_length"] for data in results.values())
        
        return {
            "total_main_pages": total_pages,
            "total_sources": total_sources,
            "total_text_length": total_text_length,
            "average_text_length": total_text_length / total_pages if total_pages > 0 else 0,
            "pages": list(results.keys())
        }


async def main():
    """Example usage of the ScrapeWorkflow."""
    # Example configuration
    pages_config = [
        {
            "main_page_url": "https://example.com",
            "subpage_urls": [
                "https://example.com/about",
                "https://example.com/contact"
            ],
            "uploaded_documents": []
        }
    ]
    
    # Initialize workflow
    workflow = ScrapeWorkflow(
        headless=True,
        enable_ocr=True
    )
    
    # Process pages
    results = await workflow.process_multiple_pages(pages_config)
    
    # Save results
    workflow.save_results(results, output_dir="output")
    
    # Print statistics
    stats = workflow.get_statistics(results)
    print("\nProcessing Statistics:")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
