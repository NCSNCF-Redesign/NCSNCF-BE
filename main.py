# imports from flask
from urllib.parse import urljoin, urlparse
from flask import abort, redirect, render_template, request, send_from_directory, url_for, jsonify, current_app, g # import render_template from "public" flask libraries
from flask_login import current_user, login_user, logout_user
from flask.cli import AppGroup
from flask_login import current_user, login_required
from flask import current_app
from dotenv import load_dotenv
from sqlalchemy import inspect, text

# import "objects" from "this" project
from __init__ import app, db, login_manager  # Key Flask objects 
from model.persona import Persona, initPersonas, initPersonaUsers
from model.presence_schedule import seed_schedules
# API endpoints
from api.user import user_api 
from api.python_exec_api import python_exec_api
from api.javascript_exec_api import javascript_exec_api
from api.section import section_api
from api.persona_api import persona_api
from api.skill_snapshot_api import skill_passport_api
from api.pfp import pfp_api
from api.analytics import analytics_api
from api.student import student_api
from api.groq_api import groq_api
from api.gemini_api import gemini_api
from api.ainpc_api import ainpc_api
from api.microblog_api import microblog_api
from api.classroom_api import classroom_api
from api.data_export_import_api import data_export_import_api
from api.leaderboard import dynamic_api, events_api
from hacks.joke import joke_api  # Import the joke API blueprint
from api.post import post_api  # Import the social media post API
from api.congrats_api import congrats_api  # Import the congrats API
from api.profile_game import profile_game_api  # CS Pathway Game profile persistence
from api.snapshot_proxy import snapshot_proxy
from api.rfid_api import rfid_api
from api.presence_api import presence_api
#from api.announcement import announcement_api ##temporary revert
from api.calendar import calendar_api
from api.event_registration import event_registration_api
from api.resources import resources_api
from api.media_hub import media_hub_api
from api.survey import survey_api # Import your survey blueprint
from api.media import media_api
from api.milestones import milestones_api
from api.page_content import page_content_api
from api.vector_search import vector_search_api, SearchVector

# database Initialization functions
from model.user import User, initUsers
from model.user import Section;
from model.github import GitHubUser
from model.feedback import Feedback
from api.analytics import get_date_range
# from api.grade_api import grade_api
from api.study import study_api
from api.feedback_api import feedback_api
from model.study import Study, initStudies
from model.classroom import Classroom
from model.skill_snapshot import SkillSnapshot
from model.post import Post, init_posts
from model.microblog import MicroBlog, Topic, initMicroblogs
from model.leaderboard import ScoreCounterEvent, ElementaryLeaderboardEvent
from hacks.jokes import initJokes 
from model.calendar import Event
from model.event_registration import (
    EventRegistration,
    EventRegistrationSettings
)
from model.media import Media
from model.milestones import Milestones, initMilestones
from model.page_content import PageContent, initPageContent
from model.survey import NCSNCFSurvey, SurveyConfig, SurveyQuestion, initSurveySchema

# server only Views

import calendar
import os
from datetime import date, datetime, timedelta

# Load environment variables
load_dotenv()

# Allow up to 25 MB uploads (including .avif files)
app.config['MAX_CONTENT_LENGTH'] = 25 * 1024 * 1024

# register URIs for api endpoints
app.register_blueprint(python_exec_api)
app.register_blueprint(javascript_exec_api)
app.register_blueprint(user_api)
app.register_blueprint(section_api)
app.register_blueprint(persona_api)
app.register_blueprint(skill_passport_api)
app.register_blueprint(pfp_api) 
app.register_blueprint(groq_api)
app.register_blueprint(gemini_api)
app.register_blueprint(ainpc_api)
app.register_blueprint(microblog_api)

app.register_blueprint(analytics_api)
app.register_blueprint(student_api)
# app.register_blueprint(grade_api)
app.register_blueprint(study_api)
app.register_blueprint(classroom_api)
app.register_blueprint(feedback_api)
app.register_blueprint(data_export_import_api)  # Register the data export/import API
app.register_blueprint(dynamic_api)  # Register the dynamic leaderboard API
app.register_blueprint(events_api)  # Register the elementary leaderboard API
app.register_blueprint(survey_api)  # Register the survey API
app.register_blueprint(joke_api)  # Register the joke API blueprint
app.register_blueprint(post_api)  # Register the social media post API
app.register_blueprint(congrats_api)  # Register the congrats message API
app.register_blueprint(profile_game_api)  # CS Pathway Game profile persistence
app.register_blueprint(snapshot_proxy)  # Register the snapshot proxy API
app.register_blueprint(rfid_api)  # Register the RFID attendance API
app.register_blueprint(presence_api)  # Register the generic presence event API
# app.register_blueprint(announcement_api) ##temporary revert
app.register_blueprint(calendar_api)
app.register_blueprint(event_registration_api)
app.register_blueprint(resources_api)
app.register_blueprint(media_hub_api)
app.register_blueprint(media_api)
app.register_blueprint(milestones_api)
app.register_blueprint(page_content_api)
app.register_blueprint(vector_search_api)

# Jokes file initialization & Table creation
with app.app_context():
    inspector = inspect(db.engine)
    table_names = inspector.get_table_names()

    # Migrate old page_content schema (hero_title, org_subtitle, hero_desc) to sections_json
    if 'page_content' in table_names:
        existing_pc_cols = {col['name'] for col in inspector.get_columns('page_content')}
        if 'sections_json' not in existing_pc_cols:
            old_rows = db.session.execute(text('SELECT * FROM page_content')).mappings().all()
            db.session.execute(text('DROP TABLE page_content'))
            db.session.commit()
            db.create_all()

            for row in old_rows:
                migrated = {
                    k: v for k, v in dict(row).items()
                    if k not in ('id', 'page_key') and v is not None
                }
                db.session.add(PageContent(page_key=row['page_key'], sections=migrated))
            db.session.commit()

    db.create_all()

    # Ensure existing SQLite events tables have thumbnail and accessibility columns
    if 'events' in inspector.get_table_names():
        existing_cols = {col['name'] for col in inspector.get_columns('events')}
        if 'media_id' not in existing_cols:
            db.session.execute(text('ALTER TABLE events ADD COLUMN media_id INTEGER REFERENCES media(id)'))
        if 'image_url' not in existing_cols:
            db.session.execute(text('ALTER TABLE events ADD COLUMN image_url VARCHAR(512)'))
        if 'accessibility' not in existing_cols:
            db.session.execute(text('ALTER TABLE events ADD COLUMN accessibility TEXT'))
        db.session.commit()

    # Ensure existing ncsncf_surveys tables have dynamic survey columns (non-destructive migration)
    if 'ncsncf_surveys' in inspector.get_table_names():
        existing_survey_cols = {col['name'] for col in inspector.get_columns('ncsncf_surveys')}
        if 'preferred_schedule' not in existing_survey_cols:
            db.session.execute(text('ALTER TABLE ncsncf_surveys ADD COLUMN preferred_schedule JSON'))
        if 'answers_json' not in existing_survey_cols:
            db.session.execute(text('ALTER TABLE ncsncf_surveys ADD COLUMN answers_json JSON'))
        if 'question_snapshot' not in existing_survey_cols:
            db.session.execute(text('ALTER TABLE ncsncf_surveys ADD COLUMN question_snapshot JSON'))
        if 'survey_version' not in existing_survey_cols:
            db.session.execute(text('ALTER TABLE ncsncf_surveys ADD COLUMN survey_version INTEGER DEFAULT 1'))
        db.session.commit()

    initSurveySchema()
    initJokes()

# Tell Flask-Login the view function name of your login route
login_manager.login_view = "login"

@login_manager.unauthorized_handler
def unauthorized_callback():
    return redirect(url_for('login', next=request.path))

# register URIs for server pages
@login_manager.user_loader
def load_user(user_id):
    if ":" in user_id:
        raw_id, token_version = user_id.split(":", 1)
    else:
        raw_id, token_version = user_id, "0"
    try:
        raw_id = int(raw_id)
    except ValueError:
        return None
    user = User.query.get(raw_id)
    if user is None or str(user.token_version) != token_version:
        return None
    return user

@app.context_processor
def inject_user():
    return dict(current_user=current_user)

# Helper function to check if the URL is safe for redirects
def is_safe_url(target):
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ('http', 'https') and ref_url.netloc == test_url.netloc

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    next_page = request.args.get('next', '') or request.form.get('next', '')
    if request.method == 'POST':
        user = User.query.filter_by(_uid=request.form['username']).first()
        if user and user.is_password(request.form['password']) and not user.active:
            error = 'Account pending verification.'
        elif user and user.is_password(request.form['password']):
            login_user(user)
            if not is_safe_url(next_page):
                return abort(400)
            return redirect(next_page or url_for('index'))
        else:
            error = 'Invalid username or password.'
    return render_template("login.html", error=error, next=next_page)

@app.route('/studytracker')  # route for the study tracker page
def studytracker():
    return render_template("studytracker.html")

@app.route('/congrats')
@login_required
def congrats():
    from model.congrats_message import CongratsMessage

    messages = CongratsMessage.get_by_user(current_user.id)
    return render_template("congrats.html", messages=messages, project="Congrats Messages")

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.errorhandler(404)  # catch for URL not found
def page_not_found(e):
    return render_template('404.html'), 404

@app.route('/')  # connects default URL to index() function
def index():
    print("Home:", current_user)
    return render_template("index.html")

@app.route('/users/table2')
@login_required
def u2table():
    users = User.query.all()
    return render_template("u2table.html", user_data=users, role_options=current_user.grantable_roles())

@app.route('/sections/')
@login_required
def sections():
    sections = Section.query.all()
    return render_template("sections.html", sections=sections)

@app.route('/persona/')
@login_required
def persona():
    personas = Persona.query.all()
    return render_template("persona.html", personas=personas)

# Helper function to extract uploads for a user (ie PFP image)
@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(current_app.config['UPLOAD_FOLDER'], filename)
 
@app.route('/users/delete/<int:user_id>', methods=['DELETE'])
@login_required
def delete_user(user_id):
    user = User.query.get(user_id)
    if user:
        blocker = user.deletion_blocker(current_user)
        if blocker:
            return jsonify({'error': blocker[1]}), blocker[0]
        user.delete()
        return jsonify({'message': 'User deleted successfully'}), 200
    return jsonify({'error': 'User not found'}), 404

@app.route('/users/reset_password/<int:user_id>', methods=['POST'])
@login_required
def reset_password(user_id):
    if not current_user.is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404

    if user.update({"password": app.config['DEFAULT_PASSWORD']}):
        return jsonify({'message': 'Password reset successfully'}), 200
    return jsonify({'error': 'Password reset failed'}), 500

@app.route('/update_user/<string:uid>', methods=['PUT'])
def update_user(uid):
    if not current_user.is_admin():
        return jsonify({'error': 'Unauthorized'}), 403

    data = request.get_json()
    print(f"Request Data: {data}")

    user = User.query.filter_by(_uid=uid).first()
    if user:
        print(f"Found user: {user.uid}")
        user.update(data)
        return jsonify({"message": "User updated successfully."}), 200
    else:
        print("User not found.")
        return jsonify({"message": "User not found."}), 404

@app.route('/survey_results')
@login_required
def survey_results():
    return render_template("survey_results.html")

def generate_event_dates(start_str, repeat="none", until_str=None, max_events=52):
    start_date = datetime.strptime(start_str, "%Y-%m-%d").date()
    if repeat == "none":
        return [start_date]

    if not until_str:
        raise ValueError("Please select a Repeat Until date for recurring events.")

    end_date = datetime.strptime(until_str, "%Y-%m-%d").date()
    if end_date < start_date:
        raise ValueError("Repeat Until date must be on or after the event start date.")

    dates = []
    current = start_date
    step = 1

    while current <= end_date and len(dates) < max_events:
        dates.append(current)
        if repeat == "daily":
            current += timedelta(days=1)
        elif repeat == "weekly":
            current += timedelta(weeks=1)
        elif repeat == "biweekly":
            current += timedelta(weeks=2)
        elif repeat == "monthly":
            month = start_date.month - 1 + step
            year = start_date.year + month // 12
            month = month % 12 + 1
            day = min(start_date.day, calendar.monthrange(year, month)[1])
            current = start_date.replace(year=year, month=month, day=day)
            step += 1
        else:
            break

    return dates

def format_optional_time(raw_time):
    cleaned = (raw_time or "").strip()
    if not cleaned:
        return None
    try:
        return datetime.strptime(cleaned, "%H:%M").strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return cleaned

@app.route('/events', methods=['GET', 'POST'])
@login_required
def manage_events():
    if not current_user.is_admin():
        return abort(403)

    min_date = (date.today() + timedelta(days=1)).isoformat()
    error = None

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        event_date = request.form.get('date', '').strip()
        raw_end_date = request.form.get('end_date', '').strip()
        raw_time = request.form.get('time', '').strip()
        raw_end_time = request.form.get('end_time', '').strip()
        location = request.form.get('location', '').strip()
        category = request.form.get('category', '').strip()
        event_format = request.form.get('format', 'In-person').strip()
        cost_rsvp = request.form.get('cost_rsvp', '').strip()
        accessibility = request.form.get('accessibility', '').strip()
        description = request.form.get('description', '').strip()
        repeat = request.form.get('repeat', 'none').strip()
        repeat_until = request.form.get('repeat_until', '').strip()
        raw_media_id = request.form.get('media_id', '').strip()
        media_id = int(raw_media_id) if raw_media_id.isdigit() else None
        image_url = None if media_id else (request.form.get('image_url', '').strip() or None)

        if not event_date or event_date < min_date:
            error = "Event date must be in the future."
        elif raw_end_date and raw_end_date < event_date:
            error = "End date must be on or after the event start date."
        else:
            try:
                formatted_time = format_optional_time(raw_time)
                formatted_end_time = format_optional_time(raw_end_time)
                event_dates = generate_event_dates(event_date, repeat, repeat_until)

                duration = None
                if raw_end_date:
                    start_dt = datetime.strptime(event_date, "%Y-%m-%d").date()
                    end_dt = datetime.strptime(raw_end_date, "%Y-%m-%d").date()
                    duration = end_dt - start_dt

                for occurrence_date in event_dates:
                    occ_end_date = (
                        (occurrence_date + duration).strftime("%Y-%m-%d")
                        if duration is not None else None
                    )
                    new_event = Event(
                        title=title,
                        date=occurrence_date.strftime("%Y-%m-%d"),
                        end_date=occ_end_date,
                        time=formatted_time,
                        end_time=formatted_end_time,
                        location=location,
                        category=category,
                        format=event_format,
                        cost_rsvp=cost_rsvp,
                        accessibility=accessibility,
                        description=description,
                        media_id=media_id,
                        image_url=image_url
                    )
                    db.session.add(new_event)
                    # Enable online RSVP for each new event occurrence.
                    db.session.flush()
                    db.session.add(EventRegistrationSettings(
                        event_id=new_event.id,
                        enabled=True,
                        capacity=None,
                        waitlist_enabled=True
                    ))

                db.session.commit()
                return redirect(url_for('manage_events'))
            except ValueError as e:
                db.session.rollback()
                error = str(e)

    events = Event.query.order_by(Event.date.asc(), Event.time.asc()).all()
    return render_template("events.html", events=events, min_date=min_date, error=error)

@app.route('/events/edit/<int:event_id>', methods=['POST'])
@login_required
def edit_event(event_id):
    if not current_user.is_admin():
        return abort(403)

    event = Event.query.get_or_404(event_id)
    min_date = (date.today() + timedelta(days=1)).isoformat()
    event_date = request.form.get('date', '').strip()
    raw_end_date = request.form.get('end_date', '').strip()
    raw_time = request.form.get('time', '').strip()
    raw_end_time = request.form.get('end_time', '').strip()

    effective_start_date = event_date or event.date

    if event_date and event_date < min_date:
        events = Event.query.order_by(Event.date.asc(), Event.time.asc()).all()
        return render_template(
            "events.html",
            events=events,
            min_date=min_date,
            error="Event date must be in the future."
        )

    if raw_end_date and raw_end_date < effective_start_date:
        events = Event.query.order_by(Event.date.asc(), Event.time.asc()).all()
        return render_template(
            "events.html",
            events=events,
            min_date=min_date,
            error="End date must be on or after the event start date."
        )

    if event_date:
        event.date = event_date

    event.end_date = raw_end_date or None
    event.time = format_optional_time(raw_time)
    event.end_time = format_optional_time(raw_end_time)

    event.title = request.form.get('title', event.title)
    event.location = request.form.get('location', event.location)
    event.category = request.form.get('category', event.category)
    event.format = request.form.get('format', event.format)
    event.cost_rsvp = request.form.get('cost_rsvp', '').strip()
    event.accessibility = request.form.get('accessibility', '').strip() or None
    event.description = request.form.get('description', '')

    raw_media_id = request.form.get('media_id', '').strip()
    event.media_id = int(raw_media_id) if raw_media_id.isdigit() else None
    event.image_url = None if event.media_id else (request.form.get('image_url', '').strip() or None)

    db.session.commit()
    return redirect(url_for('manage_events'))

@app.route('/events/delete/<int:event_id>', methods=['POST'])
@login_required
def delete_event(event_id):
    if not current_user.is_admin():
        return abort(403)

    event = Event.query.get_or_404(event_id)
    db.session.delete(event)
    db.session.commit()
    return redirect(url_for('manage_events'))

@app.route('/media', methods=['GET'])
@login_required
def manage_media():
    if not current_user.is_admin():
        return abort(403)
    return render_template("media.html")

# Create an AppGroup for custom commands
custom_cli = AppGroup('custom', help='Custom commands')

@custom_cli.command('generate_data')
def generate_data():
    initUsers()
    initMicroblogs()
    initPersonas()
    initPersonaUsers()
    initMilestones()
    initSurveySchema()
    seed_schedules()

app.cli.add_command(custom_cli)
        
if __name__ == "__main__":
    host = "0.0.0.0"
    port = app.config['FLASK_PORT']
    print(f"** Server running: http://localhost:{port}")
    app.run(debug=True, host=host, port=port, use_reloader=False)
