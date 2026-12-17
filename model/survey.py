import json
from datetime import datetime
from __init__ import app, db

VALID_QUESTION_TYPES = ('dropdown', 'checkbox', 'multiple_choice', 'short_answer')

DEFAULT_SURVEY_TITLE = "Community Interest & Event Planning Survey"

DEFAULT_SURVEY_QUESTIONS = [
    {
        "question_key": "community_connection",
        "label": "How are you connected to the special needs community?",
        "question_type": "dropdown",
        "options": [
            "Individual (Member of the special needs community)",
            "Family member or caregiver",
            "Volunteer or coach",
            "Educator or community supporter",
        ],
        "placeholder": "Select an option...",
        "hint": "",
        "required": True,
    },
    {
        "question_key": "interested_info",
        "label": "Which programs and activities are you most interested in?",
        "question_type": "checkbox",
        "options": [
            "Poway Padres Softball & athletics",
            "Social gatherings, bowling & parties",
            "Independent living & housing",
            "Continuing education, life skills & job opportunities",
            "Caregiver retreats & family support",
            "Volunteer & fundraising events",
        ],
        "placeholder": "",
        "hint": "Select all that apply.",
        "required": True,
    },
    {
        "question_key": "preferred_schedule",
        "label": "Which days and times are you most likely to attend events?",
        "question_type": "checkbox",
        "options": [
            "Weekday mornings",
            "Weekday evenings",
            "Saturday daytime",
            "Sunday daytime",
        ],
        "placeholder": "",
        "hint": "Select all that apply.",
        "required": False,
    },
    {
        "question_key": "difficulties",
        "label": "What makes it harder to attend or participate in events?",
        "question_type": "checkbox",
        "options": [
            "Not knowing what events are happening",
            "Scheduling conflicts",
            "Transportation or location",
            "Program cost",
            "Unclear accessibility details",
            "No barriers",
        ],
        "placeholder": "",
        "hint": "Select all that apply.",
        "required": False,
    },
    {
        "question_key": "involvement_drivers",
        "label": "How would you like to stay connected or get involved?",
        "question_type": "checkbox",
        "options": [
            "Attending community events",
            "Volunteering at programs",
            "Connecting with other families",
            "Receiving event & housing updates",
        ],
        "placeholder": "",
        "hint": "Select all that apply.",
        "required": False,
    },
    {
        "question_key": "improvements_feedback",
        "label": "What new event, activity, or resource would you love to see us offer next? (Optional)",
        "question_type": "short_answer",
        "options": [],
        "placeholder": "e.g., Bowling nights, cooking workshops, summer picnics, caregiver coffee mornings...",
        "hint": "",
        "required": False,
    },
]


class SurveyConfig(db.Model):
    __tablename__ = 'ncsncf_survey_config'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False, default=DEFAULT_SURVEY_TITLE)
    version = db.Column(db.Integer, nullable=False, default=1)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def read(self):
        return {
            "id": self.id,
            "title": self.title,
            "version": self.version,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class SurveyQuestion(db.Model):
    __tablename__ = 'ncsncf_survey_questions'

    id = db.Column(db.Integer, primary_key=True)
    question_key = db.Column(db.String(64), unique=True, nullable=False)
    label = db.Column(db.Text, nullable=False)
    question_type = db.Column(db.String(32), nullable=False, default='short_answer')
    options_json = db.Column(db.Text, nullable=False, default='[]')
    placeholder = db.Column(db.String(255), nullable=True, default='')
    hint = db.Column(db.String(255), nullable=True, default='')
    required = db.Column(db.Boolean, nullable=False, default=False)
    display_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def options(self):
        try:
            parsed = json.loads(self.options_json or '[]')
            return parsed if isinstance(parsed, list) else []
        except (ValueError, TypeError):
            return []

    @options.setter
    def options(self, value):
        if isinstance(value, list):
            cleaned = [str(v).strip() for v in value if str(v).strip()]
        else:
            cleaned = []
        self.options_json = json.dumps(cleaned)

    def read(self):
        return {
            "id": self.id,
            "question_key": self.question_key,
            "label": self.label,
            "question_type": self.question_type,
            "options": self.options,
            "placeholder": self.placeholder or "",
            "hint": self.hint or "",
            "required": bool(self.required),
            "display_order": self.display_order,
            "is_active": bool(self.is_active),
        }


def initSurveySchema():
    """Ensure survey schema tables exist and seed default questions only when empty."""
    with app.app_context():
        db.create_all()
        if SurveyConfig.query.count() == 0:
            db.session.add(SurveyConfig(title=DEFAULT_SURVEY_TITLE, version=1))
        if SurveyQuestion.query.count() == 0:
            for idx, q in enumerate(DEFAULT_SURVEY_QUESTIONS):
                row = SurveyQuestion(
                    question_key=q["question_key"],
                    label=q["label"],
                    question_type=q["question_type"],
                    placeholder=q.get("placeholder", ""),
                    hint=q.get("hint", ""),
                    required=bool(q.get("required", False)),
                    display_order=idx,
                    is_active=True,
                )
                row.options = q.get("options", [])
                db.session.add(row)
        db.session.commit()


def _to_text_set(val):
    if isinstance(val, list):
        return {str(v).strip().lower() for v in val if str(v).strip()}
    if isinstance(val, str) and val.strip():
        return {part.strip().lower() for part in val.split(',') if part.strip()}
    return set()


class NCSNCFSurvey(db.Model):
    __tablename__ = 'ncsncf_surveys'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Metadata & Base Info
    organization = db.Column(db.String(255), nullable=False, default="North County Special Needs Community Foundation")

    # Active Streamlined Survey Fields (Q1 - Q6, preserved for backwards compatibility & analytics)
    community_connection = db.Column(db.String(255), nullable=True)    # Q1: Connection to community
    interested_info = db.Column(db.JSON, nullable=True)                 # Q2: Program & activity interests (List)
    preferred_schedule = db.Column(db.JSON, nullable=True)              # Q3: Best days/times to attend (List)
    difficulties = db.Column(db.JSON, nullable=True)                    # Q4: Barriers to participation (List)
    involvement_drivers = db.Column(db.JSON, nullable=True)             # Q5: Ways to get involved (List)
    improvements_feedback = db.Column(db.Text, nullable=True)           # Q6: Open event/activity ideas (Free Text)

    # Flexible Dynamic Schema Persistence (preserves answers across question edits, type changes & reorders)
    answers_json = db.Column(db.JSON, nullable=True)                    # { question_key: value }
    question_snapshot = db.Column(db.JSON, nullable=True)               # [{ question_key, label, question_type, value }]
    survey_version = db.Column(db.Integer, nullable=True, default=1)

    # Legacy Columns (Kept nullable for backwards compatibility with existing rows)
    discovery_source = db.Column(db.String(255), nullable=True)
    visit_frequency = db.Column(db.String(255), nullable=True)
    main_reason = db.Column(db.String(255), nullable=True)
    location = db.Column(db.String(255), nullable=True)
    find_methods = db.Column(db.JSON, nullable=True)
    important_info = db.Column(db.JSON, nullable=True)
    cost_info = db.Column(db.JSON, nullable=True)
    useful_features = db.Column(db.JSON, nullable=True)
    browsing_preference = db.Column(db.String(255), nullable=True)
    design_importance = db.Column(db.String(255), nullable=True)
    ease_of_use = db.Column(db.String(255), nullable=True)
    accessibility_features = db.Column(db.JSON, nullable=True)
    learning_pref = db.Column(db.JSON, nullable=True)

    def __init__(self, user_id=None, **kwargs):
        self.user_id = user_id
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)

    def get_normalized_answers(self):
        """Return an ordered list of {question_key, label, question_type, value} for both new and legacy rows."""
        if isinstance(self.question_snapshot, list) and len(self.question_snapshot) > 0:
            return self.question_snapshot

        schedule = self.preferred_schedule if self.preferred_schedule is not None else (self.find_methods or [])
        fallback_map = {
            "community_connection": self.community_connection or "",
            "interested_info": self.interested_info or [],
            "preferred_schedule": schedule,
            "difficulties": self.difficulties or [],
            "involvement_drivers": self.involvement_drivers or [],
            "improvements_feedback": self.improvements_feedback or "",
        }
        stored = self.answers_json if isinstance(self.answers_json, dict) else {}
        combined = {**fallback_map, **stored}

        label_lookup = {q["question_key"]: (q["label"], q["question_type"]) for q in DEFAULT_SURVEY_QUESTIONS}
        items = []
        seen = set()
        for q in DEFAULT_SURVEY_QUESTIONS:
            key = q["question_key"]
            seen.add(key)
            items.append({
                "question_key": key,
                "label": q["label"],
                "question_type": q["question_type"],
                "value": combined.get(key, [] if q["question_type"] == "checkbox" else ""),
            })
        for key, val in combined.items():
            if key in seen:
                continue
            lbl, qtype = label_lookup.get(key, (key.replace('_', ' ').title(), 'short_answer'))
            items.append({
                "question_key": key,
                "label": lbl,
                "question_type": qtype,
                "value": val,
            })
        return items

    def read(self):
        schedule = self.preferred_schedule if self.preferred_schedule is not None else (self.find_methods or [])
        return {
            "id": self.id,
            "user_id": self.user_id,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "organization": self.organization,
            "survey_version": self.survey_version or 1,
            "community_connection": self.community_connection,
            "interested_info": self.interested_info or [],
            "preferred_schedule": schedule,
            "difficulties": self.difficulties or [],
            "involvement_drivers": self.involvement_drivers or [],
            "improvements_feedback": self.improvements_feedback or "",
            "answers_json": self.answers_json or {},
            "answers": self.get_normalized_answers(),
            # Legacy keys preserved for existing table views
            "discovery_source": self.discovery_source,
            "visit_frequency": self.visit_frequency,
            "main_reason": self.main_reason,
            "location": self.location,
            "find_methods": self.find_methods or [],
            "important_info": self.important_info or [],
            "cost_info": self.cost_info or [],
            "useful_features": self.useful_features or [],
            "browsing_preference": self.browsing_preference,
            "design_importance": self.design_importance,
            "ease_of_use": self.ease_of_use,
            "accessibility_features": self.accessibility_features or [],
            "learning_pref": self.learning_pref or [],
        }

    def to_ml_features(self):
        """Returns one-hot encoded binary features (1/0) for ML event recommendation & attendance correlation."""
        answers = self.answers_json if isinstance(self.answers_json, dict) else {}
        interests_raw = answers.get("interested_info", self.interested_info)
        schedule_raw = answers.get(
            "preferred_schedule",
            self.preferred_schedule if self.preferred_schedule is not None else self.find_methods,
        )
        barriers_raw = answers.get("difficulties", self.difficulties)
        conn_raw = answers.get("community_connection", self.community_connection)

        interests = _to_text_set(interests_raw)
        schedule = _to_text_set(schedule_raw)
        barriers = _to_text_set(barriers_raw)
        conn = (", ".join(conn_raw) if isinstance(conn_raw, list) else str(conn_raw or "")).lower()

        def has_keyword(pool, *keywords):
            return int(any(any(k in entry for k in keywords) for entry in pool))

        return {
            "user_id": self.user_id,
            # Connection segments
            "is_individual": int("individual" in conn),
            "is_family_caregiver": int("family" in conn or "caregiver" in conn),
            "is_volunteer": int("volunteer" in conn),
            # Activity interest features (resilient to minor label edits or type changes)
            "interest_softball_athletics": has_keyword(interests, "softball", "athletic", "padres"),
            "interest_social_gatherings": has_keyword(interests, "social", "bowling", "parties"),
            "interest_housing": has_keyword(interests, "housing", "independent living"),
            "interest_life_skills": has_keyword(interests, "life skills", "education", "vocational", "job"),
            "interest_caregiver_retreats": has_keyword(interests, "caregiver", "retreat"),
            "interest_volunteer_fundraising": has_keyword(interests, "volunteer", "fundraising"),
            # Schedule availability features
            "avail_weekday_mornings": has_keyword(schedule, "weekday morning"),
            "avail_weekday_evenings": has_keyword(schedule, "weekday evening"),
            "avail_saturday_daytime": has_keyword(schedule, "saturday"),
            "avail_sunday_daytime": has_keyword(schedule, "sunday"),
            # Barrier flags
            "barrier_transportation": has_keyword(barriers, "transportation", "location"),
            "barrier_cost": has_keyword(barriers, "cost"),
            "barrier_scheduling": has_keyword(barriers, "scheduling"),
        }

    def create(self):
        db.session.add(self)
        db.session.commit()
        return self
