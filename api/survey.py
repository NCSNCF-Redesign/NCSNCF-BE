from flask import Blueprint, request, jsonify, g
from flask_restful import Api, Resource
from __init__ import db
from api.authorize import token_required
from model.survey import NCSNCFSurvey
from model.user import User

survey_api = Blueprint('survey_api', __name__)
api = Api(survey_api)

class NCSNCFSurveyAPI(Resource):
    @token_required()
    def post(self):
        current_user = g.current_user
        if not current_user:
            return {"message": "User authentication required"}, 401

        body = request.get_json()
        if not body:
            return {"message": "No input data provided"}, 400

        if not body.get('community_connection'):
            return {"message": "Missing required field: community_connection"}, 400

        interested_info = body.get('interested_info', [])
        if not interested_info:
            return {"message": "Please select at least one program or activity interest"}, 400

        preferred_schedule = body.get('preferred_schedule', [])
        difficulties = body.get('difficulties', [])
        involvement_drivers = body.get('involvement_drivers', [])
        improvements_feedback = body.get('improvements_feedback', '')

        user_id = current_user.id
        survey = NCSNCFSurvey.query.filter_by(user_id=user_id).first()

        if survey:
            survey.organization = body.get('organization', survey.organization)
            survey.community_connection = body.get('community_connection')
            survey.interested_info = interested_info
            survey.difficulties = difficulties
            survey.involvement_drivers = involvement_drivers
            survey.improvements_feedback = improvements_feedback
            # Store preferred_schedule in preferred_schedule if column exists, and mirror in find_methods for compatibility
            if hasattr(survey, 'preferred_schedule'):
                survey.preferred_schedule = preferred_schedule
            survey.find_methods = preferred_schedule
            # Keep safe defaults on legacy columns
            survey.discovery_source = body.get('discovery_source') or survey.discovery_source or 'Direct'
            survey.visit_frequency = body.get('visit_frequency') or survey.visit_frequency or 'N/A'
            survey.main_reason = body.get('main_reason') or survey.main_reason or 'Programs and activities'
        else:
            survey_kwargs = dict(
                user_id=user_id,
                organization=body.get('organization', 'North County Special Needs Community Foundation'),
                discovery_source=body.get('discovery_source', 'Direct'),
                visit_frequency=body.get('visit_frequency', 'N/A'),
                interested_info=interested_info,
                community_connection=body.get('community_connection'),
                main_reason=body.get('main_reason', 'Programs and activities'),
                location=body.get('location', 'Unspecified'),
                find_methods=preferred_schedule,
                important_info=[],
                cost_info=[],
                difficulties=difficulties,
                improvements_feedback=improvements_feedback,
                useful_features=[],
                browsing_preference='Unspecified',
                design_importance='Unspecified',
                ease_of_use='Unspecified',
                accessibility_features=[],
                learning_pref=[],
                involvement_drivers=involvement_drivers
            )
            if hasattr(NCSNCFSurvey, 'preferred_schedule'):
                survey_kwargs['preferred_schedule'] = preferred_schedule

            survey = NCSNCFSurvey(**survey_kwargs)

        try:
            db.session.add(survey)
            db.session.commit()
            result = survey.read()
            result['preferred_schedule'] = preferred_schedule
            return jsonify(result)
        except Exception as e:
            db.session.rollback()
            return {"message": f"Database error: {str(e)}"}, 500

    @token_required()
    def get(self):
        current_user = g.current_user
        if not current_user:
            return {"message": "User authentication required"}, 401

        # Staff/Admins get all survey submissions formatted for u2table
        if current_user.is_admin() or current_user.is_teacher():
            surveys = NCSNCFSurvey.query.all()
            results = []
            for s in surveys:
                data = s.read()
                data['preferred_schedule'] = getattr(s, 'preferred_schedule', None) or data.get('find_methods', [])
                if s.user_id:
                    user = User.query.get(s.user_id)
                    data['uid'] = user.uid if user else None
                else:
                    data['uid'] = None
                results.append(data)
            return jsonify({"results": results})

        # Regular user fetches only their own survey
        survey = NCSNCFSurvey.query.filter_by(user_id=current_user.id).first()
        if not survey:
            return {"message": "No survey found for current user"}, 404

        data = survey.read()
        data['preferred_schedule'] = getattr(survey, 'preferred_schedule', None) or data.get('find_methods', [])
        return jsonify(data)

api.add_resource(NCSNCFSurveyAPI, '/api/profile/ncsncf')