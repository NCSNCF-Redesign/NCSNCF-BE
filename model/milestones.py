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
    """Ensure the milestones table exists and seed verified NCSNCF history if empty."""
    with app.app_context():
        db.create_all()
        if Milestones.query.count() == 0:
            seeds = [
                Milestones(
                    year="1998",
                    title="Poway Padres Special Olympics Softball Begins",
                    description=(
                        "Tony Rubino answered a local newspaper article looking for a coach for a "
                        "new special needs softball team started by Nancy and Doug Greenwold for "
                        "their son David. Alongside neighbors like Gene Maienschein and Ron Hernandez, "
                        "the Poway Padres grew into a multi-division community family."
                    ),
                    image_url="/images/gallery/poway-padres-gold-medal.jpg",
                    display_order=1,
                ),
                Milestones(
                    year="2011",
                    title="NCSNCF Established as a 501(c)(3) Nonprofit",
                    description=(
                        "Volunteers, parents, and Poway civic leaders formally established the "
                        "North County Special Needs Community Foundation (EIN # 45-3974276) to "
                        "advocate for adult continuing education, employment, caregiver getaways, "
                        "social programs, and independent housing."
                    ),
                    image_url="/images/gallery/group-photo.jpg",
                    display_order=2,
                ),
                Milestones(
                    year="2015",
                    title="Hosting Ecuador's Special Olympics Soccer Team",
                    description=(
                        "Before the 2015 Special Olympics World Games in Los Angeles, Poway "
                        "community members and city leaders hosted Ecuador's Special Olympics "
                        "soccer team for two days—highlighted by a community BBQ at Lake Poway "
                        "and a farewell gathering at Poway City Hall."
                    ),
                    image_url="/images/gallery/community-fundrasing-event.jpg",
                    display_order=3,
                ),
                Milestones(
                    year="2020",
                    title="Villa de Vida Poway Opens on Oak Knoll Road",
                    description=(
                        "Following years of local advocacy by parents, civic leaders, and NCSNCF, "
                        "Villa de Vida Poway opened 54 affordable independent living apartment "
                        "homes at Oak Knoll Road and Pomerado Road for adults with intellectual "
                        "and developmental disabilities."
                    ),
                    image_url="/images/NCSNCF.jpg",
                    display_order=4,
                ),
                Milestones(
                    year="2021",
                    title="Playing with Heart Documentary Premiere",
                    description=(
                        "On July 23, 2021, 300 community members gathered at Maranatha Chapel in "
                        "4S Ranch for the premiere of Playing with Heart—the foundation-produced "
                        "documentary with Riot House Films chronicling the Poway Padres' 2019 "
                        "Special Olympics championship season."
                    ),
                    image_url="/images/gallery/5df5d6_1200fb9059344939abe7a788312e6120~mv2.jpg",
                    display_order=5,
                ),
                Milestones(
                    year="2023",
                    title="60-Unit Monte Vista Affordable Housing Approved",
                    description=(
                        "Poway City Council unanimously approved Wakeland Housing's 60-unit "
                        "affordable housing complex on Monte Vista Road across from Palomar "
                        "Medical Center Poway, dedicating 15 units to adults with developmental "
                        "disabilities and 44 units to military veterans and their families."
                    ),
                    image_url="/images/gallery/bowling-party-1.jpg",
                    display_order=6,
                ),
            ]
            for item in seeds:
                db.session.add(item)
            db.session.commit()
