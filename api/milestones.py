from flask import Blueprint, request, jsonify
from api.authorize import token_required
from model.milestones import Milestones

milestones_api = Blueprint('milestones_api', __name__, url_prefix='/api/milestones')


@milestones_api.route('', methods=['GET'])
@milestones_api.route('/', methods=['GET'])
def get_milestones():
    milestones = Milestones.query.order_by(Milestones.display_order.asc(), Milestones.id.asc()).all()
    return jsonify([m.read() for m in milestones]), 200


@milestones_api.route('/<int:milestone_id>', methods=['GET'])
def get_milestone(milestone_id):
    milestone = Milestones.query.get_or_404(milestone_id)
    return jsonify(milestone.read()), 200


@milestones_api.route('', methods=['POST'])
@milestones_api.route('/', methods=['POST'])
@token_required(roles=['Admin', 'Teacher'])
def create_milestone():
    data = request.get_json() or {}
    img_url = (data.get('image_url') or '').strip()
    if not img_url:
        img_url = None

    milestone = Milestones(
        year=data.get('year', ''),
        title=data.get('title', ''),
        description=data.get('description', ''),
        image_url=img_url,
        display_order=int(data.get('display_order', 0))
    )

    created = milestone.create()
    if not created:
        return jsonify({"error": "Failed to create milestone"}), 500

    return jsonify({"message": "Milestone created successfully", "data": created.read()}), 201


@milestones_api.route('/<int:milestone_id>', methods=['PUT'])
@token_required(roles=['Admin', 'Teacher'])
def update_milestone(milestone_id):
    milestone = Milestones.query.get_or_404(milestone_id)
    data = request.get_json() or {}
    updated = milestone.update(data)
    return jsonify({"message": "Milestone updated successfully", "data": updated.read()}), 200


@milestones_api.route('/<int:milestone_id>', methods=['DELETE'])
@token_required(roles=['Admin', 'Teacher'])
def delete_milestone(milestone_id):
    milestone = Milestones.query.get_or_404(milestone_id)
    milestone.delete()
    return jsonify({"message": "Milestone deleted successfully"}), 200
