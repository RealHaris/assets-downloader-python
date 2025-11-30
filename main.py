import os
import re
import requests
from urllib.parse import urljoin, urlparse, unquote
from pathlib import Path
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
import mimetypes

class AssetDownloader:
    def __init__(self, url, output_dir="downloaded_assets"):
        self.url = url
        self.output_dir = output_dir
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        self.downloaded = set()
        
    def get_page_content(self):
        """Fetch the HTML content of the page"""
        try:
            response = self.session.get(self.url, timeout=30)
            response.raise_for_status()
            return response.text
        except Exception as e:
            print(f"Error fetching page: {e}")
            return None
    
    def extract_assets(self, html):
        """Extract all asset URLs from HTML"""
        soup = BeautifulSoup(html, 'html.parser')
        assets = set()
        
        # Extract images
        for img in soup.find_all('img'):
            src = img.get('src') or img.get('data-src') or img.get('data-lazy-src')
            if src:
                assets.add(urljoin(self.url, src))
            # Check for srcset
            srcset = img.get('srcset')
            if srcset:
                for item in srcset.split(','):
                    url = item.strip().split()[0]
                    assets.add(urljoin(self.url, url))
        
        # Extract videos
        for video in soup.find_all(['video', 'source']):
            src = video.get('src')
            if src:
                assets.add(urljoin(self.url, src))
        
        # Extract from picture elements
        for source in soup.find_all('source'):
            src = source.get('src') or source.get('srcset')
            if src:
                assets.add(urljoin(self.url, src))
        
        # Extract background images from inline styles
        for elem in soup.find_all(style=True):
            style = elem['style']
            urls = re.findall(r'url\(["\']?([^"\'()]+)["\']?\)', style)
            for url in urls:
                assets.add(urljoin(self.url, url))
        
        # Extract from link tags (icons, etc)
        for link in soup.find_all('link', rel=['icon', 'apple-touch-icon']):
            href = link.get('href')
            if href:
                assets.add(urljoin(self.url, href))
        
        return assets
    
    def filter_hd_assets(self, assets):
        """Filter for high-quality assets"""
        hd_patterns = [
            r'(?i)(large|high|hd|original|full|2x|3x|@2x|@3x|1920|2048|4k)',
            r'(?i)\.(jpg|jpeg|png|webp|gif|svg|mp4|mov|avi|mkv|webm)$'
        ]
        
        filtered = []
        for asset in assets:
            # Check if URL contains HD indicators or is a media file
            if any(re.search(pattern, asset) for pattern in hd_patterns):
                filtered.append(asset)
            # Include all video files
            elif any(ext in asset.lower() for ext in ['.mp4', '.mov', '.avi', '.webm', '.mkv']):
                filtered.append(asset)
        
        # If no HD-specific assets found, return all media assets
        if not filtered:
            filtered = [a for a in assets if re.search(r'\.(jpg|jpeg|png|webp|gif|svg|mp4|mov|webm)$', a, re.I)]
        
        return filtered
    
    def get_filename(self, url):
        """Generate a safe filename from URL"""
        parsed = urlparse(url)
        path = unquote(parsed.path)
        filename = os.path.basename(path) or 'index'
        
        # Add extension if missing
        if not os.path.splitext(filename)[1]:
            filename += '.jpg'
        
        # Sanitize filename
        filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
        return filename[:255]  # Limit filename length
    
    def download_asset(self, url):
        """Download a single asset"""
        if url in self.downloaded:
            return None
        
        try:
            filename = self.get_filename(url)
            filepath = os.path.join(self.output_dir, filename)
            
            # Skip if already exists
            if os.path.exists(filepath):
                print(f"Skipped (exists): {filename}")
                self.downloaded.add(url)
                return None
            
            response = self.session.get(url, timeout=30, stream=True)
            response.raise_for_status()
            
            # Get file size
            total_size = int(response.headers.get('content-length', 0))
            
            # Write file
            with open(filepath, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            self.downloaded.add(url)
            size_mb = os.path.getsize(filepath) / (1024 * 1024)
            print(f"Downloaded: {filename} ({size_mb:.2f} MB)")
            return filepath
            
        except Exception as e:
            print(f"Error downloading {url}: {e}")
            return None
    
    def download_all(self, max_workers=5):
        """Download all assets with parallel processing"""
        # Create output directory
        Path(self.output_dir).mkdir(parents=True, exist_ok=True)
        
        # Get page content
        print(f"Fetching content from: {self.url}")
        html = self.get_page_content()
        if not html:
            return
        
        # Extract assets
        print("Extracting asset URLs...")
        all_assets = self.extract_assets(html)
        print(f"Found {len(all_assets)} total assets")
        
        # Filter for HD assets
        hd_assets = self.filter_hd_assets(all_assets)
        print(f"Filtered to {len(hd_assets)} high-quality assets")
        
        if not hd_assets:
            print("No assets found to download")
            return
        
        # Download assets in parallel
        print(f"\nDownloading to: {os.path.abspath(self.output_dir)}\n")
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(self.download_asset, asset): asset 
                      for asset in hd_assets}
            
            for future in as_completed(futures):
                future.result()
        
        print(f"\n✓ Download complete! {len(self.downloaded)} assets saved to {self.output_dir}")

def main():
    # Example usage
    url = input("Enter URL to download assets from: ").strip()
    
    if not url:
        print("No URL provided. Using example URL...")
        url = "https://pixelied.com/convert/png-converter/png-to-jpg"
    
    # Optional: custom output directory
    output = input("Enter output directory (press Enter for 'downloaded_assets'): ").strip()
    output_dir = output if output else "downloaded_assets"
    
    downloader = AssetDownloader(url, output_dir)
    downloader.download_all(max_workers=5)

if __name__ == "__main__":
    main()
