#!/usr/bin/env python3
"""
Project summarization module using Google Gemini API.
Creates structured project summaries from translated content.
"""

import os
import json
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional
import google.generativeai as genai

logger = logging.getLogger(__name__)

class ProjectSummarizer:
    """Handles project summarization using Google Gemini API."""
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the summarizer with Gemini API.
        
        Args:
            api_key: Google Gemini API key (if not provided, will look for GEMINI_API_KEY env var)
        """
        self.api_key = api_key or os.getenv('GEMINI_API_KEY')
        if not self.api_key:
            raise ValueError("Gemini API key is required. Set GEMINI_API_KEY environment variable or pass api_key parameter.")
        
        # Configure Gemini
        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel('gemini-1.5-flash')
        
        # Create summaries directory
        self.summaries_dir = Path("summaries")
        self.summaries_dir.mkdir(exist_ok=True)
        
        logger.info("ProjectSummarizer initialized with Gemini API")
    
    def create_summary_prompt(self, text: str) -> str:
        """
        Create the prompt for project summarization.
        
        Args:
            text: Text content to summarize
            
        Returns:
            Formatted prompt for Gemini
        """
        prompt = f"""You are an extraction-only assistant. You must produce a concise, factual, PDF-ready report from the provided text.
RULES:
- Use ONLY information explicitly present in the input text.
- NEVER guess, infer, or add outside knowledge.
- If any item is missing, write exactly: "Not provided".
- Do NOT refer the reader to the source (no "see document" or "see page X"). Write the actual answer or "Not provided".
- Ignore navigation, headers/footers, cookie banners, and unrelated boilerplate.
- Output MUST follow the structure below EXACTLY. No extra sections, no commentary.
- Output language: English.
- Dates: keep the original wording as-is (if present). If multiple dates conflict, list them and label "Conflict".
- Numbers/currencies: keep the original value + unit exactly as written.

OUTPUT FORMAT (exactly this structure):

==================== PDF HEADER ====================
Left: {{LEFT_HEADER or "—"}}
Middle (Project Title): <Project Title or "Not provided">
Right: Questions Deadline: <date or "Not provided"> | Delivery Deadline: <date or "Not provided">
===================================================

# Project Report

## Overview
<2–4 sentences describing the project's purpose/scope using only the source text, or "Not provided">

## Key Details
- Buyer / Organization: <name, and department if stated, else "Not provided">
- Contact: <person(s), email, phone, address as stated, else "Not provided">
- Budget / Estimated Value: <value(s) exactly as stated, else "Not provided">
- Contract Duration: <start/end or period exactly as stated, else "Not provided">
- Location / NUTS / Region: <as stated, else "Not provided">
- CPV Code(s): <as stated, else "Not provided">

## Timeline
- Submission Deadline: <date/time as stated, else "Not provided">
- Questions Deadline: <date/time as stated, else "Not provided">
- Delivery / Implementation Schedule: <as stated, else "Not provided">
- Planned Contract Start: <as stated, else "Not provided">
- Planned Contract End: <as stated, else "Not provided">

## Eligibility (Foreign Applicants)
- Are companies from outside the country (e.g., Estonia) allowed to apply?: <"Yes"/"No"/"Not provided">
- Conditions/Notes (e.g., language, registration, certifications): <as stated, else "Not provided">

## Requirements for Acceptance
- Participation / Eligibility Requirements: <bulleted list; exact requirements from text, else "Not provided">
- Submission Requirements (format, language, forms, seals, signatures, e-procurement rules): <bulleted; else "Not provided">
- Acceptance/Validity Criteria (what makes an offer valid/acceptable): <bulleted; else "Not provided">
- Evaluation / Selection Criteria (weights, price-quality, scoring): <bulleted; else "Not provided">

## Special Terms / Legal Conditions
- Payment Terms / Invoicing: <as stated, else "Not provided">
- Warranties / Penalties / Liquidated Damages: <as stated, else "Not provided">
- Confidentiality / GDPR / IP: <as stated, else "Not provided">
- Site Visit / Mandatory Meetings: <as stated, else "Not provided">
- Other Special Conditions: <as stated, else "Not provided">

## Attachments / Documents
- <list each document name exactly as stated; if none mentioned, write "Not provided">

## Notes
- Explicit Conflicts / Ambiguities found in the text (if any): <list or "None">
- Language of Original Source: <as stated or "Not provided">

**Text to analyze:**
{text}
"""
        return prompt
    
    def summarize_text(self, text: str) -> Dict[str, Any]:
        """
        Summarize text content using Gemini API.
        
        Args:
            text: Text content to summarize
            
        Returns:
            Dictionary containing summary results
        """
        try:
            if not text or not text.strip():
                return {
                    'success': False,
                    'error': 'No text content provided',
                    'summary': None
                }
            
            # Create the prompt
            prompt = self.create_summary_prompt(text)
            
            # Generate summary using Gemini
            response = self.model.generate_content(prompt)
            
            if response and response.text:
                summary_text = response.text.strip()
                
                return {
                    'success': True,
                    'summary': summary_text,
                    'original_text_length': len(text),
                    'summary_length': len(summary_text),
                    'compression_ratio': len(summary_text) / len(text) if len(text) > 0 else 0
                }
            else:
                return {
                    'success': False,
                    'error': 'No response from Gemini API',
                    'summary': None
                }
                
        except Exception as e:
            logger.error(f"Summarization failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'summary': None
            }
    
    def summarize_file(self, file_path: Path, output_path: Optional[Path] = None) -> Dict[str, Any]:
        """
        Summarize a file and save the result.
        
        Args:
            file_path: Path to the input file
            output_path: Path for the summary file (optional)
            
        Returns:
            Dictionary with summarization results
        """
        try:
            # Determine output path if not provided
            if output_path is None:
                filename = file_path.stem
                output_path = self.summaries_dir / f"{filename}_summary.md"
            
            # Read the input file
            with open(file_path, 'r', encoding='utf-8') as f:
                if file_path.suffix == '.json':
                    data = json.load(f)
                    # Extract text content from JSON structure
                    text_content = self._extract_text_from_json(data)
                else:
                    text_content = f.read()
            
            # Summarize the content
            summary_result = self.summarize_text(text_content)
            
            if summary_result['success']:
                # Save the summary
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(summary_result['summary'])
                
                return {
                    'success': True,
                    'input_file': str(file_path),
                    'output_file': str(output_path),
                    'summary_result': summary_result
                }
            else:
                return {
                    'success': False,
                    'input_file': str(file_path),
                    'error': summary_result.get('error', 'Summarization failed')
                }
                
        except Exception as e:
            logger.error(f"File summarization failed for {file_path}: {e}")
            return {
                'success': False,
                'input_file': str(file_path),
                'error': str(e)
            }
    
    def _extract_text_from_json(self, data: Dict[str, Any]) -> str:
        """
        Extract text content from JSON structure for summarization.
        
        Args:
            data: JSON data structure
            
        Returns:
            Extracted text content
        """
        text_parts = []
        
        def extract_recursive(obj, path=""):
            """Recursively extract text from nested structures."""
            if isinstance(obj, str):
                if obj.strip() and len(obj.strip()) > 10:  # Only meaningful text
                    text_parts.append(obj.strip())
            elif isinstance(obj, dict):
                for key, value in obj.items():
                    # Skip metadata fields
                    if not key.startswith('_') and key not in ['metadata', 'statistics', 'translation_info']:
                        extract_recursive(value, f"{path}.{key}" if path else key)
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    extract_recursive(item, f"{path}[{i}]" if path else f"[{i}]")
        
        extract_recursive(data)
        return '\n\n'.join(text_parts)
    
    def summarize_translated_files(self, translated_dir: Path = Path("translated"), specific_files: List[str] = None) -> Dict[str, Any]:
        """
        Summarize translated files.
        
        Args:
            translated_dir: Directory containing translated files
            specific_files: List of specific filenames to summarize (if None, summarizes all)
            
        Returns:
            Dictionary with summarization results for all files
        """
        results = {
            'success': True,
            'summarized_files': [],
            'errors': []
        }
        
        if not translated_dir.exists():
            results['success'] = False
            results['errors'].append(f"Translated directory {translated_dir} does not exist")
            return results
        
        # Find files to summarize
        files_to_summarize = []
        
        if specific_files:
            # Only summarize specific files
            for filename in specific_files:
                # Look for translated versions of the file
                base_name = filename.replace('.json', '').replace('.txt', '')
                
                # Check text files
                text_file = translated_dir / "text" / f"{base_name}_en.txt"
                if text_file.exists():
                    files_to_summarize.append(text_file)
                
                # Check JSON files
                json_file = translated_dir / "json" / f"{base_name}_translated.json"
                if json_file.exists():
                    files_to_summarize.append(json_file)
        else:
            # Find all translated files to summarize (original behavior)
            # Check text files
            text_dir = translated_dir / "text"
            if text_dir.exists():
                for file_path in text_dir.glob("*_en.txt"):
                    if file_path.is_file():
                        files_to_summarize.append(file_path)
            
            # Check JSON files
            json_dir = translated_dir / "json"
            if json_dir.exists():
                for file_path in json_dir.glob("*_translated.json"):
                    if file_path.is_file():
                        files_to_summarize.append(file_path)
        
        if not files_to_summarize:
            results['errors'].append("No translated files found to summarize")
            return results
        
        # Summarize each file
        for file_path in files_to_summarize:
            try:
                summary_result = self.summarize_file(file_path)
                
                if summary_result['success']:
                    results['summarized_files'].append(summary_result)
                else:
                    results['errors'].append(f"Failed to summarize {file_path}: {summary_result.get('error', 'Unknown error')}")
                    
            except Exception as e:
                results['errors'].append(f"Error processing {file_path}: {str(e)}")
        
        return results
    
    def create_combined_summary(self, summaries: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Create a combined summary from multiple individual summaries.
        
        Args:
            summaries: List of summary results
            
        Returns:
            Combined summary result
        """
        try:
            if not summaries:
                return {
                    'success': False,
                    'error': 'No summaries provided for combination'
                }
            
            # Combine all summary texts
            combined_text = "\n\n---\n\n".join([
                f"## Summary from {Path(summary['input_file']).name}\n\n{summary['summary_result']['summary']}"
                for summary in summaries
            ])
            
            # Create a meta-summary of the combined content
            meta_prompt = f"""You are creating a final consolidated project summary from multiple individual summaries. 

**Task:** Create a single, comprehensive project summary that consolidates all the information from the individual summaries below. Remove duplicates, organize information logically, and present a clear overview.

**Rules:**
1. Consolidate duplicate information
2. Organize by importance and relevance
3. Maintain the same structured format as individual summaries
4. If there are conflicts between summaries, note them
5. Keep the same strict "Not provided" approach for missing information

**Individual summaries to consolidate:**
{combined_text}

**Output:** A single consolidated project summary in the same markdown format as the individual summaries.
"""
            
            response = self.model.generate_content(meta_prompt)
            
            if response and response.text:
                combined_summary = response.text.strip()
                
                # Save combined summary
                combined_path = self.summaries_dir / "combined_project_summary.md"
                with open(combined_path, 'w', encoding='utf-8') as f:
                    f.write(combined_summary)
                
                return {
                    'success': True,
                    'combined_summary': combined_summary,
                    'output_file': str(combined_path),
                    'source_summaries': len(summaries),
                    'summary_length': len(combined_summary)
                }
            else:
                return {
                    'success': False,
                    'error': 'No response from Gemini API for combined summary'
                }
                
        except Exception as e:
            logger.error(f"Combined summary creation failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }


def main():
    """Example usage of the ProjectSummarizer."""
    try:
        # Initialize summarizer (requires GEMINI_API_KEY environment variable)
        summarizer = ProjectSummarizer()
        
        # Summarize all translated files
        results = summarizer.summarize_translated_files()
        
        print("Summarization Results:")
        print(f"Success: {results['success']}")
        print(f"Summarized files: {len(results['summarized_files'])}")
        print(f"Errors: {len(results['errors'])}")
        
        if results['errors']:
            print("\nErrors:")
            for error in results['errors']:
                print(f"  - {error}")
        
        # Create combined summary if we have multiple summaries
        if len(results['summarized_files']) > 1:
            print("\nCreating combined summary...")
            combined_result = summarizer.create_combined_summary(results['summarized_files'])
            if combined_result['success']:
                print(f"Combined summary created: {combined_result['output_file']}")
            else:
                print(f"Combined summary failed: {combined_result['error']}")
        
    except ValueError as e:
        print(f"Error: {e}")
        print("Please set the GEMINI_API_KEY environment variable with your Google Gemini API key.")


if __name__ == "__main__":
    main()
