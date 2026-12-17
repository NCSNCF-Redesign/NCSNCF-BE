import json
from __init__ import db

class PageContent(db.Model):
    __tablename__ = 'page_content'

    id = db.Column(db.Integer, primary_key=True)
    page_key = db.Column(db.String(50), unique=True, nullable=False)  # e.g., 'home', 'about'
    sections_json = db.Column(db.Text, nullable=False, default='{}')

    def __init__(self, page_key, sections=None):
        self.page_key = page_key
        self.sections_json = json.dumps(sections or {})

    @property
    def sections(self):
        try:
            return json.loads(self.sections_json or '{}')
        except (ValueError, TypeError):
            return {}

    @sections.setter
    def sections(self, value):
        self.sections_json = json.dumps(value or {})

    def read(self):
        return {
            "id": self.id,
            "page_key": self.page_key,
            **self.sections
        }

    def update(self, data):
        current = self.sections
        for key, value in data.items():
            if key not in ("id", "page_key"):
                current[key] = value
        self.sections = current
        db.session.commit()
        return self

def initPageContent():
    if not PageContent.query.filter_by(page_key='home').first():
        default_home = PageContent(
            page_key='home',
            sections={
                "hero_title": "Bringing People Together",
                "org_subtitle": "North County Special Needs Community Foundation",
                "hero_desc": (
                    "For more than 25 years in Poway and North County San Diego, we have been "
                    "bringing people and families together—making real friendships, building "
                    "lasting community connections, and opening doors to adult education and "
                    "independent housing for adults with developmental disabilities."
                )
            }
        )
        db.session.add(default_home)
        db.session.commit()