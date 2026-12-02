from __init__ import db
from sqlalchemy.ext.mutable import MutableDict

class PageContent(db.Model):
    __tablename__ = 'page_content'

    id = db.Column(db.Integer, primary_key=True)
    page_key = db.Column(db.String(50), unique=True, nullable=False)  # e.g., 'home'
    sections = db.Column(MutableDict.as_mutable(db.JSON), nullable=False, default=dict)

    def __init__(self, page_key, sections=None):
        self.page_key = page_key
        self.sections = sections or {}

    def read(self):
        return {
            "id": self.id,
            "page_key": self.page_key,
            **(self.sections or {})
        }

    def update(self, data):
        if self.sections is None:
            self.sections = {}
        for key, value in data.items():
            if key not in ("id", "page_key"):
                self.sections[key] = value
        db.session.commit()
        return self


def initPageContent():
    """Optional seed helper for custom generate_data CLI"""
    if not PageContent.query.filter_by(page_key='home').first():
        default_home = PageContent(
            page_key='home',
            sections={
                "hero_title": "Bringing People Together",
                "org_subtitle": "North County Special Needs Community Foundation",
                "hero_desc": (
                    "Empowering adults with developmental disabilities in Poway and "
                    "surrounding communities through heartfelt human connection, "
                    "social inclusion, lifelong education, and independent housing opportunities."
                )
            }
        )
        db.session.add(default_home)
        db.session.commit()