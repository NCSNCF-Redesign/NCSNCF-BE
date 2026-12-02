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