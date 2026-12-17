from flask import Blueprint, request, jsonify
from __init__ import db
from api.authorize import token_required
from model.page_content import PageContent

page_content_api = Blueprint('page_content_api', __name__, url_prefix='/api/page-content')


@page_content_api.route('/<page_key>', methods=['GET'])
def get_page_content(page_key):
    content = PageContent.query.filter_by(page_key=page_key).first()
    if not content:
        if page_key == 'home':
            return jsonify({
                "page_key": "home",
                "hero_title": "Bringing People Together",
                "org_subtitle": "North County Special Needs Community Foundation",
                "hero_desc": (
                    "For more than 25 years in Poway and North County San Diego, we have been "
                    "bringing people and families together—making real friendships, building "
                    "lasting community connections, and opening doors to adult education and "
                    "independent housing for adults with developmental disabilities."
                )
            }), 200
        return jsonify({"page_key": page_key}), 200

    return jsonify(content.read()), 200


@page_content_api.route('/<page_key>', methods=['POST', 'PUT'])
@token_required(roles=['Admin', 'Teacher'])
def save_page_content(page_key):
    data = request.get_json() or {}
    content = PageContent.query.filter_by(page_key=page_key).first()

    if not content:
        content = PageContent(page_key=page_key, sections={})
        db.session.add(content)

    content.update(data)
    return jsonify({"message": "Content saved successfully", "data": content.read()}), 200
