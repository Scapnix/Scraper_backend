"""
Content aggregation module that combines web page content and documents
into structured output with source traceability.
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import json
from html_filter import HTMLFilter

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ContentAggregator:
    """Aggregate content from web pages and documents with source tracking."""
    
    def __init__(self):
        """Initialize the content aggregator."""
        self.aggregated_data = {}
        self.html_filter = HTMLFilter()
    
    def aggregate_main_page(
        self,
        main_page_url: str,
        main_page_data: Dict[str, Any],
        subpages_data: List[Dict[str, Any]] = None,
        documents_data: List[Dict[str, Any]] = None,
        uploaded_documents: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Aggregate all content for a main page.
        
        Args:
            main_page_url: The main page URL
            main_page_data: Scraped data from the main page
            subpages_data: List of scraped subpage data
            documents_data: List of extracted document data
            uploaded_documents: List of uploaded document data
            
        Returns:
            Aggregated content structure
        """
        if subpages_data is None:
            subpages_data = []
        if documents_data is None:
            documents_data = []
        if uploaded_documents is None:
            uploaded_documents = []
        
        # Initialize aggregated text
        aggregated_text = ""
        source_mapping = []
        
        # Add main page content
        if main_page_data.get("status") == "success" and main_page_data.get("text"):
            main_text = main_page_data["text"]
            # Filter HTML content to ensure clean text
            main_text = self.html_filter.filter_html(main_text)
            aggregated_text += f"=== MAIN PAGE: {main_page_url} ===\n\n"
            aggregated_text += main_text + "\n\n"
            source_mapping.append({
                "type": "main_page",
                "url": main_page_url,
                "title": main_page_data.get("title", ""),
                "text_length": len(main_text)
            })
        
        # Add subpages content
        subpages_processed = []
        for subpage in subpages_data:
            if subpage.get("status") == "success" and subpage.get("text"):
                subpage_text = subpage["text"]
                # Filter HTML content to ensure clean text
                subpage_text = self.html_filter.filter_html(subpage_text)
                aggregated_text += f"=== SUBPAGE: {subpage['url']} ===\n\n"
                aggregated_text += subpage_text + "\n\n"
                
                subpages_processed.append({
                    "url": subpage["url"],
                    "title": subpage.get("title", ""),
                    "text": subpage_text,
                    "text_length": len(subpage_text)
                })
                
                source_mapping.append({
                    "type": "subpage",
                    "url": subpage["url"],
                    "title": subpage.get("title", ""),
                    "text_length": len(subpage_text)
                })
        
        # Add documents from web pages
        documents_processed = []
        for doc in documents_data:
            if doc.get("status") == "success" and doc.get("text"):
                doc_text = doc["text"]
                # Filter HTML content to ensure clean text
                doc_text = self.html_filter.filter_html(doc_text)
                aggregated_text += f"=== DOCUMENT: {doc.get('filename', 'Unknown')} ===\n\n"
                aggregated_text += doc_text + "\n\n"
                
                documents_processed.append({
                    "filename": doc.get("filename", "Unknown"),
                    "url": doc.get("url", ""),
                    "text": doc_text,
                    "text_length": len(doc_text)
                })
                
                source_mapping.append({
                    "type": "document",
                    "filename": doc.get("filename", "Unknown"),
                    "url": doc.get("url", ""),
                    "text_length": len(doc_text)
                })
        
        # Add uploaded documents
        uploaded_processed = []
        for doc in uploaded_documents:
            if doc.get("status") == "success" and doc.get("text"):
                doc_text = doc["text"]
                # Filter HTML content to ensure clean text
                doc_text = self.html_filter.filter_html(doc_text)
                aggregated_text += f"=== UPLOADED DOCUMENT: {doc.get('filename', 'Unknown')} ===\n\n"
                aggregated_text += doc_text + "\n\n"
                
                uploaded_processed.append({
                    "filename": doc.get("filename", "Unknown"),
                    "text": doc_text,
                    "text_length": len(doc_text)
                })
                
                source_mapping.append({
                    "type": "uploaded_document",
                    "filename": doc.get("filename", "Unknown"),
                    "text_length": len(doc_text)
                })
        
        # Create the aggregated structure
        result = {
            "main_page_url": main_page_url,
            "main_page_title": main_page_data.get("title", ""),
            "timestamp": datetime.now().isoformat(),
            "subpages": subpages_processed,
            "documents": documents_processed,
            "uploaded_documents": uploaded_processed,
            "aggregated_text": aggregated_text.strip(),
            "source_mapping": source_mapping,
            "statistics": {
                "total_sources": len(source_mapping),
                "main_page_length": len(main_page_data.get("text", "")),
                "subpages_count": len(subpages_processed),
                "documents_count": len(documents_processed),
                "uploaded_documents_count": len(uploaded_processed),
                "total_text_length": len(aggregated_text.strip())
            }
        }
        
        # Store in aggregated data
        self.aggregated_data[main_page_url] = result
        
        logger.info(f"Aggregated content for {main_page_url}: {result['statistics']['total_text_length']} characters")
        
        return result
    
    def aggregate_multiple_pages(
        self,
        pages_data: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Aggregate content for multiple main pages.
        
        Args:
            pages_data: List of page data dictionaries with structure:
                {
                    "main_page_url": str,
                    "main_page_data": dict,
                    "subpages_data": list,
                    "documents_data": list,
                    "uploaded_documents": list
                }
        
        Returns:
            Dictionary with all aggregated pages
        """
        results = {}
        
        for page_data in pages_data:
            main_url = page_data["main_page_url"]
            result = self.aggregate_main_page(
                main_url,
                page_data["main_page_data"],
                page_data.get("subpages_data", []),
                page_data.get("documents_data", []),
                page_data.get("uploaded_documents", [])
            )
            results[main_url] = result
        
        return results
    
    def get_aggregated_text(self, main_page_url: str) -> str:
        """Get the aggregated text for a specific main page."""
        if main_page_url in self.aggregated_data:
            return self.aggregated_data[main_page_url]["aggregated_text"]
        return ""
    
    def get_source_mapping(self, main_page_url: str) -> List[Dict[str, Any]]:
        """Get the source mapping for a specific main page."""
        if main_page_url in self.aggregated_data:
            return self.aggregated_data[main_page_url]["source_mapping"]
        return []
    
    def export_to_json(self, output_file: str, main_page_url: Optional[str] = None) -> None:
        """
        Export aggregated data to JSON file.
        
        Args:
            output_file: Path to output JSON file
            main_page_url: Specific page to export (if None, exports all)
        """
        if main_page_url:
            data_to_export = {main_page_url: self.aggregated_data[main_page_url]}
        else:
            data_to_export = self.aggregated_data
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data_to_export, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Exported aggregated data to {output_file}")
    
    def export_text_only(self, output_file: str, main_page_url: Optional[str] = None) -> None:
        """
        Export only the aggregated text to a text file.
        
        Args:
            output_file: Path to output text file
            main_page_url: Specific page to export (if None, exports all)
        """
        with open(output_file, 'w', encoding='utf-8') as f:
            if main_page_url and main_page_url in self.aggregated_data:
                f.write(self.aggregated_data[main_page_url]["aggregated_text"])
            else:
                for url, data in self.aggregated_data.items():
                    f.write(f"=== {url} ===\n\n")
                    f.write(data["aggregated_text"])
                    f.write("\n\n" + "="*80 + "\n\n")
        
        logger.info(f"Exported text to {output_file}")
    
    def combine_multiple_pages(self, individual_results: Dict[str, Any]) -> Dict[str, Any]:
        """
        Combine multiple individual page results into a single aggregated output.
        
        Args:
            individual_results: Dictionary of individual page results keyed by main_page_url
            
        Returns:
            Single combined result with all content aggregated
        """
        logger.info(f"Combining {len(individual_results)} individual page results...")
        
        # Initialize combined structure
        combined_aggregated_text = ""
        combined_source_mapping = []
        combined_subpages = []
        combined_documents = []
        combined_uploaded_documents = []
        
        total_sources = 0
        total_text_length = 0
        main_pages_count = 0
        
        # Process each individual result
        for main_url, result in individual_results.items():
            main_pages_count += 1
            
            # Add main page content
            if result.get("main_page_title"):
                combined_aggregated_text += f"=== MAIN PAGE {main_pages_count}: {main_url} ===\n"
                combined_aggregated_text += f"Title: {result['main_page_title']}\n\n"
            
            # Add the aggregated text from this page
            if result.get("aggregated_text"):
                # Filter HTML content to ensure clean text
                filtered_text = self.html_filter.filter_html(result["aggregated_text"])
                combined_aggregated_text += filtered_text + "\n\n"
                combined_aggregated_text += "="*80 + "\n\n"
            
            # Combine source mappings
            if result.get("source_mapping"):
                for source in result["source_mapping"]:
                    source["main_page_url"] = main_url  # Add reference to which main page this came from
                    combined_source_mapping.append(source)
            
            # Combine subpages
            if result.get("subpages"):
                for subpage in result["subpages"]:
                    subpage["main_page_url"] = main_url
                    combined_subpages.append(subpage)
            
            # Combine documents
            if result.get("documents"):
                for doc in result["documents"]:
                    doc["main_page_url"] = main_url
                    combined_documents.append(doc)
            
            # Combine uploaded documents
            if result.get("uploaded_documents"):
                for doc in result["uploaded_documents"]:
                    doc["main_page_url"] = main_url
                    combined_uploaded_documents.append(doc)
            
            # Accumulate statistics
            if result.get("statistics"):
                total_sources += result["statistics"].get("total_sources", 0)
                total_text_length += result["statistics"].get("total_text_length", 0)
        
        # Create the combined result structure
        combined_result = {
            "combined_from_urls": list(individual_results.keys()),
            "timestamp": datetime.now().isoformat(),
            "subpages": combined_subpages,
            "documents": combined_documents,
            "uploaded_documents": combined_uploaded_documents,
            "aggregated_text": combined_aggregated_text.strip(),
            "source_mapping": combined_source_mapping,
            "statistics": {
                "total_main_pages": main_pages_count,
                "total_sources": total_sources,
                "total_text_length": total_text_length,
                "subpages_count": len(combined_subpages),
                "documents_count": len(combined_documents),
                "uploaded_documents_count": len(combined_uploaded_documents),
                "average_text_length_per_page": total_text_length / main_pages_count if main_pages_count > 0 else 0
            }
        }
        
        logger.info(f"Combined {main_pages_count} pages: {total_text_length} characters total")
        
        return combined_result
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get overall statistics for all aggregated content."""
        total_pages = len(self.aggregated_data)
        total_sources = sum(data["statistics"]["total_sources"] for data in self.aggregated_data.values())
        total_text_length = sum(data["statistics"]["total_text_length"] for data in self.aggregated_data.values())
        
        return {
            "total_main_pages": total_pages,
            "total_sources": total_sources,
            "total_text_length": total_text_length,
            "pages": list(self.aggregated_data.keys())
        }


# Example usage
def main():
    """Example usage of the ContentAggregator."""
    aggregator = ContentAggregator()
    
    # Example data structure
    example_data = {
        "main_page_url": "https://example.com",
        "main_page_data": {
            "url": "https://example.com",
            "title": "Example Page",
            "text": "This is the main page content.",
            "status": "success"
        },
        "subpages_data": [
            {
                "url": "https://example.com/about",
                "title": "About Us",
                "text": "This is the about page content.",
                "status": "success"
            }
        ],
        "documents_data": [
            {
                "filename": "report.pdf",
                "url": "https://example.com/report.pdf",
                "text": "This is the PDF content.",
                "status": "success"
            }
        ],
        "uploaded_documents": []
    }
    
    result = aggregator.aggregate_main_page(
        example_data["main_page_url"],
        example_data["main_page_data"],
        example_data["subpages_data"],
        example_data["documents_data"],
        example_data["uploaded_documents"]
    )
    
    print("Aggregated result:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
