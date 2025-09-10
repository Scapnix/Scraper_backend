"""
HTML content filtering utility to extract clean text from HTML content.
Removes HTML tags, scripts, styles, and other non-text elements.
"""

import re
import logging
from html import unescape
from bs4 import BeautifulSoup

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class HTMLFilter:
    """Filter HTML content to extract clean text only."""
    
    def __init__(self, remove_scripts: bool = True, remove_styles: bool = True, 
                 remove_comments: bool = True, preserve_links: bool = False):
        """
        Initialize the HTML filter.
        
        Args:
            remove_scripts: Whether to remove script tags and their content
            remove_styles: Whether to remove style tags and their content
            remove_comments: Whether to remove HTML comments
            preserve_links: Whether to preserve link text (default: False, removes links entirely)
        """
        self.remove_scripts = remove_scripts
        self.remove_styles = remove_styles
        self.remove_comments = remove_comments
        self.preserve_links = preserve_links
    
    def filter_html(self, content: str) -> str:
        """
        Filter HTML content to extract clean text.
        
        Args:
            content: HTML content to filter
            
        Returns:
            Clean text content with HTML tags removed
        """
        if not content or not isinstance(content, str):
            return ""
        
        # If content doesn't look like HTML, return as-is
        if not self._looks_like_html(content):
            return content.strip()
        
        try:
            # Parse HTML with BeautifulSoup
            soup = BeautifulSoup(content, 'html.parser')
            
            # Remove unwanted elements
            if self.remove_scripts:
                for script in soup(["script", "noscript"]):
                    script.decompose()
            
            if self.remove_styles:
                for style in soup(["style"]):
                    style.decompose()
            
            if self.remove_comments:
                # Remove HTML comments
                for comment in soup.find_all(string=lambda text: isinstance(text, str) and text.strip().startswith('<!--')):
                    comment.extract()
            
            # Handle links based on preference
            if not self.preserve_links:
                # Remove links but keep their text content
                for link in soup.find_all('a'):
                    link.unwrap()
            else:
                # Keep links but clean them up
                for link in soup.find_all('a'):
                    href = link.get('href', '')
                    text = link.get_text(strip=True)
                    if href and text:
                        link.string = f"{text} ({href})"
                    else:
                        link.unwrap()
            
            # Remove other unwanted elements
            unwanted_tags = [
                'nav', 'header', 'footer', 'aside', 'menu', 'menuitem',
                'iframe', 'embed', 'object', 'param', 'source', 'track',
                'canvas', 'svg', 'math', 'form', 'input', 'button', 'select',
                'textarea', 'label', 'fieldset', 'legend', 'optgroup', 'option',
                'datalist', 'output', 'progress', 'meter', 'details', 'summary'
            ]
            
            for tag in unwanted_tags:
                for element in soup.find_all(tag):
                    element.decompose()
            
            # Get text content
            text = soup.get_text(separator=' ', strip=True)
            
            # Clean up the text
            text = self._clean_text(text)
            
            return text
            
        except Exception as e:
            logger.warning(f"Error parsing HTML with BeautifulSoup, falling back to regex: {str(e)}")
            return self._filter_html_regex(content)
    
    def _looks_like_html(self, content: str) -> bool:
        """
        Check if content looks like HTML.
        
        Args:
            content: Content to check
            
        Returns:
            True if content appears to be HTML
        """
        # Quick check for HTML tags
        html_pattern = r'<[^>]+>'
        return bool(re.search(html_pattern, content))
    
    def _filter_html_regex(self, content: str) -> str:
        """
        Fallback HTML filtering using regex (when BeautifulSoup fails).
        
        Args:
            content: HTML content to filter
            
        Returns:
            Clean text content
        """
        # Remove script and style content
        content = re.sub(r'<script[^>]*>.*?</script>', '', content, flags=re.DOTALL | re.IGNORECASE)
        content = re.sub(r'<style[^>]*>.*?</style>', '', content, flags=re.DOTALL | re.IGNORECASE)
        content = re.sub(r'<noscript[^>]*>.*?</noscript>', '', content, flags=re.DOTALL | re.IGNORECASE)
        
        # Remove HTML comments
        content = re.sub(r'<!--.*?-->', '', content, flags=re.DOTALL)
        
        # Remove HTML tags
        content = re.sub(r'<[^>]+>', '', content)
        
        # Decode HTML entities
        content = unescape(content)
        
        # Clean up the text
        content = self._clean_text(content)
        
        return content
    
    def _clean_text(self, text: str) -> str:
        """
        Clean up extracted text.
        
        Args:
            text: Text to clean
            
        Returns:
            Cleaned text
        """
        if not text:
            return ""
        
        # Replace multiple whitespace with single space
        text = re.sub(r'\s+', ' ', text)
        
        # Remove excessive line breaks
        text = re.sub(r'\n\s*\n', '\n\n', text)
        
        # Remove leading/trailing whitespace
        text = text.strip()
        
        # Remove common unwanted patterns
        unwanted_patterns = [
            r'^\s*$',  # Empty lines
            r'^\s*[^\w\s]*\s*$',  # Lines with only punctuation
            r'^\s*\d+\s*$',  # Lines with only numbers
        ]
        
        lines = text.split('\n')
        cleaned_lines = []
        
        for line in lines:
            line = line.strip()
            if line and not any(re.match(pattern, line) for pattern in unwanted_patterns):
                cleaned_lines.append(line)
        
        return '\n'.join(cleaned_lines)
    
    def filter_multiple_contents(self, contents: list) -> list:
        """
        Filter multiple HTML contents.
        
        Args:
            contents: List of HTML contents to filter
            
        Returns:
            List of filtered text contents
        """
        return [self.filter_html(content) for content in contents]
    
    def is_html_content(self, content: str) -> bool:
        """
        Check if content contains HTML.
        
        Args:
            content: Content to check
            
        Returns:
            True if content contains HTML tags
        """
        return self._looks_like_html(content)


# Example usage and testing
def main():
    """Test the HTML filter with sample content."""
    filter_instance = HTMLFilter()
    
    # Test HTML content
    html_content = """
    <html>
    <head>
        <title>Test Page</title>
        <style>
            body { font-family: Arial; }
        </style>
        <script>
            console.log("This should be removed");
        </script>
    </head>
    <body>
        <h1>Main Title</h1>
        <p>This is a paragraph with <strong>bold text</strong> and <em>italic text</em>.</p>
        <a href="https://example.com">This is a link</a>
        <nav>
            <ul>
                <li>Navigation item 1</li>
                <li>Navigation item 2</li>
            </ul>
        </nav>
        <div>
            <p>Another paragraph with <span>inline content</span>.</p>
        </div>
        <!-- This is a comment that should be removed -->
    </body>
    </html>
    """
    
    print("Original HTML:")
    print(html_content)
    print("\n" + "="*50 + "\n")
    
    filtered_text = filter_instance.filter_html(html_content)
    print("Filtered Text:")
    print(filtered_text)
    print("\n" + "="*50 + "\n")
    
    # Test with non-HTML content
    plain_text = "This is just plain text without any HTML tags."
    print("Plain text input:")
    print(plain_text)
    print("Filtered result:")
    print(filter_instance.filter_html(plain_text))


if __name__ == "__main__":
    main()
