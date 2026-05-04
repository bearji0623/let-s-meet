import os
import json
import secrets
import string
import calendar as cal_module
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import (LoginManager, login_user, logout_user,
                         login_required, current_user, UserMixin)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'meetup-dev-secret-2024')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///meetup.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = '로그인이 필요합니다.'
login_manager.login_message_category = 'info'


# ── Models ─────────────────────────────────────────────────────────────────

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(8), unique=True, nullable=False)
    title = db.Column(db.String(100), nullable=False)
    host_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    month = db.Column(db.Integer, nullable=False)
    participant_count = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    host = db.relationship('User', backref='hosted_rooms')
    availabilities = db.relationship('Availability', backref='room',
                                     cascade='all, delete-orphan')

    @property
    def submitted_count(self):
        return sum(1 for a in self.availabilities if a.submitted)

    @property
    def is_complete(self):
        return self.submitted_count >= self.participant_count

    @property
    def month_name(self):
        return f"{self.year}년 {self.month}월"


class Availability(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('room.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    dates_json = db.Column(db.Text, default='[]')
    submitted = db.Column(db.Boolean, default=False)

    user = db.relationship('User', backref='availabilities')

    __table_args__ = (db.UniqueConstraint('room_id', 'user_id'),)

    @property
    def dates(self):
        return json.loads(self.dates_json) if self.dates_json else []

    @dates.setter
    def dates(self, value):
        self.dates_json = json.dumps(value)


# ── Helpers ────────────────────────────────────────────────────────────────

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def generate_room_code():
    chars = string.ascii_uppercase + string.digits
    while True:
        code = ''.join(secrets.choice(chars) for _ in range(6))
        if not Room.query.filter_by(code=code).first():
            return code


# ── Auth Routes ────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user, remember=bool(request.form.get('remember')))
            return redirect(request.args.get('next') or url_for('dashboard'))
        flash('닉네임 또는 비밀번호가 올바르지 않습니다.', 'error')

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm', '')

        if not username or not password:
            flash('모든 항목을 입력해주세요.', 'error')
        elif len(username) < 2 or len(username) > 20:
            flash('닉네임은 2~20자 사이여야 합니다.', 'error')
        elif len(password) < 4:
            flash('비밀번호는 4자 이상이어야 합니다.', 'error')
        elif password != confirm:
            flash('비밀번호가 일치하지 않습니다.', 'error')
        elif User.query.filter_by(username=username).first():
            flash('이미 사용 중인 닉네임입니다.', 'error')
        else:
            user = User(username=username)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            return redirect(url_for('dashboard'))

    return render_template('register.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


# ── Dashboard ──────────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def dashboard():
    my_rooms = (Room.query.filter_by(host_id=current_user.id)
                .order_by(Room.created_at.desc()).all())
    joined = (Availability.query
              .filter_by(user_id=current_user.id).all())
    joined_rooms = [a.room for a in joined if a.room.host_id != current_user.id]
    return render_template('dashboard.html',
                           my_rooms=my_rooms, joined_rooms=joined_rooms)


# ── Create Room ────────────────────────────────────────────────────────────

@app.route('/create', methods=['GET', 'POST'])
@login_required
def create_room():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        year = request.form.get('year', type=int)
        month = request.form.get('month', type=int)
        participant_count = request.form.get('participant_count', type=int)

        if not title:
            flash('모임 이름을 입력해주세요.', 'error')
        elif not year or not month or not (1 <= month <= 12):
            flash('올바른 날짜를 선택해주세요.', 'error')
        elif not participant_count or not (2 <= participant_count <= 30):
            flash('참여 인원은 2~30명 사이여야 합니다.', 'error')
        else:
            code = generate_room_code()
            room = Room(code=code, title=title, host_id=current_user.id,
                        year=year, month=month,
                        participant_count=participant_count)
            db.session.add(room)
            db.session.flush()

            avail = Availability(room_id=room.id, user_id=current_user.id)
            db.session.add(avail)
            db.session.commit()
            return redirect(url_for('room', code=code))

    now = datetime.now()
    years = [now.year, now.year + 1]
    return render_template('create_room.html',
                           current_year=now.year,
                           current_month=now.month,
                           years=years)


# ── Room ───────────────────────────────────────────────────────────────────

@app.route('/room/<code>')
@login_required
def room(code):
    r = Room.query.filter_by(code=code).first_or_404()
    avail = Availability.query.filter_by(
        room_id=r.id, user_id=current_user.id).first()

    if not avail:
        if len(r.availabilities) >= r.participant_count:
            flash('방이 가득 찼습니다. 방장에게 문의하세요.', 'error')
            return redirect(url_for('dashboard'))
        avail = Availability(room_id=r.id, user_id=current_user.id)
        db.session.add(avail)
        db.session.commit()

    if r.is_complete:
        return redirect(url_for('result', code=code))

    days_in_month = cal_module.monthrange(r.year, r.month)[1]
    first_day = datetime(r.year, r.month, 1).weekday()
    first_day = (first_day + 1) % 7  # Mon=0 → Sun=0 for Korean calendar (일월화수목금토)

    return render_template('room.html', room=r, avail=avail,
                           days_in_month=days_in_month,
                           first_day=first_day)


@app.route('/room/<code>/submit', methods=['POST'])
@login_required
def submit_dates(code):
    r = Room.query.filter_by(code=code).first_or_404()
    avail = Availability.query.filter_by(
        room_id=r.id, user_id=current_user.id).first_or_404()

    data = request.get_json()
    raw = data.get('dates', [])
    dates = sorted({int(d) for d in raw if str(d).isdigit()})

    avail.dates = dates
    avail.submitted = True
    db.session.commit()

    return jsonify({
        'success': True,
        'all_done': r.is_complete,
        'redirect': url_for('result', code=code) if r.is_complete else None
    })


@app.route('/room/<code>/unsubmit', methods=['POST'])
@login_required
def unsubmit_dates(code):
    r = Room.query.filter_by(code=code).first_or_404()
    if r.is_complete:
        return jsonify({'success': False, 'message': '이미 완료된 방입니다.'})
    avail = Availability.query.filter_by(
        room_id=r.id, user_id=current_user.id).first_or_404()
    avail.submitted = False
    db.session.commit()
    return jsonify({'success': True})


@app.route('/room/<code>/status')
@login_required
def room_status(code):
    r = Room.query.filter_by(code=code).first_or_404()
    return jsonify({
        'submitted_count': r.submitted_count,
        'participant_count': r.participant_count,
        'is_complete': r.is_complete,
        'participants': [
            {
                'username': a.user.username,
                'submitted': a.submitted,
                'is_host': a.user_id == r.host_id,
            }
            for a in r.availabilities
        ]
    })


# ── Result ─────────────────────────────────────────────────────────────────

@app.route('/room/<code>/result')
@login_required
def result(code):
    r = Room.query.filter_by(code=code).first_or_404()

    avail = Availability.query.filter_by(
        room_id=r.id, user_id=current_user.id).first()
    if not avail:
        flash('이 방의 참여자가 아닙니다.', 'error')
        return redirect(url_for('dashboard'))

    days_in_month = cal_module.monthrange(r.year, r.month)[1]
    first_day = datetime(r.year, r.month, 1).weekday()
    first_day = (first_day + 1) % 7

    date_info = {day: {'count': 0, 'users': []}
                 for day in range(1, days_in_month + 1)}

    for a in r.availabilities:
        if a.submitted:
            for day in a.dates:
                if day in date_info:
                    date_info[day]['count'] += 1
                    date_info[day]['users'].append(a.user.username)

    best_dates = [d for d, info in date_info.items()
                  if info['count'] == r.participant_count]

    return render_template('result.html', room=r,
                           date_info=date_info,
                           best_dates=best_dates,
                           days_in_month=days_in_month,
                           first_day=first_day)


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, host='0.0.0.0', port=5000)
