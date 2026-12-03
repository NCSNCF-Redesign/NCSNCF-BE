from datetime import datetime
from __init__ import db

class NCSNCFSurvey(db.Model):
    __tablename__ = 'ncsncf_surveys'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Metadata & Base Info
    organization = db.Column(db.String(255), nullable=False, default="North County Special Needs Community Foundation")
    
    # Active Streamlined Survey Fields (Q1 - Q6)
    community_connection = db.Column(db.String(255), nullable=True)    # Q1: Connection to community
    interested_info = db.Column(db.JSON, nullable=True)                 # Q2: Program & activity interests (List)
    preferred_schedule = db.Column(db.JSON, nullable=True)              # Q3: Best days/times to attend (List)
    difficulties = db.Column(db.JSON, nullable=True)                    # Q4: Barriers to participation (List)
    involvement_drivers = db.Column(db.JSON, nullable=True)             # Q5: Ways to get involved (List)
    improvements_feedback = db.Column(db.Text, nullable=True)          # Q6: Open event/activity ideas (Free Text)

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

    def read(self):
        schedule = self.preferred_schedule if self.preferred_schedule is not None else (self.find_methods or [])
        return {
            "id": self.id,
            "user_id": self.user_id,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "organization": self.organization,
            "community_connection": self.community_connection,
            "interested_info": self.interested_info or [],
            "preferred_schedule": schedule,
            "difficulties": self.difficulties or [],
            "involvement_drivers": self.involvement_drivers or [],
            "improvements_feedback": self.improvements_feedback or "",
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
            "learning_pref": self.learning_pref or []
        }

    def to_ml_features(self):
        """Returns one-hot encoded binary features (1/0) for ML event recommendation & attendance correlation."""
        interests = set(self.interested_info or [])
        schedule = set(self.preferred_schedule if self.preferred_schedule is not None else (self.find_methods or []))
        barriers = set(self.difficulties or [])
        conn = (self.community_connection or "").lower()

        return {
            "user_id": self.user_id,
            # Connection segments
            "is_individual": int("individual" in conn),
            "is_family_caregiver": int("family" in conn or "caregiver" in conn),
            "is_volunteer": int("volunteer" in conn),
            # Activity interest features
            "interest_softball_athletics": int("Poway Padres Softball & athletics" in interests),
            "interest_social_gatherings": int("Social gatherings, bowling & parties" in interests),
            "interest_housing": int("Independent living and housing resources" in interests),
            "interest_life_skills": int("Post-secondary life skills & education" in interests),
            "interest_caregiver_retreats": int("Caregiver retreats & family support" in interests),
            "interest_volunteer_fundraising": int("Volunteer & fundraising events" in interests),
            # Schedule availability features
            "avail_weekday_mornings": int("Weekday mornings" in schedule),
            "avail_weekday_evenings": int("Weekday evenings" in schedule),
            "avail_saturday_daytime": int("Saturday daytime" in schedule),
            "avail_sunday_daytime": int("Sunday daytime" in schedule),
            # Barrier flags
            "barrier_transportation": int("Transportation or location" in barriers),
            "barrier_cost": int("Cost" in barriers),
            "barrier_scheduling": int("Scheduling conflicts" in barriers),
        }

    def create(self):
        db.session.add(self)
        db.session.commit()
        return self