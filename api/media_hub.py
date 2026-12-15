import ipaddress
import json
import os
import socket
import uuid
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from flask import Blueprint, request, g
from flask_restful import Api, Resource
from api.authorize import token_required

media_hub_api = Blueprint('media_hub_api', __name__, url_prefix='/api')
api = Api(media_hub_api)

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'instance', 'data')
MEDIA_FILE = os.path.join(DATA_DIR, 'media_articles.json')
PENDING_FILE = os.path.join(DATA_DIR, 'pending_media.json')
CONFIG_FILE = os.path.join(DATA_DIR, 'scraper_config.json')

DEFAULT_THUMBNAIL = 'https://placehold.co/600x340/fdf3e7/604140?text=NCSNCF+Media'
NCSNCF_MEDIA_URLS = [
    'https://www.ncspecialneedsfoundation.com/news',
    'https://www.ncspecialneedsfoundation.com/videos',
    'https://www.ncspecialneedsfoundation.com/copy-of-media',
    'https://www.ncspecialneedsfoundation.com/community-impact',
]

SKIP_TITLES = {
    'north county special needs community foundation',
    'voltaire',
    'top of page',
    'bottom of page',
    'contact us',
    'subscribe',
}


def load_media_articles():
    if not os.path.exists(MEDIA_FILE):
        return []
    try:
        with open(MEDIA_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_media_articles(data):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(MEDIA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def load_pending_media():
    if not os.path.exists(PENDING_FILE):
        return []
    try:
        with open(PENDING_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_pending_media(data):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(PENDING_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_scraper_config():
    default_cfg = {
        'enabled': True,
        'last_run': None,
        'dismissed_keys': [],
        'hidden_items': [],
        'custom_urls': [],
    }
    if not os.path.exists(CONFIG_FILE):
        return default_cfg
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            loaded = json.load(f)
            if not isinstance(loaded, dict):
                return default_cfg
            loaded.setdefault('enabled', True)
            loaded.setdefault('last_run', None)
            loaded.setdefault('dismissed_keys', [])
            loaded.setdefault('hidden_items', [])
            loaded.setdefault('custom_urls', [])
            if loaded['dismissed_keys'] and not loaded['hidden_items']:
                loaded['hidden_items'] = [
                    {'key': k, 'title': k, 'url': k if str(k).startswith('http') else ''}
                    for k in loaded['dismissed_keys']
                ]
            return loaded
    except (FileNotFoundError, json.JSONDecodeError):
        return default_cfg


def save_scraper_config(config):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)


def is_editor_or_admin(user):
    if not user:
        return False
    if hasattr(user, 'is_admin') and user.is_admin():
        return True
    user_uid = (getattr(user, 'uid', '') or '').lower()
    user_name = (getattr(user, 'name', '') or '').lower()
    user_role = (getattr(user, 'role', '') or '').lower()
    if user_role in ['admin', 'teacher', 'staff']:
        return True
    if 'tony' in user_uid or 'rubino' in user_uid or 'tony' in user_name or 'rubino' in user_name:
        return True
    return False


def is_safe_public_url(raw_url):
    try:
        parsed = urlparse(str(raw_url).strip())
        if parsed.scheme not in ('http', 'https') or not parsed.hostname:
            return False
        resolved_ip = ipaddress.ip_address(socket.gethostbyname(parsed.hostname))
        return not (
            resolved_ip.is_private
            or resolved_ip.is_loopback
            or resolved_ip.is_link_local
            or resolved_ip.is_reserved
        )
    except Exception:
        return False


def extract_article_from_url(target_url):
    clean_url = str(target_url).strip()
    if not is_safe_public_url(clean_url):
        raise ValueError('Invalid or restricted URL. Please provide a public http/https link.')

    headers = {'User-Agent': 'Mozilla/5.0 (compatible; NCSNCFMediaSync/1.0)'}
    resp = requests.get(clean_url, headers=headers, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, 'html.parser')

    def meta_content(*selectors):
        for sel in selectors:
            tag = soup.select_one(sel)
            if tag and tag.get('content'):
                return tag['content'].strip()
        return ''

    title = (
        meta_content("meta[property='og:title']", "meta[name='twitter:title']")
        or (soup.select_one('h1').get_text(' ', strip=True) if soup.select_one('h1') else '')
        or (soup.title.get_text(' ', strip=True) if soup.title else 'Untitled Article')
    )
    summary = (
        meta_content("meta[property='og:description']", "meta[name='description']")
        or ' '.join(p.get_text(' ', strip=True) for p in soup.select('article p, main p, p')[:2])[:400]
    )
    raw_img = meta_content("meta[property='og:image']", "meta[name='twitter:image']")
    thumbnail = urljoin(clean_url, raw_img) if raw_img else DEFAULT_THUMBNAIL
    site_name = meta_content("meta[property='og:site_name']") or urlparse(clean_url).netloc
    pub_date = (
        meta_content("meta[property='article:published_time']")[:10]
        or datetime.now(timezone.utc).strftime('%Y-%m-%d')
    )

    is_video = any(h in clean_url.lower() for h in ('youtube.com', 'youtu.be', 'vimeo.com'))
    return {
        'id': str(uuid.uuid4())[:8],
        'title': title[:200],
        'date': pub_date,
        'category': 'Video' if is_video else 'Article',
        'source': site_name,
        'url': clean_url,
        'summary': summary[:400] or f'Imported from {site_name}',
        'thumbnail': thumbnail,
        'author': 'Admin Imported',
    }


def scrape_ncsyncf_suggestions(force=False):
    config = get_scraper_config()
    if not config.get('enabled', True) and not force:
        return {'status': 'disabled', 'suggested': 0, 'pending': load_pending_media()}

    published = load_media_articles()
    pending = load_pending_media()
    hidden_keys = {
        h.get('key', '').strip().lower()
        for h in config.get('hidden_items', [])
        if isinstance(h, dict) and h.get('key')
    }
    dismissed = {str(k).strip().lower() for k in config.get('dismissed_keys', [])} | hidden_keys
    seen_keys = {
        (item.get('url') or item.get('title', '')).strip().lower()
        for item in (published + pending)
    } | dismissed

    added_count = 0
    headers = {'User-Agent': 'Mozilla/5.0 (compatible; NCSNCFMediaSync/1.0)'}

    # 1. Scrape built-in NCSNCF Wix pages
    for page_url in dict.fromkeys(NCSNCF_MEDIA_URLS):
        try:
            resp = requests.get(page_url, headers=headers, timeout=15)
            resp.raise_for_status()
        except requests.RequestException:
            continue

        soup = BeautifulSoup(resp.text, 'html.parser')

        # Capture any embedded YouTube / Vimeo iframes
        for iframe in soup.select('iframe[src]'):
            src = urljoin(page_url, iframe['src'])
            if not any(host in src.lower() for host in ('youtube.com', 'youtu.be', 'vimeo.com')):
                continue
            dedup_key = src.strip().lower()
            if dedup_key in seen_keys:
                continue

            sec = iframe.find_parent('section') or iframe.parent
            heading = sec.select_one('h1, h2, h3, h4') if sec else None
            title = heading.get_text(' ', strip=True) if heading else 'NCSNCF Featured Video'

            pending.append({
                'id': str(uuid.uuid4())[:8],
                'title': title,
                'date': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
                'category': 'Video',
                'source': 'North County Special Needs Community Foundation',
                'url': src,
                'summary': 'Video featured on the NCSNCF website.',
                'thumbnail': DEFAULT_THUMBNAIL,
                'author': 'NCSNCF Suggested',
                'dedup_key': dedup_key,
            })
            seen_keys.add(dedup_key)
            added_count += 1

        # Pair Wix headings with sibling paragraphs, links, and images in the same section
        for heading in soup.select('h1, h2, h3, h4'):
            if heading.find_parent(['header', 'footer', 'nav']):
                continue

            title = heading.get_text(' ', strip=True)
            if not title or len(title) < 4 or title.lower() in SKIP_TITLES:
                continue

            container = heading.parent
            for _ in range(3):
                if container and container.parent and container.parent.name not in ('body', 'html', '[document]'):
                    if len(container.select('p')) >= 1 or container.select_one('a[href], img[src]'):
                        break
                    container = container.parent

            if not container:
                continue

            paragraphs = [
                p.get_text(' ', strip=True)
                for p in container.select('p')
                if p.get_text(strip=True) and p.get_text(strip=True) != title
            ]

            link = None
            for a in container.select('a[href]'):
                href = (a.get('href') or '').strip()
                if href and not href.startswith(('#', 'mailto:', 'tel:')):
                    link = urljoin(page_url, href)
                    break

            img = container.select_one('img[src]')
            thumb = urljoin(page_url, img['src']) if img and img.get('src') else DEFAULT_THUMBNAIL

            if not paragraphs and not link:
                continue

            item_url = link or page_url
            dedup_key = (item_url if item_url != page_url else title).strip().lower()
            if dedup_key in seen_keys:
                continue

            is_video = 'videos' in page_url or any(v in item_url.lower() for v in ('youtube.com', 'youtu.be', 'vimeo.com'))
            pending.append({
                'id': str(uuid.uuid4())[:8],
                'title': title,
                'date': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
                'category': 'Video' if is_video else 'Article',
                'source': 'North County Special Needs Community Foundation',
                'url': item_url,
                'summary': ' '.join(paragraphs)[:400] or f'Featured on {page_url}',
                'thumbnail': thumb,
                'author': 'NCSNCF Suggested',
                'dedup_key': dedup_key,
            })
            seen_keys.add(dedup_key)
            added_count += 1

    # 2. Scrape admin-saved custom source URLs via Open Graph / article metadata
    for custom_url in dict.fromkeys(config.get('custom_urls', [])):
        dedup_key = custom_url.strip().lower()
        if dedup_key in seen_keys:
            continue
        try:
            article = extract_article_from_url(custom_url)
            article['dedup_key'] = dedup_key
            pending.append(article)
            seen_keys.add(dedup_key)
            added_count += 1
        except (ValueError, requests.RequestException):
            continue

    save_pending_media(pending)
    config['last_run'] = datetime.now(timezone.utc).isoformat()
    save_scraper_config(config)
    return {'status': 'ok', 'suggested': added_count, 'pending': pending}


class MediaHubAPI(Resource):
    def get(self):
        return load_media_articles(), 200

    @token_required()
    def post(self):
        if not is_editor_or_admin(g.current_user):
            return {'message': 'Admin privilege required to publish media.'}, 403

        body = request.get_json(silent=True) or {}
        title = str(body.get('title') or '').strip()
        if not title:
            return {'message': 'Title is required.'}, 400

        articles = load_media_articles()
        new_article = {
            'id': str(uuid.uuid4())[:8],
            'title': title,
            'date': str(body.get('date') or datetime.now(timezone.utc).strftime('%Y-%m-%d')).strip(),
            'category': str(body.get('category') or 'Article').strip(),
            'source': str(body.get('source') or 'North County Special Needs Community Foundation').strip(),
            'url': str(body.get('url') or '').strip(),
            'summary': str(body.get('summary') or '').strip(),
            'thumbnail': str(body.get('thumbnail') or DEFAULT_THUMBNAIL).strip() or DEFAULT_THUMBNAIL,
            'author': str(body.get('author') or getattr(g.current_user, 'name', 'Admin')).strip(),
        }
        articles.insert(0, new_article)
        save_media_articles(articles)
        return {'message': 'Media item published.', 'article': new_article, 'articles': articles}, 201

    @token_required()
    def put(self):
        if not is_editor_or_admin(g.current_user):
            return {'message': 'Admin privilege required to update media.'}, 403

        body = request.get_json(silent=True) or {}
        item_id = str(body.get('id') or '').strip()
        if not item_id:
            return {'message': 'Article id is required.'}, 400

        articles = load_media_articles()
        target = next((a for a in articles if str(a.get('id')) == item_id), None)
        if not target:
            return {'message': f'Media item {item_id} not found.'}, 404

        for field in ('title', 'date', 'category', 'source', 'url', 'summary', 'transcript', 'thumbnail', 'author'):
            if field in body and body[field] is not None:
                target[field] = str(body[field]).strip()
        if 'featured' in body and body['featured'] is not None:
            target['featured'] = bool(body['featured'])

        save_media_articles(articles)
        return {'message': 'Media item updated.', 'article': target, 'articles': articles}, 200

    @token_required()
    def delete(self):
        if not is_editor_or_admin(g.current_user):
            return {'message': 'Admin privilege required to delete media.'}, 403

        body = request.get_json(silent=True) or {}
        item_id = str(body.get('id') or request.args.get('id') or '').strip()
        if not item_id:
            return {'message': 'Article id is required.'}, 400

        articles = load_media_articles()
        updated = [a for a in articles if str(a.get('id')) != item_id]
        if len(updated) == len(articles):
            return {'message': f'Media item {item_id} not found.'}, 404

        save_media_articles(updated)
        return {'message': 'Media item deleted.', 'articles': updated}, 200


class MediaScraperConfigAPI(Resource):
    @token_required()
    def get(self):
        if not is_editor_or_admin(g.current_user):
            return {'message': 'Admin privilege required to manage scraper.'}, 403
        return {
            'config': get_scraper_config(),
            'pending': load_pending_media(),
        }, 200

    @token_required()
    def post(self):
        if not is_editor_or_admin(g.current_user):
            return {'message': 'Admin privilege required to manage scraper.'}, 403

        body = request.get_json(silent=True) or {}
        config = get_scraper_config()

        if 'enabled' in body:
            config['enabled'] = bool(body['enabled'])
            save_scraper_config(config)

        if 'custom_urls' in body and isinstance(body['custom_urls'], list):
            cleaned = []
            for raw in body['custom_urls']:
                if not isinstance(raw, str) or not raw.strip():
                    continue
                if not is_safe_public_url(raw):
                    return {'message': f'Invalid or restricted URL: {raw}'}, 400
                cleaned.append(raw.strip())
            config['custom_urls'] = list(dict.fromkeys(cleaned))
            save_scraper_config(config)

        if body.get('scrape_url'):
            try:
                article = extract_article_from_url(body['scrape_url'])
                pending = load_pending_media()
                dedup_key = article['url'].lower()
                article['dedup_key'] = dedup_key
                pending = [p for p in pending if (p.get('dedup_key') or '').lower() != dedup_key]
                pending.insert(0, article)
                save_pending_media(pending)
                return {
                    'message': 'Link scraped and added to pending suggestions.',
                    'article': article,
                    'pending': pending,
                    'config': get_scraper_config(),
                }, 200
            except ValueError as e:
                return {'message': str(e)}, 400
            except requests.RequestException as e:
                return {'message': f'Failed to fetch link: {str(e)}'}, 502

        if body.get('run_now'):
            try:
                result = scrape_ncsyncf_suggestions(force=bool(body.get('force', True)))
                return {
                    'message': f"Scrape completed. {result['suggested']} new suggestion(s) found.",
                    'config': get_scraper_config(),
                    **result,
                }, 200
            except requests.RequestException as e:
                return {'message': f'Failed to fetch NCSNCF media page: {str(e)}'}, 502

        return {
            'message': 'Scraper configuration updated.',
            'config': config,
        }, 200


class MediaSuggestionActionAPI(Resource):
    @token_required()
    def post(self):
        if not is_editor_or_admin(g.current_user):
            return {'message': 'Admin privilege required to manage suggestions.'}, 403

        body = request.get_json(silent=True) or {}
        action = (body.get('action') or '').strip().lower()

        if action == 'dismiss_all':
            save_pending_media([])
            return {
                'message': 'All pending suggestions dismissed until next scan.',
                'pending': [],
            }, 200

        if action == 'unhide':
            key = str(body.get('key') or '').strip().lower()
            if not key:
                return {'message': "'key' is required to unhide an item."}, 400
            config = get_scraper_config()
            config['hidden_items'] = [
                h for h in config.get('hidden_items', [])
                if (h.get('key') or '').strip().lower() != key
            ]
            config['dismissed_keys'] = [
                k for k in config.get('dismissed_keys', [])
                if str(k).strip().lower() != key
            ]
            save_scraper_config(config)
            return {
                'message': 'Item unhidden. It will reappear on the next scan.',
                'config': config,
            }, 200

        item_id = str(body.get('id') or '').strip()
        if not item_id or action not in ('approve', 'dismiss', 'hide'):
            return {'message': "Valid 'id' and 'action' ('approve', 'dismiss', 'hide', 'dismiss_all', 'unhide') are required."}, 400

        pending = load_pending_media()
        target = next((p for p in pending if str(p.get('id')) == item_id), None)
        if not target:
            return {'message': f'Suggestion {item_id} not found.'}, 404

        pending = [p for p in pending if str(p.get('id')) != item_id]
        save_pending_media(pending)

        if action == 'approve':
            articles = load_media_articles()
            for field in ('title', 'date', 'category', 'source', 'url', 'summary', 'thumbnail', 'author'):
                if field in body and body[field] is not None:
                    target[field] = str(body[field]).strip()
            target.pop('dedup_key', None)
            articles.insert(0, target)
            save_media_articles(articles)
            return {
                'message': 'Suggestion approved and published.',
                'article': target,
                'articles': articles,
                'pending': pending,
            }, 200

        if action == 'hide':
            config = get_scraper_config()
            dedup_key = (
                target.get('dedup_key')
                or (target.get('url') if target.get('url') else target.get('title', ''))
            ).strip().lower()

            if dedup_key:
                hidden = config.get('hidden_items', [])
                if not any((h.get('key') or '').lower() == dedup_key for h in hidden):
                    hidden.append({
                        'key': dedup_key,
                        'title': target.get('title') or dedup_key,
                        'url': target.get('url') or '',
                    })
                config['hidden_items'] = hidden

                dismissed = set(config.get('dismissed_keys', []))
                dismissed.add(dedup_key)
                config['dismissed_keys'] = list(dismissed)
                save_scraper_config(config)

            return {
                'message': 'Suggestion permanently hidden from future scans.',
                'pending': pending,
                'config': config,
            }, 200

        # action == 'dismiss': temporary removal only (reappears on next scan)
        return {
            'message': 'Suggestion dismissed until next scan.',
            'pending': pending,
        }, 200


api.add_resource(MediaHubAPI, '/media-hub')
api.add_resource(MediaScraperConfigAPI, '/media-hub/scraper')
api.add_resource(MediaSuggestionActionAPI, '/media-hub/suggestions')