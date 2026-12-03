from datetime import date, timedelta
from flask import Blueprint, request, jsonify, g
from flask_restful import Api, Resource
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.cluster import KMeans
from __init__ import db
from api.authorize import token_required
from model.survey import NCSNCFSurvey
from model.user import User
from model.calendar import Event

survey_api = Blueprint('survey_api', __name__)
api = Api(survey_api)

EVENT_TEMPLATES = [
    {
        "feature": "interest_softball_athletics",
        "title": "Poway Padres Saturday Softball & Skills Clinic",
        "category": "Sports & Athletics",
        "suggested_time": "Saturday daytime",
        "location": "Poway Community Park — Field 1",
        "format": "In-person",
        "cost_rsvp": "Free — Online RSVP required",
        "description": (
            "Join the Poway Padres for an inclusive adaptive softball game and skills clinic! "
            "All skill levels are welcome, with peer buddies and coaches on-site to assist with batting, "
            "fielding, and base running. Bring water, sunscreen, and athletic shoes."
        ),
        "reason": "High community interest in Poway Padres Softball & inclusive athletics."
    },
    {
        "feature": "interest_social_gatherings",
        "title": "North County Bowling & Social Mixer",
        "category": "Social & Community",
        "suggested_time": "Saturday daytime",
        "location": "Poway Fun Bowl (12941 Poway Rd)",
        "format": "In-person",
        "cost_rsvp": "Free for participants (shoes included)",
        "description": (
            "Connect with friends, families, and volunteers for a relaxed afternoon of bowling, music, "
            "and refreshments. Bumper lanes and lightweight ramps are available for all bowlers. "
            "Caregivers and family members are encouraged to attend and socialize."
        ),
        "reason": "Strong demand for low-barrier social gatherings, bowling, and parties."
    },
    {
        "feature": "interest_housing",
        "title": "Independent Living & Supported Housing Workshop",
        "category": "Education & Resources",
        "suggested_time": "Weekday evenings",
        "location": "Poway Library Community Room & Zoom",
        "format": "Hybrid (In-person & Zoom)",
        "cost_rsvp": "Free — RSVP for Zoom link or seating",
        "description": (
            "An informational workshop for adults with developmental disabilities and their families "
            "covering supported living services, Regional Center housing pathways, roommate matching, "
            "and budgeting for independent living in North County."
        ),
        "reason": "Families and individuals requested independent living and housing guidance."
    },
    {
        "feature": "interest_life_skills",
        "title": "Post-Secondary Life Skills & Culinary Workshop",
        "category": "Life Skills",
        "suggested_time": "Saturday daytime",
        "location": "NCSNCF Community Kitchen — Poway",
        "format": "In-person",
        "cost_rsvp": "Free — All ingredients provided",
        "description": (
            "Hands-on life skills session focused on meal planning, kitchen safety, grocery budgeting, "
            "and preparing a healthy lunch together. Participants leave with recipe cards and practical "
            "daily living checklists."
        ),
        "reason": "High interest in practical life skills and post-secondary training."
    },
    {
        "feature": "interest_caregiver_retreats",
        "title": "Caregiver Connection Coffee & Respite Planning",
        "category": "Family Support",
        "suggested_time": "Weekday mornings",
        "location": "Old Poway Park Pavilion",
        "format": "In-person",
        "cost_rsvp": "Free — Coffee & pastries provided",
        "description": (
            "A supportive morning gathering for parents, siblings, and caregivers to share resources, "
            "discuss respite care options, and help shape upcoming family wellness retreats in North County."
        ),
        "reason": "Caregivers indicated strong interest in respite retreats and peer support."
    },
    {
        "feature": "interest_volunteer_fundraising",
        "title": "Community Volunteer Orientation & Fundraiser Kickoff",
        "category": "Volunteer & Fundraising",
        "suggested_time": "Sunday daytime",
        "location": "NCSNCF Center — Poway",
        "format": "Hybrid (In-person & Zoom)",
        "cost_rsvp": "Free — Volunteer sign-up",
        "description": (
            "Meet the NCSNCF leadership team, learn how to support upcoming softball games, social mixers, "
            "and community fundraisers, and sign up for flexible volunteer roles."
        ),
        "reason": "Respondents want clearer ways to volunteer and support local programs."
    }
]

SCHEDULE_KEYS = [
    ("avail_weekday_mornings", "Weekday mornings"),
    ("avail_weekday_evenings", "Weekday evenings"),
    ("avail_saturday_daytime", "Saturday daytime"),
    ("avail_sunday_daytime", "Sunday daytime"),
]

SLOT_DEFAULTS = {
    "Weekday mornings": {"weekday": 2, "start_time": "09:30", "end_time": "11:30"},   # Next Wednesday
    "Weekday evenings": {"weekday": 3, "start_time": "18:00", "end_time": "19:30"},   # Next Thursday
    "Saturday daytime": {"weekday": 5, "start_time": "10:00", "end_time": "12:00"},   # Next Saturday
    "Sunday daytime":   {"weekday": 6, "start_time": "13:00", "end_time": "15:00"},   # Next Sunday
}


def next_date_for_slot(slot_label):
    cfg = SLOT_DEFAULTS.get(slot_label, SLOT_DEFAULTS["Saturday daytime"])
    today = date.today() + timedelta(days=1)
    days_ahead = (cfg["weekday"] - today.weekday()) % 7
    target_date = today + timedelta(days=days_ahead)
    return target_date.isoformat(), cfg["start_time"], cfg["end_time"]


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
            if hasattr(survey, 'preferred_schedule'):
                survey.preferred_schedule = preferred_schedule
            survey.find_methods = preferred_schedule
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

        survey = NCSNCFSurvey.query.filter_by(user_id=current_user.id).first()
        if not survey:
            return {"message": "No survey found for current user"}, 404

        data = survey.read()
        data['preferred_schedule'] = getattr(survey, 'preferred_schedule', None) or data.get('find_methods', [])
        return jsonify(data)


class NCSNCFEventRecommendationAPI(Resource):
    def get(self):
        surveys = NCSNCFSurvey.query.all()
        if not surveys:
            fallback = []
            for tmpl in EVENT_TEMPLATES[:3]:
                sug_date, sug_start, sug_end = next_date_for_slot(tmpl["suggested_time"])
                fallback.append({
                    "title": tmpl["title"],
                    "category": tmpl["category"],
                    "recommended_slot": tmpl["suggested_time"],
                    "suggested_date": sug_date,
                    "suggested_start_time": sug_start,
                    "suggested_end_time": sug_end,
                    "location": tmpl["location"],
                    "format": tmpl["format"],
                    "cost_rsvp": tmpl["cost_rsvp"],
                    "description": tmpl["description"],
                    "match_score": 0.0,
                    "interest_percentage": 0,
                    "reason": tmpl["reason"]
                })
            return jsonify({
                "total_responses": 0,
                "best_time_slot": "Saturday daytime",
                "schedule_breakdown": {},
                "clusters": [],
                "suggested_new_events": fallback,
                "matched_calendar_events": []
            })

        feature_rows = [s.to_ml_features() for s in surveys]
        feature_keys = [
            "interest_softball_athletics",
            "interest_social_gatherings",
            "interest_housing",
            "interest_life_skills",
            "interest_caregiver_retreats",
            "interest_volunteer_fundraising",
            "avail_weekday_mornings",
            "avail_weekday_evenings",
            "avail_saturday_daytime",
            "avail_sunday_daytime",
        ]

        X = np.array([[row[k] for k in feature_keys] for row in feature_rows], dtype=float)
        demand_vector = X.mean(axis=0).reshape(1, -1)

        schedule_scores = {
            label: float(np.mean([r[key] for r in feature_rows]))
            for key, label in SCHEDULE_KEYS
        }
        best_time_slot = max(schedule_scores, key=schedule_scores.get)

        # Check respondent barriers to enrich event format & description
        transport_barrier_pct = np.mean([r.get("barrier_transportation", 0) for r in feature_rows])
        cost_barrier_pct = np.mean([r.get("barrier_cost", 0) for r in feature_rows])

        clusters_summary = []
        if len(X) >= 3:
            k = min(3, len(X))
            kmeans = KMeans(n_clusters=k, n_init=10, random_state=42)
            labels = kmeans.fit_predict(X)
            for cluster_id in range(k):
                members = X[labels == cluster_id]
                if len(members) == 0:
                    continue
                centroid = members.mean(axis=0)
                top_idx = int(np.argmax(centroid[:6]))
                clusters_summary.append({
                    "cluster_id": cluster_id + 1,
                    "member_count": int(len(members)),
                    "primary_focus": EVENT_TEMPLATES[top_idx]["category"],
                    "recommended_activity": EVENT_TEMPLATES[top_idx]["title"]
                })

        ranked_suggestions = []
        for idx, tmpl in enumerate(EVENT_TEMPLATES):
            tmpl_vec = np.zeros((1, len(feature_keys)))
            tmpl_vec[0, idx] = 1.0
            sched_idx = next(
                (i + 6 for i, (_, lbl) in enumerate(SCHEDULE_KEYS) if lbl == tmpl["suggested_time"]),
                None
            )
            if sched_idx is not None:
                tmpl_vec[0, sched_idx] = 0.7

            sim_score = float(cosine_similarity(demand_vector, tmpl_vec)[0][0])
            interest_pct = round(float(demand_vector[0, idx]) * 100)
            chosen_slot = best_time_slot if interest_pct > 0 else tmpl["suggested_time"]
            sug_date, sug_start, sug_end = next_date_for_slot(chosen_slot)

            # Adapt format/notes if survey respondents flagged transportation or cost barriers
            event_format = tmpl["format"]
            description = tmpl["description"]
            if transport_barrier_pct >= 0.3 and event_format == "In-person":
                description += " Carpool coordination and ADA transit info available upon RSVP."
            if cost_barrier_pct >= 0.3:
                description += " Sponsored at no cost to participants."

            ranked_suggestions.append({
                "title": tmpl["title"],
                "category": tmpl["category"],
                "recommended_slot": chosen_slot,
                "suggested_date": sug_date,
                "suggested_start_time": sug_start,
                "suggested_end_time": sug_end,
                "location": tmpl["location"],
                "format": event_format,
                "cost_rsvp": tmpl["cost_rsvp"],
                "description": description,
                "match_score": round(sim_score * 100, 1),
                "interest_percentage": interest_pct,
                "reason": tmpl["reason"]
            })

        ranked_suggestions.sort(key=lambda x: x["match_score"], reverse=True)

        upcoming_events = Event.query.order_by(Event.date.asc()).limit(10).all()
        matched_events = []
        for ev in upcoming_events:
            cat_lower = (ev.category or "").lower()
            ev_vec = np.zeros((1, len(feature_keys)))
            if "sport" in cat_lower or "athletic" in cat_lower or "softball" in cat_lower:
                ev_vec[0, 0] = 1.0
            elif "social" in cat_lower or "party" in cat_lower:
                ev_vec[0, 1] = 1.0
            elif "housing" in cat_lower:
                ev_vec[0, 2] = 1.0
            elif "skill" in cat_lower or "education" in cat_lower:
                ev_vec[0, 3] = 1.0
            elif "family" in cat_lower or "retreat" in cat_lower:
                ev_vec[0, 4] = 1.0
            else:
                ev_vec[0, 5] = 1.0

            score = float(cosine_similarity(demand_vector, ev_vec)[0][0])
            matched_events.append({
                "id": ev.id,
                "title": ev.title,
                "date": ev.date,
                "time": ev.time,
                "category": ev.category,
                "match_score": round(score * 100, 1)
            })

        matched_events.sort(key=lambda x: x["match_score"], reverse=True)

        return jsonify({
            "total_responses": len(surveys),
            "best_time_slot": best_time_slot,
            "schedule_breakdown": {k: round(v * 100) for k, v in schedule_scores.items()},
            "clusters": clusters_summary,
            "suggested_new_events": ranked_suggestions[:3],
            "matched_calendar_events": matched_events[:4]
        })


api.add_resource(NCSNCFSurveyAPI, '/api/profile/ncsncf')
api.add_resource(NCSNCFEventRecommendationAPI, '/api/survey/ml-recommendations')