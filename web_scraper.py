"""
Web scraping module using Playwright for robust content extraction.
Handles cookie banners, popups, and extracts all visible text content.
"""

import asyncio
import re
import os
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from urllib.parse import urljoin, urlparse
from playwright.async_api import async_playwright, Page, Browser
import logging
from html_filter import HTMLFilter

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class WebScraper:
    """Web scraper using Playwright with automatic popup handling."""
    
    def __init__(self, headless: bool = True, timeout: int = 30000):
        self.headless = headless
        self.timeout = timeout
        self.browser: Optional[Browser] = None
        self.html_filter = HTMLFilter()
    
        
    async def __aenter__(self):
        """Async context manager entry."""
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=self.headless)
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.browser:
            await self.browser.close()
        await self.playwright.stop()
    
    async def scrape_page(self, url: str) -> Dict[str, str]:
        """
        Scrape a single page and extract all visible content.
        
        Args:
            url: The URL to scrape
            
        Returns:
            Dictionary containing scraped text and metadata
        """
        if not self.browser:
            raise RuntimeError("Browser not initialized. Use async context manager.")
            
        page = await self.browser.new_page()
        
        try:
            # Set timeout
            page.set_default_timeout(self.timeout)
            
            # Add anti-detection measures
            await page.add_init_script("""
                // Remove webdriver property
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined,
                });
                
                // Mock plugins
                Object.defineProperty(navigator, 'plugins', {
                    get: () => [1, 2, 3, 4, 5],
                });
                
                // Mock languages
                Object.defineProperty(navigator, 'languages', {
                    get: () => ['en-US', 'en'],
                });
            """)
            
            # Set realistic user agent
            await page.set_extra_http_headers({
                'Accept-Language': 'en-US,en;q=0.9',
                'Accept-Encoding': 'gzip, deflate, br',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Upgrade-Insecure-Requests': '1',
                'Sec-Fetch-Dest': 'document',
                'Sec-Fetch-Mode': 'navigate',
                'Sec-Fetch-Site': 'none',
                'Cache-Control': 'max-age=0'
            })
            
            logger.info(f"Scraping URL: {url}")
            
            # Navigate to the page
            await page.goto(url, wait_until="networkidle")
            
            # Add a small delay to avoid being too aggressive
            await page.wait_for_timeout(2000)
            
            # Check if we got an error page
            page_content = await page.content()
            if "Sistēmas kļūda" in page_content or "System error" in page_content:
                logger.error("🚨 EIS SYSTEM ERROR DETECTED")
                logger.error("The EIS website is returning a system error page")
                logger.error("This usually means:")
                logger.error("1. The website is blocking automated access")
                logger.error("2. The session has expired or been invalidated")
                logger.error("3. The website is experiencing issues")
                logger.error("Please try again later or access the page manually")
                
                return {
                    "url": url,
                    "title": "System Error",
                    "text": "EIS System Error - Website blocking automated access",
                    "document_links": [],
                    "status": "error",
                    "error": "eis_system_error",
                    "error_message": "The EIS website is returning a system error page. This usually means the website is blocking automated access or the session has expired."
                }
            
            # Handle cookie banners and popups
            await self._handle_popups(page)
            
            # Wait a bit more for dynamic content
            await page.wait_for_timeout(1000)
            
            # Handle dropdowns and extract their content
            dropdown_content = await self._handle_dropdowns(page)
            
            # Extract all visible text content (this will now include expanded panel content)
            text_content = await self._extract_text_content(page)
            
            # Combine main content with dropdown content
            if dropdown_content:
                text_content = f"{text_content}\n\n{dropdown_content}"
            
            # Extract document links (PDF, DOCX)
            document_links = await self._extract_document_links(page, url)
            
            # Also get document links from expanded panels if any
            expanded_doc_links = getattr(page, '_expanded_doc_links', [])
            if expanded_doc_links:
                document_links.extend(expanded_doc_links)
                logger.info(f"Added {len(expanded_doc_links)} document links from expanded panels")
                
                # Store downloaded documents for later text extraction
                downloaded_docs = [doc for doc in expanded_doc_links if doc.get('type') == 'eis_downloaded_document']
                if downloaded_docs:
                    page._downloaded_documents = downloaded_docs
            
            # Get page title
            title = await page.title()
            
            return {
                "url": url,
                "title": title,
                "text": text_content,
                "document_links": document_links,
                "status": "success"
            }
            
        except Exception as e:
            logger.error(f"Error scraping {url}: {str(e)}")
            return {
                "url": url,
                "title": "",
                "text": "",
                "document_links": [],
                "status": "error",
                "error": str(e)
            }
        finally:
            await page.close()
    
    async def _handle_popups(self, page: Page):
        """Handle common popups, cookie banners, and modals."""
        try:
            # Common selectors for cookie banners and popups
            popup_selectors = [
                # Cookie banners
                'button[class*="cookie"]',
                'button[class*="accept"]',
                'button[class*="consent"]',
                'button[class*="gdpr"]',
                'button[id*="cookie"]',
                'button[id*="accept"]',
                'button[id*="consent"]',
                'button[id*="gdpr"]',
                # Generic popup close buttons
                'button[class*="close"]',
                'button[class*="dismiss"]',
                'button[aria-label*="close"]',
                'button[aria-label*="Close"]',
                # Modal close buttons
                '.modal-close',
                '.popup-close',
                '.close-button',
                # Common text-based buttons
                'button:has-text("Accept")',
                'button:has-text("Accept All")',
                'button:has-text("I Accept")',
                'button:has-text("OK")',
                'button:has-text("Close")',
                'button:has-text("Dismiss")',
                'button:has-text("Got it")',
                'button:has-text("Continue")',
            ]
            
            # Try to click popup close buttons
            for selector in popup_selectors:
                try:
                    elements = await page.query_selector_all(selector)
                    for element in elements:
                        if await element.is_visible():
                            await element.click()
                            await page.wait_for_timeout(500)
                            logger.info(f"Clicked popup button: {selector}")
                except Exception:
                    continue
                    
        except Exception as e:
            logger.warning(f"Error handling popups: {str(e)}")
    
    async def _handle_eis_specific_elements(self, page: Page) -> str:
        """Handle EIS.gov.lv specific expandable elements and interactions - Fast approach."""
        eis_content = ""
        
        try:
            logger.info("Handling EIS.gov.lv specific elements...")
            
            # Handle system warning dismissal quickly
            try:
                await page.click('button:has-text("Got it")', timeout=1000)
                logger.info("Dismissed cookie banner")
            except:
                try:
                    await page.click('button:has-text("Iepazinos")', timeout=1000)
                    logger.info("Dismissed Latvian cookie banner")
                except:
                    pass
            
            # Handle EIS.gov.lv specific collapsible panels - Fast approach
            try:
                # Look for panel collapse buttons and click them all quickly
                panel_buttons = await page.query_selector_all('a[class*="panel-collapse-button"]')
                
                logger.info(f"Found {len(panel_buttons)} panel collapse buttons")
                
                # Click all panels quickly using JavaScript
                for i, button in enumerate(panel_buttons):
                    try:
                        if await button.is_visible():
                            button_text = await button.inner_text()
                            logger.info(f"Expanding panel {i+1}: '{button_text}'")
                            
                            # Quick JavaScript click
                            await page.evaluate("(button) => button.click()", button)
                            
                    except Exception as e:
                        logger.warning(f"Error with panel {i+1}: {str(e)}")
                        continue
                
                # Short wait for content to load
                await page.wait_for_timeout(500)
                logger.info("Panel expansion completed")
                
                # After expanding panels, look for additional document links in the expanded content
                try:
                    # Get the current page URL for the base URL
                    current_url = page.url
                    expanded_doc_links = await self._extract_document_links_from_expanded_panels(page, current_url)
                    if expanded_doc_links:
                        logger.info(f"Found {len(expanded_doc_links)} additional document links in expanded panels")
                        # Store these for later processing
                        page._expanded_doc_links = expanded_doc_links
                except Exception as e:
                    # Check if this is a popup detection exception
                    if "POPUP_DETECTED" in str(e):
                        # Re-raise to stop the entire scraping process
                        raise e
                    else:
                        logger.warning(f"Error extracting document links from expanded panels: {str(e)}")
                        
            except Exception as e:
                logger.warning(f"Error handling EIS panels: {str(e)}")
                
        except Exception as e:
            logger.error(f"Error in EIS specific handling: {str(e)}")
            
        return eis_content
    
    async def _extract_document_links_from_expanded_panels(self, page: Page, base_url: str) -> List[Dict[str, str]]:
        """Extract document link information from expanded panels without downloading anything."""
        try:
            # Look for document links in expanded panels
            document_links = await page.evaluate("""
                () => {
                    const links = document.querySelectorAll('a[href]');
                    const documents = [];
                    
                    // Process all links to find document references
                    links.forEach(link => {
                        const href = link.href;
                        const text = link.innerText || link.textContent || '';
                        const linkText = text.trim().toLowerCase();
                        
                        // Check if it's a direct document link
                        const isDirectDoc = href.match(/\\.(pdf|docx?|doc|xlsx?|xls|pptx?|ppt|txt|rtf|zip|rar|7z|tar|gz)$/i);
                        
                        // Check if it's a download link
                        const isDownloadLink = link.hasAttribute('download') ||
                                             linkText.includes('download') ||
                                             linkText.includes('get') ||
                                             linkText.includes('save') ||
                                             linkText.includes('export');
                        
                        // Check for common download patterns in URL
                        const hasDownloadPattern = href.includes('download') ||
                                                 href.includes('attachment') ||
                                                 href.includes('export') ||
                                                 href.includes('file=') ||
                                                 href.includes('action=download') ||
                                                 href.includes('Document');
                        
                        if (isDirectDoc || isDownloadLink || hasDownloadPattern) {
                            // Try to determine filename
                            let filename = href.split('/').pop() || 'document';
                            
                            // Clean up filename
                            filename = filename.split('?')[0]; // Remove query params
                            if (!filename.includes('.')) {
                                // Try to get filename from download attribute or link text
                                const downloadAttr = link.getAttribute('download');
                                if (downloadAttr) {
                                    filename = downloadAttr;
                                } else if (text.trim()) {
                                    filename = text.trim().replace(/[^a-zA-Z0-9._-]/g, '_') + '.pdf';
                                }
                            }
                            
                            documents.push({
                                url: href,
                                text: text.trim(),
                                filename: filename,
                                type: 'document_reference'  // No download attempted
                            });
                        }
                    });
                    
                    return documents;
                }
            """)
            
            # Convert relative URLs to absolute
            for doc in document_links:
                if not doc['url'].startswith('http'):
                    doc['url'] = urljoin(base_url, doc['url'])
            
            logger.info(f"Found {len(document_links)} document references in expanded panels (no downloads attempted)")
            return document_links
            
        except Exception as e:
            logger.warning(f"Error extracting document links from expanded panels: {str(e)}")
            return []
    
    async def _extract_panel_content(self, page: Page, data_target: str) -> str:
        """Extract content from a specific panel using its data-target ID."""
        try:
            # Remove the # from data-target if present
            target_id = data_target.lstrip('#')
            
            logger.info(f"Extracting content from panel: {target_id}")
            
            # Look for the panel content with multiple approaches
            panel_selectors = [
                f'#{target_id}',
                f'[id="{target_id}"]',
                f'.{target_id}',
                f'[class*="{target_id}"]',
                f'div[id="{target_id}"]',
                f'section[id="{target_id}"]'
            ]
            
            for selector in panel_selectors:
                try:
                    panel_element = await page.query_selector(selector)
                    if panel_element:
                        is_visible = await panel_element.is_visible()
                        panel_text = await panel_element.inner_text()
                        logger.info(f"Panel {target_id} (selector: {selector}): visible={is_visible}, text_length={len(panel_text)}")
                        
                        if panel_text.strip():
                            return panel_text.strip()
                except Exception as e:
                    logger.warning(f"Error with selector {selector}: {str(e)}")
                    continue
            
            # Try to find content using JavaScript evaluation
            try:
                js_content = await page.evaluate(f"""
                    () => {{
                        const element = document.getElementById('{target_id}');
                        if (element) {{
                            return element.innerText || element.textContent || '';
                        }}
                        return '';
                    }}
                """)
                
                if js_content.strip():
                    logger.info(f"Extracted {len(js_content)} characters using JavaScript for {target_id}")
                    return js_content.strip()
            except Exception as e:
                logger.warning(f"JavaScript extraction failed for {target_id}: {str(e)}")
            
            # Also try to find any content that might have appeared after clicking
            # Look for common panel content patterns
            content_selectors = [
                '.panel-body',
                '.collapse-content',
                '.panel-content',
                '.collapse.in',
                '.collapse.show',
                '[class*="panel"]',
                '[class*="collapse"]',
                '[class*="content"]'
            ]
            
            for selector in content_selectors:
                try:
                    elements = await page.query_selector_all(selector)
                    for element in elements:
                        if await element.is_visible():
                            element_text = await element.inner_text()
                            if element_text.strip():
                                logger.info(f"Found content using selector {selector}: {len(element_text)} characters")
                                return element_text.strip()
                except Exception:
                    continue
            
            logger.warning(f"No content found for panel {target_id}")
            return ""
            
        except Exception as e:
            logger.warning(f"Error extracting panel content for {data_target}: {str(e)}")
            return ""
    
    async def _extract_dropdown_content(self, page: Page) -> str:
        """Extract content from dropdown menus."""
        try:
            dropdown_selectors = [
                '.dropdown-menu',
                '.dropdown-content',
                '.select-options',
                '.menu-items',
                '[role="menu"]',
                '[role="listbox"]',
                '.options',
                '.items',
                '[class*="menu"]',
                '[class*="option"]',
                '[class*="item"]'
            ]
            
            dropdown_content = ""
            for selector in dropdown_selectors:
                try:
                    elements = await page.query_selector_all(selector)
                    for element in elements:
                        if await element.is_visible():
                            text = await element.inner_text()
                            if text.strip():
                                dropdown_content += text.strip() + "\n"
                except Exception:
                    continue
            
            return dropdown_content.strip()
        except Exception as e:
            logger.warning(f"Error extracting dropdown content: {str(e)}")
            return ""
    
    async def _handle_dropdowns(self, page: Page) -> str:
        """Handle dropdown interactions and extract content from expanded dropdowns - Universal approach."""
        dropdown_content = ""
        
        try:
            # First, handle EIS.gov.lv specific elements
            eis_content = await self._handle_eis_specific_elements(page)
            if eis_content:
                dropdown_content += eis_content
            
            # Universal dropdown detection and opening
            logger.info("Starting universal dropdown detection and opening...")
            universal_content = await self._handle_universal_dropdowns(page)
            if universal_content:
                dropdown_content += universal_content
                    
        except Exception as e:
            logger.error(f"Error in dropdown handling: {str(e)}")
            
        return dropdown_content
    
    async def _handle_universal_dropdowns(self, page: Page) -> str:
        """Universal dropdown detection and opening for any website."""
        dropdown_content = ""
        
        try:
            logger.info("Detecting and opening dropdowns universally...")
            
            # Get initial content length for comparison
            initial_content = await self._extract_text_content(page)
            initial_length = len(initial_content)
            
            # Check if we're on a Finnish procurement site and handle it specifically
            current_url = page.url
            if 'hankintailmoitukset.fi' in current_url:
                logger.info("Detected Finnish procurement site, using specific approach...")
                finnish_content = await self._handle_finnish_procurement_dropdowns(page)
                if finnish_content:
                    dropdown_content += finnish_content
                    return dropdown_content
            
            # For other sites, use a more conservative approach to avoid timeouts
            logger.info("Using conservative dropdown detection for non-Finnish sites...")
            return await self._handle_conservative_dropdowns(page, initial_content, initial_length)
            
            # Optimized dropdown selectors - fewer, more targeted selectors to avoid timeouts
            dropdown_selectors = [
                # High-priority content dropdowns (most likely to contain important content)
                'button:has-text("Open all")',
                'button:has-text("Show all")',
                'button:has-text("Expand all")',
                'a:has-text("Open all")',
                'a:has-text("Show all")',
                'a:has-text("Expand all")',
                'div:has-text("Open all")',
                'div:has-text("Show all")',
                'div:has-text("Expand all")',
                
                # Content-specific dropdowns
                'button:has-text("Details")',
                'button:has-text("More details")',
                'button:has-text("View details")',
                'a:has-text("Details")',
                'a:has-text("More details")',
                'a:has-text("View details")',
                
                # Most common dropdown patterns (reduced set)
                'button[aria-expanded="false"]:not([class*="nav"]):not([class*="menu"]):not([class*="lang"])',
                'button[data-toggle="collapse"]:not([class*="nav"]):not([class*="menu"]):not([class*="lang"])',
                'button[data-bs-toggle="collapse"]:not([class*="nav"]):not([class*="menu"]):not([class*="lang"])',
                'a[data-toggle="collapse"]:not([class*="nav"]):not([class*="menu"]):not([class*="lang"])',
                'a[data-bs-toggle="collapse"]:not([class*="nav"]):not([class*="menu"]):not([class*="lang"])',
            ]
            
            # Track clicked elements to avoid duplicates
            clicked_elements = set()
            total_clicked = 0
            max_processing_time = 10  # Maximum 10 seconds for dropdown processing
            start_time = asyncio.get_event_loop().time()
            
            for selector in dropdown_selectors:
                # Check if we've exceeded the maximum processing time
                if asyncio.get_event_loop().time() - start_time > max_processing_time:
                    logger.info(f"Universal dropdown processing timeout after {max_processing_time}s, stopping")
                    break
                try:
                    elements = await page.query_selector_all(selector)
                    logger.info(f"Found {len(elements)} elements for selector: {selector}")
                    
                    for element in elements:
                        try:
                            # Check if element is visible and clickable
                            if not await element.is_visible():
                                continue
                                
                            # Get element text for filtering
                            element_text = await element.inner_text()
                            element_text = element_text.strip()
                            
                            # Skip navigation and language elements
                            skip_texts = [
                                'en', 'fi', 'sv', 'suomeksi', 'på svenska', 'in english',
                                'login', 'log in', 'register', 'sign in', 'sign up',
                                'home', 'etusivu', 'search', 'hae', 'menu', 'navigation',
                                'language', 'kieli', 'språk', 'lang'
                            ]
                            
                            if any(skip_text in element_text.lower() for skip_text in skip_texts):
                                logger.info(f"Skipping navigation element: '{element_text}'")
                                continue
                                
                            # Get element identifier to avoid duplicates
                            element_id = await page.evaluate("(el) => el.id || el.className || el.tagName + el.textContent?.slice(0, 20)", element)
                            if element_id in clicked_elements:
                                continue
                                
                            # Check if element is in navigation area
                            is_nav_element = await page.evaluate("""
                                (el) => {
                                    const nav = el.closest('nav, header, .navbar, .navigation, .menu, .header');
                                    return nav !== null;
                                }
                            """, element)
                            
                            if is_nav_element:
                                logger.info(f"Skipping navigation area element: '{element_text}'")
                                continue
                                
                            logger.info(f"Clicking dropdown element: '{element_text[:50]}' (selector: {selector})")
                            
                            # Click the element
                            await element.click()
                            await page.wait_for_timeout(500)  # Wait for content to load
                            
                            clicked_elements.add(element_id)
                            total_clicked += 1
                            
                            # Limit total clicks to prevent excessive processing
                            if total_clicked >= 20:
                                logger.info(f"Reached maximum click limit ({total_clicked}), stopping dropdown processing")
                                break
                            
                            # Check if new content appeared
                            new_content = await self._extract_text_content(page)
                            if len(new_content) > initial_length:
                                logger.info(f"New content detected after clicking '{element_text[:30]}' - length increased from {initial_length} to {len(new_content)}")
                                initial_length = len(new_content)  # Update baseline
                            
                        except Exception as e:
                            logger.warning(f"Error clicking element with selector {selector}: {str(e)}")
                            continue
                            
                except Exception as e:
                    logger.warning(f"Error with selector {selector}: {str(e)}")
                    continue
            
            # Also look for any remaining collapsible content that might not have been clicked
            await self._handle_remaining_collapsibles(page)
            
            logger.info(f"Universal dropdown processing completed. Clicked {total_clicked} elements.")
            
            # Extract any new content that appeared
            final_content = await self._extract_text_content(page)
            if len(final_content) > initial_length:
                new_content = final_content[initial_length:]
                dropdown_content += f"\n=== NEW CONTENT FROM DROPDOWNS ===\n{new_content}\n=== END NEW CONTENT ===\n"
            
        except Exception as e:
            logger.error(f"Error in universal dropdown handling: {str(e)}")
            
        return dropdown_content
    
    async def _handle_conservative_dropdowns(self, page: Page, initial_content: str, initial_length: int) -> str:
        """Conservative dropdown detection for sites that might timeout."""
        dropdown_content = ""
        
        try:
            # Use only the most essential selectors to avoid timeouts
            essential_selectors = [
                'button:has-text("Open all")',
                'button:has-text("Show all")',
                'button:has-text("Expand all")',
                'a:has-text("Open all")',
                'a:has-text("Show all")',
                'a:has-text("Expand all")',
                'button[aria-expanded="false"]:not([class*="nav"]):not([class*="menu"]):not([class*="lang"])',
            ]
            
            clicked_elements = set()
            total_clicked = 0
            max_clicks = 5  # Very conservative limit
            
            for selector in essential_selectors:
                try:
                    elements = await page.query_selector_all(selector)
                    if elements:
                        logger.info(f"Conservative - Found {len(elements)} elements for selector: {selector}")
                    
                    for element in elements:
                        if total_clicked >= max_clicks:
                            logger.info(f"Conservative - Reached click limit ({max_clicks}), stopping")
                            break
                            
                        try:
                            if not await element.is_visible():
                                continue
                                
                            element_text = await element.inner_text()
                            element_text = element_text.strip()
                            
                            # Skip navigation elements
                            if any(skip in element_text.lower() for skip in ['login', 'register', 'menu', 'nav', 'lang']):
                                continue
                                
                            element_id = await page.evaluate("(el) => el.id || el.className || el.tagName + el.textContent?.slice(0, 20)", element)
                            if element_id in clicked_elements:
                                continue
                                
                            logger.info(f"Conservative - Clicking: '{element_text[:30]}'")
                            
                            await element.click()
                            await page.wait_for_timeout(300)  # Shorter wait
                            
                            clicked_elements.add(element_id)
                            total_clicked += 1
                            
                        except Exception as e:
                            logger.warning(f"Conservative - Error clicking element: {str(e)}")
                            continue
                            
                except Exception as e:
                    logger.warning(f"Conservative - Error with selector {selector}: {str(e)}")
                    continue
            
            logger.info(f"Conservative dropdown processing completed. Clicked {total_clicked} elements.")
            
            # Extract any new content
            final_content = await self._extract_text_content(page)
            if len(final_content) > initial_length:
                new_content = final_content[initial_length:]
                dropdown_content += f"\n=== NEW CONTENT FROM CONSERVATIVE DROPDOWNS ===\n{new_content}\n=== END NEW CONTENT ===\n"
            
        except Exception as e:
            logger.error(f"Error in conservative dropdown handling: {str(e)}")
            
        return dropdown_content
    
    async def _handle_finnish_procurement_dropdowns(self, page: Page) -> str:
        """Handle Finnish procurement site specific dropdowns and collapsible content."""
        dropdown_content = ""
        
        try:
            logger.info("Handling Finnish procurement site dropdowns...")
            
            # Get initial content length
            initial_content = await self._extract_text_content(page)
            initial_length = len(initial_content)
            
            # Use JavaScript to expand all collapsible content without clicking
            try:
                logger.info("Finnish site - Using JavaScript to expand all content...")
                
                # Execute JavaScript to expand all collapsible elements
                expanded_count = await page.evaluate("""
                    () => {
                        let expanded = 0;
                        
                        // Find and expand all collapsible elements
                        const collapsibleSelectors = [
                            '.collapse:not(.show):not(.in)',
                            '[data-toggle="collapse"]:not(.collapsed)',
                            '[data-bs-toggle="collapse"]:not(.collapsed)',
                            'button[aria-expanded="false"]',
                            'a[aria-expanded="false"]',
                            'div[role="button"][aria-expanded="false"]'
                        ];
                        
                        collapsibleSelectors.forEach(selector => {
                            const elements = document.querySelectorAll(selector);
                            elements.forEach(el => {
                                try {
                                    if (el.offsetParent !== null) { // Check if visible
                                        el.click();
                                        expanded++;
                                    }
                                } catch (e) {
                                    // Ignore errors
                                }
                            });
                        });
                        
                        // Also look for any elements with "Open all" text
                        const openAllElements = document.querySelectorAll('*');
                        openAllElements.forEach(el => {
                            if (el.textContent && el.textContent.trim() === 'Open all') {
                                try {
                                    if (el.offsetParent !== null) {
                                        el.click();
                                        expanded++;
                                    }
                                } catch (e) {
                                    // Ignore errors
                                }
                            }
                        });
                        
                        return expanded;
                    }
                """)
                
                logger.info(f"Finnish site - JavaScript expanded {expanded_count} elements")
                
                # Wait for content to load
                await page.wait_for_timeout(2000)
                
                # Check if new content appeared
                new_content = await self._extract_text_content(page)
                if len(new_content) > initial_length:
                    logger.info(f"Finnish site - New content detected: {len(new_content)} chars (was {initial_length})")
                    new_content_text = new_content[initial_length:]
                    dropdown_content += f"\n=== NEW CONTENT FROM FINNISH DROPDOWNS ===\n{new_content_text}\n=== END NEW CONTENT ===\n"
                else:
                    logger.info("Finnish site - No new content detected after JavaScript expansion")
                
            except Exception as e:
                logger.warning(f"Finnish site - JavaScript approach failed: {str(e)}")
                
                # Fallback to simple clicking approach with better error handling
                try:
                    # Simple approach - just look for "Open all" elements
                    open_all_elements = await page.query_selector_all('*')
                    clicked_count = 0
                    
                    for element in open_all_elements:
                        try:
                            if not await element.is_visible():
                                continue
                                
                            text = await element.inner_text()
                            if text and 'open all' in text.lower() and len(text.strip()) < 50:
                                logger.info(f"Finnish site - Clicking 'Open all' element: {text.strip()}")
                                await element.click()
                                await page.wait_for_timeout(500)
                                clicked_count += 1
                                
                                if clicked_count >= 5:  # Limit to avoid too many clicks
                                    break
                                    
                        except Exception as e:
                            continue
                    
                    logger.info(f"Finnish site - Clicked {clicked_count} 'Open all' elements")
                    
                    # Check for new content
                    final_content = await self._extract_text_content(page)
                    if len(final_content) > initial_length:
                        new_content_text = final_content[initial_length:]
                        dropdown_content += f"\n=== NEW CONTENT FROM FINNISH DROPDOWNS ===\n{new_content_text}\n=== END NEW CONTENT ===\n"
                        
                except Exception as e2:
                    logger.warning(f"Finnish site - Fallback approach also failed: {str(e2)}")
            
        except Exception as e:
            logger.error(f"Error in Finnish procurement dropdown handling: {str(e)}")
            
        return dropdown_content
    
    async def _handle_remaining_collapsibles(self, page: Page):
        """Handle any remaining collapsible content that might not have been caught by the main selectors."""
        try:
            # Look for common collapsible patterns
            collapsible_patterns = [
                # Bootstrap collapse
                '.collapse:not(.show)',
                '.collapse:not(.in)',
                '[data-toggle="collapse"]:not(.collapsed)',
                '[data-bs-toggle="collapse"]:not(.collapsed)',
                
                # Accordion patterns
                '.accordion-item .accordion-button:not(.collapsed)',
                '.accordion-header .accordion-button:not(.collapsed)',
                
                # Custom patterns
                '[class*="collapsible"]:not([class*="open"])',
                '[class*="expandable"]:not([class*="expanded"])',
                '[class*="toggleable"]:not([class*="toggled"])',
            ]
            
            for pattern in collapsible_patterns:
                try:
                    elements = await page.query_selector_all(pattern)
                    for element in elements:
                        if await element.is_visible():
                            try:
                                await element.click()
                                await page.wait_for_timeout(300)
                            except:
                                continue
                except:
                    continue
                    
        except Exception as e:
            logger.warning(f"Error handling remaining collapsibles: {str(e)}")
    
    async def _handle_select_dropdown(self, page: Page, element, element_id: str) -> str:
        """Handle standard HTML select dropdowns."""
        dropdown_content = f"\n=== DROPDOWN CONTENT: {element_id} ===\n"
        
        try:
            # Get all options with timeout
            options = await asyncio.wait_for(
                element.query_selector_all('option'), timeout=2.0
            )
            
            for option in options:
                try:
                    option_text = await asyncio.wait_for(
                        option.inner_text(), timeout=1.0
                    )
                    option_value = await asyncio.wait_for(
                        option.get_attribute('value'), timeout=1.0
                    )
                    
                    if option_text.strip():
                        dropdown_content += f"Option: {option_text.strip()}"
                        if option_value:
                            dropdown_content += f" (value: {option_value})"
                        dropdown_content += "\n"
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout getting option text for {element_id}")
                    continue
                except Exception as e:
                    logger.warning(f"Error getting option info: {str(e)}")
                    continue
            
            # Try to select each option and capture any dynamic content
            for option in options:
                try:
                    option_text = await asyncio.wait_for(
                        option.inner_text(), timeout=1.0
                    )
                    if not option_text.strip():
                        continue
                        
                    # Select the option with timeout
                    option_value = await asyncio.wait_for(
                        option.get_attribute('value'), timeout=1.0
                    )
                    await asyncio.wait_for(
                        element.select_option(value=option_value), timeout=2.0
                    )
                    await page.wait_for_timeout(500)  # Reduced wait time
                    
                    # Check if new content appeared with timeout
                    new_content = await asyncio.wait_for(
                        self._extract_dynamic_content(page), timeout=2.0
                    )
                    if new_content:
                        dropdown_content += f"\nContent when '{option_text.strip()}' selected:\n{new_content}\n"
                        
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout selecting option in {element_id}")
                    continue
                except Exception as e:
                    logger.warning(f"Error selecting option '{option_text}': {str(e)}")
                    continue
                    
        except asyncio.TimeoutError:
            logger.warning(f"Timeout handling select dropdown {element_id}")
        except Exception as e:
            logger.error(f"Error handling select dropdown {element_id}: {str(e)}")
            
        dropdown_content += "=== END DROPDOWN CONTENT ===\n\n"
        return dropdown_content
    
    async def _handle_custom_dropdown(self, page: Page, element, element_id: str) -> str:
        """Handle custom dropdown elements by clicking and expanding them."""
        dropdown_content = f"\n=== CUSTOM DROPDOWN CONTENT: {element_id} ===\n"
        
        try:
            # Set a shorter timeout for dropdown operations
            original_timeout = page.timeout
            page.set_default_timeout(5000)  # 5 second timeout for dropdown operations
            
            # Get initial content before clicking
            initial_content = await self._extract_dynamic_content(page)
            
            # Try to click the dropdown with timeout protection
            try:
                await asyncio.wait_for(element.click(), timeout=3.0)
                await page.wait_for_timeout(1000)  # Reduced wait time
            except asyncio.TimeoutError:
                logger.warning(f"Timeout clicking dropdown {element_id}, skipping")
                return dropdown_content + "=== END CUSTOM DROPDOWN CONTENT ===\n\n"
            except Exception as e:
                logger.warning(f"Error clicking dropdown {element_id}: {str(e)}")
                return dropdown_content + "=== END CUSTOM DROPDOWN CONTENT ===\n\n"
            
            # Check if dropdown expanded
            try:
                expanded_content = await asyncio.wait_for(
                    self._extract_dynamic_content(page), timeout=2.0
                )
                
                if expanded_content != initial_content:
                    dropdown_content += f"Expanded content:\n{expanded_content}\n"
            except asyncio.TimeoutError:
                logger.warning(f"Timeout extracting expanded content for {element_id}")
            except Exception as e:
                logger.warning(f"Error extracting expanded content: {str(e)}")
            
            # Look for dropdown menu items with timeout protection
            menu_selectors = [
                '.dropdown-menu',
                '.dropdown-content',
                '.select-options',
                '.menu-items',
                '[role="menu"]',
                '[role="listbox"]',
                '.options',
                '.items',
                '[class*="menu"]',
                '[class*="option"]',
                '[class*="item"]'
            ]
            
            for menu_selector in menu_selectors:
                try:
                    # Add timeout for menu element queries
                    menu_elements = await asyncio.wait_for(
                        page.query_selector_all(menu_selector), timeout=2.0
                    )
                    
                    for menu_element in menu_elements:
                        try:
                            if await menu_element.is_visible():
                                menu_text = await asyncio.wait_for(
                                    menu_element.inner_text(), timeout=1.0
                                )
                                if menu_text.strip():
                                    dropdown_content += f"Menu items:\n{menu_text.strip()}\n"
                                    
                                    # Try clicking on each menu item with timeout
                                    menu_items = await asyncio.wait_for(
                                        menu_element.query_selector_all('a, button, li, div[role="option"]'), 
                                        timeout=1.0
                                    )
                                    
                                    for item in menu_items:
                                        try:
                                            item_text = await asyncio.wait_for(
                                                item.inner_text(), timeout=1.0
                                            )
                                            if not item_text.strip():
                                                continue
                                                
                                            # Click the menu item with timeout
                                            await asyncio.wait_for(item.click(), timeout=2.0)
                                            await page.wait_for_timeout(500)  # Reduced wait time
                                            
                                            # Check for new content with timeout
                                            new_content = await asyncio.wait_for(
                                                self._extract_dynamic_content(page), timeout=1.0
                                            )
                                            if new_content and new_content != expanded_content:
                                                dropdown_content += f"\nContent after clicking '{item_text.strip()}':\n{new_content}\n"
                                                
                                        except asyncio.TimeoutError:
                                            logger.warning(f"Timeout clicking menu item in {element_id}")
                                            continue
                                        except Exception as e:
                                            logger.warning(f"Error clicking menu item: {str(e)}")
                                            continue
                                            
                        except asyncio.TimeoutError:
                            logger.warning(f"Timeout processing menu element in {element_id}")
                            continue
                        except Exception as e:
                            logger.warning(f"Error processing menu element: {str(e)}")
                            continue
                            
                except asyncio.TimeoutError:
                    logger.warning(f"Timeout with menu selector {menu_selector}")
                    continue
                except Exception as e:
                    logger.warning(f"Error with menu selector {menu_selector}: {str(e)}")
                    continue
            
            # Try to close dropdown by clicking elsewhere with timeout
            try:
                await asyncio.wait_for(
                    page.click('body', position={'x': 10, 'y': 10}), timeout=1.0
                )
                await page.wait_for_timeout(300)
            except (asyncio.TimeoutError, Exception):
                pass
                
        except Exception as e:
            logger.error(f"Error handling custom dropdown {element_id}: {str(e)}")
        finally:
            # Restore original timeout
            page.set_default_timeout(original_timeout)
            
        dropdown_content += "=== END CUSTOM DROPDOWN CONTENT ===\n\n"
        return dropdown_content
    
    async def _extract_dynamic_content(self, page: Page) -> str:
        """Extract content that might have appeared dynamically."""
        try:
            # Look for content that might have appeared
            dynamic_selectors = [
                '.dynamic-content',
                '.ajax-content',
                '.loaded-content',
                '.dropdown-content',
                '.menu-content',
                '[data-loaded="true"]',
                '.visible',
                '.show',
                '.active'
            ]
            
            dynamic_content = ""
            
            for selector in dynamic_selectors:
                try:
                    elements = await page.query_selector_all(selector)
                    for element in elements:
                        if await element.is_visible():
                            text = await element.inner_text()
                            if text.strip():
                                dynamic_content += text.strip() + "\n"
                except Exception:
                    continue
                    
            return dynamic_content.strip()
            
        except Exception as e:
            logger.warning(f"Error extracting dynamic content: {str(e)}")
            return ""
    
    async def _extract_text_content(self, page: Page) -> str:
        """Extract all visible text content from the page."""
        try:
            # Get all text content from the body with enhanced EIS.gov.lv support
            text_content = await page.evaluate("""
                () => {
                    // Remove script and style elements
                    const scripts = document.querySelectorAll('script, style, noscript');
                    scripts.forEach(el => el.remove());
                    
                    // Get all text content
                    const body = document.body;
                    if (!body) return '';
                    
                    // Enhanced extraction for EIS.gov.lv structure
                    let text = '';
                    
                    // Extract structured data from forms and tables
                    const forms = body.querySelectorAll('form');
                    forms.forEach(form => {
                        const inputs = form.querySelectorAll('input, select, textarea');
                        inputs.forEach(input => {
                            const label = form.querySelector(`label[for="${input.id}"]`) || 
                                        input.previousElementSibling || 
                                        input.parentElement.querySelector('label');
                            const value = input.value || input.textContent || input.innerText || '';
                            const name = input.name || input.id || '';
                            
                            if (label && value) {
                                const labelText = label.innerText || label.textContent || '';
                                text += `${labelText.trim()}: ${value.trim()}\\n`;
                            } else if (name && value) {
                                text += `${name}: ${value.trim()}\\n`;
                            }
                        });
                    });
                    
                    // Extract table data more systematically
                    const tables = body.querySelectorAll('table');
                    tables.forEach(table => {
                        const rows = table.querySelectorAll('tr');
                        rows.forEach(row => {
                            const cells = row.querySelectorAll('td, th');
                            if (cells.length >= 2) {
                                const label = cells[0].innerText || cells[0].textContent || '';
                                const value = cells[1].innerText || cells[1].textContent || '';
                                if (label.trim() && value.trim()) {
                                    text += `${label.trim()}: ${value.trim()}\\n`;
                                }
                            }
                        });
                    });
                    
                    // Extract definition lists
                    const dlElements = body.querySelectorAll('dl');
                    dlElements.forEach(dl => {
                        const dts = dl.querySelectorAll('dt');
                        const dds = dl.querySelectorAll('dd');
                        for (let i = 0; i < Math.min(dts.length, dds.length); i++) {
                            const term = dts[i].innerText || dts[i].textContent || '';
                            const definition = dds[i].innerText || dds[i].textContent || '';
                            if (term.trim() && definition.trim()) {
                                text += `${term.trim()}: ${definition.trim()}\\n`;
                            }
                        }
                    });
                    
                    // Extract text from various elements
                    const textElements = body.querySelectorAll('p, h1, h2, h3, h4, h5, h6, li, span, div, a');
                    textElements.forEach(el => {
                        if (el.offsetParent !== null) { // Check if element is visible
                            const elementText = el.innerText || el.textContent || '';
                            if (elementText.trim()) {
                                // Skip if it's already captured in structured data
                                if (!text.includes(elementText.trim())) {
                                    text += elementText.trim() + '\\n';
                                }
                            }
                        }
                    });
                    
                    // Also get direct text content from body as fallback
                    const bodyText = body.innerText || body.textContent || '';
                    if (bodyText.trim() && !text.includes(bodyText.trim())) {
                        text = bodyText.trim();
                    }
                    
                    return text;
                }
            """)
            
            # Clean up the text
            if text_content:
                # Remove excessive whitespace
                text_content = re.sub(r'\n\s*\n', '\n\n', text_content)
                text_content = re.sub(r'[ \t]+', ' ', text_content)
                text_content = text_content.strip()
                
                # Additional HTML filtering as safety net
                text_content = self.html_filter.filter_html(text_content)
            
            return text_content
            
        except Exception as e:
            logger.error(f"Error extracting text content: {str(e)}")
            return ""
    
    async def _extract_document_links(self, page: Page, base_url: str) -> List[Dict[str, str]]:
        """Extract document link information without downloading anything."""
        try:
            document_links = await page.evaluate("""
                () => {
                    const links = document.querySelectorAll('a[href]');
                    const documents = [];
                    
                    // Process all links to find document references
                    links.forEach(link => {
                        const href = link.href;
                        const text = link.innerText || link.textContent || '';
                        const linkText = text.trim().toLowerCase();
                        
                        // Check if it's a direct document link
                        const isDirectDoc = href.match(/\\.(pdf|docx?|doc|xlsx?|xls|pptx?|ppt|txt|rtf|zip|rar|7z|tar|gz)$/i);
                        
                        // Check if it's a download link
                        const isDownloadLink = link.hasAttribute('download') ||
                                             linkText.includes('download') ||
                                             linkText.includes('get') ||
                                             linkText.includes('save') ||
                                             linkText.includes('export');
                        
                        // Check for common download patterns in URL
                        const hasDownloadPattern = href.includes('download') ||
                                                 href.includes('attachment') ||
                                                 href.includes('export') ||
                                                 href.includes('file=') ||
                                                 href.includes('action=download');
                        
                        if (isDirectDoc || isDownloadLink || hasDownloadPattern) {
                            // Try to determine filename
                            let filename = href.split('/').pop() || 'document';
                            
                            // Clean up filename
                            filename = filename.split('?')[0]; // Remove query params
                            if (!filename.includes('.')) {
                                // Try to get filename from download attribute or link text
                                const downloadAttr = link.getAttribute('download');
                                if (downloadAttr) {
                                    filename = downloadAttr;
                                } else if (text.trim()) {
                                    filename = text.trim().replace(/[^a-zA-Z0-9._-]/g, '_') + '.pdf';
                                }
                            }
                            
                            documents.push({
                                url: href,
                                text: text.trim(),
                                filename: filename,
                                type: 'document_reference'  // Changed type to indicate no download
                            });
                        }
                    });
                    
                    return documents;
                }
            """)
            
            # Convert relative URLs to absolute
            for doc in document_links:
                if not doc['url'].startswith('http'):
                    doc['url'] = urljoin(base_url, doc['url'])
            
            logger.info(f"Found {len(document_links)} document references (no downloads attempted)")
            return document_links
            
        except Exception as e:
            logger.error(f"Error extracting document links: {str(e)}")
            return []
    
    async def scrape_multiple_pages(self, urls: List[str]) -> List[Dict[str, str]]:
        """
        Scrape multiple pages concurrently.
        
        Args:
            urls: List of URLs to scrape
            
        Returns:
            List of scraped page data
        """
        tasks = [self.scrape_page(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle any exceptions
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append({
                    "url": urls[i],
                    "title": "",
                    "text": "",
                    "document_links": [],
                    "status": "error",
                    "error": str(result)
                })
            else:
                processed_results.append(result)
        
        return processed_results


# Example usage
async def main():
    """Example usage of the WebScraper."""
    urls = [
        "https://example.com",
        "https://httpbin.org/html"
    ]
    
    async with WebScraper(headless=True) as scraper:
        results = await scraper.scrape_multiple_pages(urls)
        
        for result in results:
            print(f"URL: {result['url']}")
            print(f"Title: {result['title']}")
            print(f"Status: {result['status']}")
            print(f"Text length: {len(result['text'])}")
            print(f"Document links: {len(result['document_links'])}")
            print("-" * 50)


if __name__ == "__main__":
    asyncio.run(main())
