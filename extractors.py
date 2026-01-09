"""
Content extractors for different URL types.
Handles: Twitter/X, YouTube, Articles/Blogs, Generic video/audio
"""

import re
import requests
from urllib.parse import urlparse, parse_qs
from datetime import datetime
from bs4 import BeautifulSoup

# User agent for requests
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}


def detect_content_type(url):
    """Detect the type of content from URL."""
    parsed = urlparse(url.lower())
    domain = parsed.netloc.replace('www.', '')

    # Twitter/X
    if domain in ['twitter.com', 'x.com']:
        return 'tweet'

    # YouTube
    if domain in ['youtube.com', 'youtu.be', 'm.youtube.com']:
        return 'youtube'

    # Common video platforms
    if domain in ['vimeo.com', 'dailymotion.com', 'twitch.tv']:
        return 'video'

    # Common podcast/audio platforms
    if domain in ['spotify.com', 'soundcloud.com', 'podcasts.apple.com', 'anchor.fm']:
        return 'audio'

    # Check file extension
    path = parsed.path.lower()
    if any(path.endswith(ext) for ext in ['.mp4', '.webm', '.mov', '.avi']):
        return 'video'
    if any(path.endswith(ext) for ext in ['.mp3', '.wav', '.m4a', '.ogg']):
        return 'audio'

    # Default to article
    return 'article'


def extract_content(url):
    """Main extraction function - routes to appropriate extractor."""
    content_type = detect_content_type(url)

    extractors = {
        'tweet': extract_tweet,
        'youtube': extract_youtube,
        'article': extract_article,
        'video': extract_video,
        'audio': extract_audio,
    }

    extractor = extractors.get(content_type, extract_article)
    data = extractor(url)
    data['content_type'] = content_type

    return data


def extract_tweet(url):
    """
    Extract tweet data.
    Note: Twitter's API requires authentication. This extracts basic info
    from the page metadata. For full metrics, consider using Twitter API v2.
    """
    data = {
        'title': None,
        'text': None,
        'author': None,
        'likes': None,
        'retweets': None,
        'views': None,
        'source_date': None,
    }

    try:
        # Try to get basic info from page
        response = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(response.text, 'html.parser')

        # Try to get from meta tags
        og_title = soup.find('meta', property='og:title')
        og_desc = soup.find('meta', property='og:description')

        if og_title:
            # Title usually contains author info
            title_text = og_title.get('content', '')
            data['title'] = title_text
            # Extract author from title (format: "Author on X: ...")
            if ' on X:' in title_text or ' on Twitter:' in title_text:
                data['author'] = title_text.split(' on ')[0]

        if og_desc:
            data['text'] = og_desc.get('content', '')

        # Extract tweet ID for reference
        match = re.search(r'/status/(\d+)', url)
        if match:
            data['tweet_id'] = match.group(1)

    except Exception as e:
        data['error'] = str(e)

    return data


def extract_youtube(url):
    """Extract YouTube video data including transcript."""
    data = {
        'title': None,
        'text': None,  # Will store transcript
        'author': None,
        'thumbnail_url': None,
        'duration': None,
        'views': None,
        'source_date': None,
    }

    # Extract video ID
    video_id = None
    parsed = urlparse(url)

    if 'youtu.be' in parsed.netloc:
        video_id = parsed.path.strip('/')
    elif 'youtube.com' in parsed.netloc:
        if 'v=' in url:
            query = parse_qs(parsed.query)
            video_id = query.get('v', [None])[0]
        elif '/shorts/' in url:
            video_id = parsed.path.split('/shorts/')[-1].split('/')[0]

    if video_id:
        data['thumbnail_url'] = f'https://img.youtube.com/vi/{video_id}/maxresdefault.jpg'

    try:
        # Get page metadata
        response = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(response.text, 'html.parser')

        og_title = soup.find('meta', property='og:title')
        if og_title:
            data['title'] = og_title.get('content', '')

        # Try to get channel name
        author_meta = soup.find('link', itemprop='name')
        if author_meta:
            data['author'] = author_meta.get('content', '')

        # Try to get transcript
        if video_id:
            try:
                from youtube_transcript_api import YouTubeTranscriptApi
                transcript_list = YouTubeTranscriptApi.get_transcript(video_id)
                transcript_text = ' '.join([entry['text'] for entry in transcript_list])
                data['text'] = transcript_text
            except Exception as e:
                data['text'] = f'[Transcript unavailable: {str(e)}]'

    except Exception as e:
        data['error'] = str(e)

    return data


def extract_article(url):
    """Extract article/blog content using BeautifulSoup."""
    data = {
        'title': None,
        'text': None,
        'author': None,
        'source_date': None,
    }

    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(response.text, 'html.parser')

        # Get title from og:title or title tag
        og_title = soup.find('meta', property='og:title')
        if og_title:
            data['title'] = og_title.get('content', '')
        else:
            title_tag = soup.find('title')
            if title_tag:
                data['title'] = title_tag.text.strip()

        # Try to get author
        author_meta = soup.find('meta', attrs={'name': 'author'})
        if author_meta:
            data['author'] = author_meta.get('content', '')

        # Try to get article content
        # First, look for article or main content areas
        article = soup.find('article') or soup.find('main') or soup.find(class_=re.compile(r'article|content|post'))

        if article:
            # Remove unwanted elements
            for tag in article(['script', 'style', 'nav', 'aside', 'footer', 'header']):
                tag.decompose()
            paragraphs = article.find_all('p')
        else:
            # Fall back to all paragraphs
            for tag in soup(['script', 'style', 'nav', 'header', 'footer', 'aside']):
                tag.decompose()
            paragraphs = soup.find_all('p')

        data['text'] = '\n\n'.join(p.get_text().strip() for p in paragraphs if p.get_text().strip())

    except Exception as e:
        data['error'] = str(e)

    return data


def extract_video(url):
    """Extract video metadata. Transcription requires external service."""
    data = {
        'title': None,
        'text': '[Video content - transcription requires external service]',
        'author': None,
        'thumbnail_url': None,
        'duration': None,
    }

    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(response.text, 'html.parser')

        og_title = soup.find('meta', property='og:title')
        if og_title:
            data['title'] = og_title.get('content', '')

        og_image = soup.find('meta', property='og:image')
        if og_image:
            data['thumbnail_url'] = og_image.get('content', '')

    except Exception as e:
        data['error'] = str(e)

    return data


def extract_audio(url):
    """Extract audio/podcast metadata. Transcription requires external service."""
    data = {
        'title': None,
        'text': '[Audio content - transcription requires external service]',
        'author': None,
        'duration': None,
    }

    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(response.text, 'html.parser')

        og_title = soup.find('meta', property='og:title')
        if og_title:
            data['title'] = og_title.get('content', '')

        # Try to find author/artist
        og_site = soup.find('meta', property='og:site_name')
        if og_site:
            data['author'] = og_site.get('content', '')

    except Exception as e:
        data['error'] = str(e)

    return data
