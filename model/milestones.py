from sqlalchemy.exc import IntegrityError
from __init__ import app, db

class Milestones(db.Model):
    __tablename__ = 'milestones'

    id = db.Column(db.Integer, primary_key=True)
    year = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    image_url = db.Column(db.String(500), nullable=True)
    display_order = db.Column(db.Integer, default=0)

    def __init__(self, year, title, description, image_url=None, display_order=0):
        self.year = year
        self.title = title
        self.description = description
        self.image_url = image_url
        self.display_order = display_order

    def create(self):
        try:
            db.session.add(self)
            db.session.commit()
            return self
        except IntegrityError:
            db.session.rollback()
            return None

    def read(self):
        return {
            "id": self.id,
            "year": self.year,
            "title": self.title,
            "description": self.description,
            "image_url": self.image_url,
            "display_order": self.display_order
        }

    def update(self, data):
        if 'year' in data:
            self.year = data['year']
        if 'title' in data:
            self.title = data['title']
        if 'description' in data:
            self.description = data['description']
        if 'image_url' in data:
            img_url = (data['image_url'] or '').strip()
            self.image_url = img_url if img_url else None
        if 'display_order' in data and data['display_order'] is not None:
            self.display_order = int(data['display_order'])
        db.session.commit()
        return self

    def delete(self):
        db.session.delete(self)
        db.session.commit()


def initMilestones():
    """Ensure the milestones table exists (and optionally seed data if empty)."""
    with app.app_context():
        db.create_all()
