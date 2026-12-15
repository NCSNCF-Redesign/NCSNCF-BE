import json
import os
import uuid
from flask import Blueprint, request, jsonify, g
from flask_restful import Api, Resource
from api.authorize import token_required

media_hub_api = Blueprint('media_hub_api', __name__, url_prefix='/api')
api = Api(media_hub_api)

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'instance', 'data')
MEDIA_FILE = os.path.join(DATA_DIR, 'media_articles.json')

def load_media_articles():
    if not os.path.exists(MEDIA_FILE):
        return []
    try:
        with open(MEDIA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_media_articles(data):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(MEDIA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def is_editor_or_admin(user):
    """
    Checks if current authenticated user has administrative or editor privileges.
    Tony Rubino or any Admin / Teacher role can update articles.
    """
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

class MediaHubAPI(Resource):
    def get(self):
        """
        Public endpoint: returns all media articles and press coverage.
        Supports query params:
          - category: filter by category (Article, Video, Press Release, etc.)
          - sort: 'date_desc' (default), 'date_asc', 'title_asc', 'title_desc'
        """
        articles = load_media_articles()
        category = request.args.get('category', '').strip()
        sort_by = request.args.get('sort', 'date_desc').strip()

        if category and category.lower() != 'all':
            articles = [a for a in articles if a.get('category', '').lower() == category.lower()]

        if sort_by == 'date_asc':
            articles.sort(key=lambda x: str(x.get('date', '')))
        elif sort_by == 'title_asc':
            articles.sort(key=lambda x: str(x.get('title', '')).lower())
        elif sort_by == 'title_desc':
            articles.sort(key=lambda x: str(x.get('title', '')).lower(), reverse=True)
        else:
            # Default: newest date first
            articles.sort(key=lambda x: str(x.get('date', '')), reverse=True)

        return jsonify(articles)

    @token_required()
    def post(self):
        """
        Admin / Tony Rubino endpoint: Create a new media / press item.
        """
        current_user = g.current_user
        if not is_editor_or_admin(current_user):
            return {'message': 'Admin or Editor privilege required to manage media hub.'}, 403

        body = request.get_json(silent=True) or {}
        title = (body.get('title') or '').strip()
        date_val = (body.get('date') or '').strip()
        category = (body.get('category') or 'Article').strip()
        source = (body.get('source') or '').strip()
        url = (body.get('url') or '').strip()
        summary = (body.get('summary') or '').strip()
        transcript = (body.get('transcript') or '').strip()
        thumbnail = (body.get('thumbnail') or '').strip()
        author = (body.get('author') or (getattr(current_user, 'name', None) or 'Tony Rubino')).strip()
        featured = bool(body.get('featured', False))

        if not title or not date_val:
            return {'message': 'Title and date are required.'}, 400

        articles = load_media_articles()
        new_item = {
            'id': str(uuid.uuid4())[:8],
            'title': title,
            'date': date_val,
            'category': category,
            'source': source,
            'url': url,
            'summary': summary,
            'transcript': transcript,
            'thumbnail': thumbnail or 'https://raw.githubusercontent.com/NCSNCF-Redesign/NCSNCF-FE/main/images/NCSNCF.jpg',
            'author': author,
            'featured': featured,
        }

        articles.append(new_item)
        save_media_articles(articles)
        return jsonify({'message': 'Article created successfully', 'article': new_item, 'articles': articles}), 201

    @token_required()
    def put(self):
        """
        Admin / Tony Rubino endpoint: Update an existing article.
        """
        current_user = g.current_user
        if not is_editor_or_admin(current_user):
            return {'message': 'Admin or Editor privilege required.'}, 403

        body = request.get_json(silent=True) or {}
        item_id = str(body.get('id') or '').strip()
        if not item_id:
            return {'message': 'Article id is required for update.'}, 400

        articles = load_media_articles()
        target = None
        for a in articles:
            if str(a.get('id')) == item_id:
                target = a
                break

        if not target:
            return {'message': f'Article with id {item_id} not found.'}, 404

        for field in ('title', 'date', 'category', 'source', 'url', 'summary', 'transcript', 'thumbnail', 'author'):
            if field in body and body[field] is not None:
                target[field] = str(body[field]).strip()
        if 'featured' in body and body['featured'] is not None:
            target['featured'] = bool(body['featured'])

        save_media_articles(articles)
        return jsonify({'message': 'Article updated successfully', 'article': target, 'articles': articles}), 200

    @token_required()
    def delete(self):
        """
        Admin / Tony Rubino endpoint: Delete an article by id.
        """
        current_user = g.current_user
        if not is_editor_or_admin(current_user):
            return {'message': 'Admin or Editor privilege required.'}, 403

        body = request.get_json(silent=True) or {}
        item_id = str(body.get('id') or request.args.get('id') or '').strip()

        if not item_id:
            return {'message': 'Article id is required for deletion.'}, 400

        articles = load_media_articles()
        orig_len = len(articles)
        articles = [a for a in articles if str(a.get('id')) != item_id]

        if len(articles) == orig_len:
            return {'message': f'Article {item_id} not found.'}, 404

        save_media_articles(articles)
        return jsonify({'message': 'Article deleted successfully', 'articles': articles}), 200

api.add_resource(MediaHubAPI, '/media-hub')
