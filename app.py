from flask import Flask, request, jsonify, render_template, send_from_directory, session
import json, os, time, smtplib, uuid
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
import threading

app = Flask(__name__)
app.secret_key = 'coursecrusher_secret_2024'

DATA_DIR = 'data'

# ── helpers ────────────────────────────────────────────────────────────────────
def load(name):
    path = os.path.join(DATA_DIR, f'{name}.json')
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)

def save(name, data):
    with open(os.path.join(DATA_DIR, f'{name}.json'), 'w') as f:
        json.dump(data, f, indent=2)

def init_data():
    os.makedirs(DATA_DIR, exist_ok=True)
    # settings
    if not os.path.exists(f'{DATA_DIR}/settings.json'):
        save('settings', {
            'admin_email': 'admin@coursecrusher.com',
            'admin_pass': 'admin123',
            'smtp_host': 'smtp.gmail.com',
            'smtp_port': 587,
            'smtp_user': '',
            'smtp_pass': '',
            'owner_upi': 'coursecrusher@upi',
            'service_charge_monthly': 299,
            'service_charge_yearly': 2499,
            'service_charge_upi': 'coursecrusher@upi'
        })
    # courses
    if not os.path.exists(f'{DATA_DIR}/courses.json'):
        save('courses', [
            {'id':'c1','title':'Photography Mastery','category':'Photography',
             'price':4999,'original_price':9999,'duration':'30 hrs','lessons':120,
             'upi':'coursecrusher@upi','seller_id':'owner',
             'description':'Master landscape & portrait photography from scratch.',
             'features':['HD Video Lessons','Live Q&A','Certificate','Lifetime Access'],
             'thumbnail':'https://images.unsplash.com/photo-1502920917128-1aa500764cbd?w=400',
             'views':0,'purchases':0,'active':True,'expires':None},
            {'id':'c2','title':'Mobile Photography','category':'Photography',
             'price':3499,'original_price':6999,'duration':'24 hrs','lessons':80,
             'upi':'coursecrusher@upi','seller_id':'owner',
             'description':'Professional shots using just your smartphone.',
             'features':['60+ Lessons','Community Access','Certificate','Free Updates'],
             'thumbnail':'https://images.unsplash.com/photo-1512790182412-b19e6d62bc39?w=400',
             'views':0,'purchases':0,'active':True,'expires':None},
            {'id':'c3','title':'Video Editing Pro','category':'Video',
             'price':4999,'original_price':9999,'duration':'20 hrs','lessons':90,
             'upi':'coursecrusher@upi','seller_id':'owner',
             'description':'Edit cinematic videos like a Hollywood pro.',
             'features':['Project Files','Software Guide','Certificate','1-on-1 Support'],
             'thumbnail':'https://images.unsplash.com/photo-1574717024653-61fd2cf4d44d?w=400',
             'views':0,'purchases':0,'active':True,'expires':None},
        ])
    # sellers
    if not os.path.exists(f'{DATA_DIR}/sellers.json'):
        save('sellers', [])
    # purchases
    if not os.path.exists(f'{DATA_DIR}/purchases.json'):
        save('purchases', [])
    # visits
    if not os.path.exists(f'{DATA_DIR}/visits.json'):
        save('visits', {'total':0,'daily':{},'course_views':{}})
    # seller_requests
    if not os.path.exists(f'{DATA_DIR}/seller_requests.json'):
        save('seller_requests', [])
    # logs
    if not os.path.exists(f'{DATA_DIR}/logs.json'):
        save('logs', [])

def log_event(event_type, details):
    logs = load('logs')
    if not isinstance(logs, list):
        logs = []
    logs.insert(0, {'time': datetime.now().isoformat(), 'type': event_type, 'details': details})
    logs = logs[:500]
    save('logs', logs)

def send_email(to, subject, body):
    s = load('settings')
    if not s.get('smtp_user'):
        return False
    try:
        msg = MIMEMultipart()
        msg['From'] = s['smtp_user']
        msg['To'] = to
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'html'))
        server = smtplib.SMTP(s['smtp_host'], s['smtp_port'])
        server.starttls()
        server.login(s['smtp_user'], s['smtp_pass'])
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print(f'Email error: {e}')
        return False

def check_expired_courses():
    while True:
        time.sleep(3600)
        courses = load('courses')
        now = datetime.now().isoformat()
        changed = False
        for c in courses:
            if c.get('expires') and c['expires'] < now and c['active']:
                c['active'] = False
                changed = True
                log_event('course_expired', f"Course '{c['title']}' expired")
        if changed:
            save('courses', courses)

threading.Thread(target=check_expired_courses, daemon=True).start()

# ── public routes ──────────────────────────────────────────────────────────────
@app.route('/')
def index():
    v = load('visits')
    v['total'] = v.get('total', 0) + 1
    day = datetime.now().strftime('%Y-%m-%d')
    v['daily'][day] = v['daily'].get(day, 0) + 1
    save('visits', v)
    return send_from_directory('.', 'index.html')

@app.route('/admin')
def admin():
    return send_from_directory('.', 'admin.html')

@app.route('/static/<path:p>')
def static_files(p):
    return send_from_directory('static', p)

# ── API: courses ───────────────────────────────────────────────────────────────
@app.route('/api/courses')
def get_courses():
    courses = [c for c in load('courses') if c.get('active', True)]
    return jsonify(courses)

@app.route('/api/course/<cid>/view', methods=['POST'])
def course_view(cid):
    v = load('visits')
    v['course_views'][cid] = v['course_views'].get(cid, 0) + 1
    save('visits', v)
    return jsonify({'ok': True})

@app.route('/api/course/<cid>')
def get_course(cid):
    courses = load('courses')
    c = next((x for x in courses if x['id'] == cid), None)
    if not c:
        return jsonify({'error': 'Not found'}), 404
    return jsonify(c)

# ── API: purchase ──────────────────────────────────────────────────────────────
@app.route('/api/purchase', methods=['POST'])
def purchase():
    d = request.json
    cid = d.get('course_id')
    courses = load('courses')
    course = next((c for c in courses if c['id'] == cid), None)
    if not course:
        return jsonify({'error': 'Course not found'}), 404

    # record purchase
    purchases = load('purchases')
    p = {
        'id': str(uuid.uuid4()),
        'course_id': cid,
        'course_title': course['title'],
        'name': d.get('name'),
        'email': d.get('email'),
        'phone': d.get('phone'),
        'amount': course['price'],
        'upi': course['upi'],
        'time': datetime.now().isoformat()
    }
    purchases.insert(0, p)
    save('purchases', purchases)

    # update count
    for c in courses:
        if c['id'] == cid:
            c['purchases'] = c.get('purchases', 0) + 1
    save('courses', courses)

    # send email to admin
    s = load('settings')
    email_body = f"""
    <h2>New Course Purchase!</h2>
    <p><b>Course:</b> {course['title']}</p>
    <p><b>Student Name:</b> {d.get('name')}</p>
    <p><b>Email:</b> {d.get('email')}</p>
    <p><b>Phone:</b> {d.get('phone')}</p>
    <p><b>Amount:</b> ₹{course['price']}</p>
    <p><b>UPI:</b> {course['upi']}</p>
    <p><b>Time:</b> {datetime.now().strftime('%d %b %Y %I:%M %p')}</p>
    """
    send_email(s['admin_email'], f'New Purchase: {course["title"]}', email_body)

    # send confirmation to student
    student_body = f"""
    <h2>Thank you for purchasing {course['title']}!</h2>
    <p>Hi {d.get('name')},</p>
    <p>Your course has been confirmed. Please check your email for course access details.</p>
    <p>Course: <b>{course['title']}</b></p>
    <p>Amount Paid: <b>₹{course['price']}</b></p>
    <p>If you have any questions, reply to this email.</p>
    <br><p>— Team Course Crusher</p>
    """
    send_email(d.get('email'), f'Course Purchase Confirmed: {course["title"]}', student_body)

    log_event('purchase', f"{d.get('name')} purchased '{course['title']}'")
    return jsonify({'ok': True, 'upi': course['upi'], 'amount': course['price']})

# ── API: sell course request ───────────────────────────────────────────────────
@app.route('/api/sell-request', methods=['POST'])
def sell_request():
    d = request.json
    reqs = load('seller_requests')
    r = {
        'id': str(uuid.uuid4()),
        'name': d.get('name'),
        'email': d.get('email'),
        'phone': d.get('phone'),
        'course_name': d.get('course_name'),
        'course_details': d.get('course_details'),
        'course_price': d.get('course_price'),
        'upi': d.get('upi'),
        'plan': d.get('plan', 'monthly'),
        'service_amount': d.get('service_amount'),
        'status': 'pending',
        'time': datetime.now().isoformat()
    }
    reqs.insert(0, r)
    save('seller_requests', reqs)

    s = load('settings')
    email_body = f"""
    <h2>New Seller Request!</h2>
    <p><b>Seller:</b> {d.get('name')} ({d.get('email')})</p>
    <p><b>Phone:</b> {d.get('phone')}</p>
    <p><b>Course Name:</b> {d.get('course_name')}</p>
    <p><b>Course Details:</b> {d.get('course_details')}</p>
    <p><b>Price:</b> ₹{d.get('course_price')}</p>
    <p><b>Their UPI:</b> {d.get('upi')}</p>
    <p><b>Plan:</b> {d.get('plan')}</p>
    <p><b>Service Charge:</b> ₹{d.get('service_amount')}</p>
    """
    send_email(s['admin_email'], f'New Seller Request: {d.get("course_name")}', email_body)
    log_event('seller_request', f"{d.get('name')} submitted seller request for '{d.get('course_name')}'")
    return jsonify({'ok': True})

# ── API: settings (public read) ────────────────────────────────────────────────
@app.route('/api/settings/public')
def public_settings():
    s = load('settings')
    return jsonify({
        'service_charge_monthly': s.get('service_charge_monthly', 299),
        'service_charge_yearly': s.get('service_charge_yearly', 2499),
        'service_charge_upi': s.get('service_charge_upi', ''),
        'owner_upi': s.get('owner_upi', '')
    })

# ── ADMIN API ──────────────────────────────────────────────────────────────────
def admin_auth():
    token = request.headers.get('X-Admin-Token') or request.args.get('token')
    return token == session.get('admin_token')

@app.route('/api/admin/login', methods=['POST'])
def admin_login():
    d = request.json
    s = load('settings')
    if d.get('email') == s['admin_email'] and d.get('password') == s['admin_pass']:
        token = str(uuid.uuid4())
        session['admin_token'] = token
        return jsonify({'ok': True, 'token': token})
    return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/api/admin/stats')
def admin_stats():
    v = load('visits')
    courses = load('courses')
    purchases = load('purchases')
    sellers = load('sellers')
    reqs = load('seller_requests')
    active_courses = [c for c in courses if c.get('active')]
    return jsonify({
        'total_visits': v.get('total', 0),
        'total_courses': len(active_courses),
        'total_purchases': len(purchases),
        'total_sellers': len(sellers),
        'pending_requests': len([r for r in reqs if r['status'] == 'pending']),
        'course_views': v.get('course_views', {}),
        'daily_visits': dict(list(v.get('daily', {}).items())[-7:]),
        'courses': courses
    })

@app.route('/api/admin/courses', methods=['GET'])
def admin_get_courses():
    return jsonify(load('courses'))

@app.route('/api/admin/courses', methods=['POST'])
def admin_add_course():
    d = request.json
    courses = load('courses')
    d['id'] = 'c' + str(uuid.uuid4())[:8]
    d['views'] = 0
    d['purchases'] = 0
    d['active'] = True
    courses.append(d)
    save('courses', courses)
    log_event('course_added', f"Added course '{d['title']}'")
    return jsonify({'ok': True, 'id': d['id']})

@app.route('/api/admin/courses/<cid>', methods=['PUT'])
def admin_update_course(cid):
    d = request.json
    courses = load('courses')
    for i, c in enumerate(courses):
        if c['id'] == cid:
            courses[i].update(d)
    save('courses', courses)
    log_event('course_updated', f"Updated course '{cid}'")
    return jsonify({'ok': True})

@app.route('/api/admin/courses/<cid>', methods=['DELETE'])
def admin_delete_course(cid):
    courses = load('courses')
    courses = [c for c in courses if c['id'] != cid]
    save('courses', courses)
    log_event('course_deleted', f"Deleted course '{cid}'")
    return jsonify({'ok': True})

@app.route('/api/admin/sellers', methods=['GET'])
def admin_get_sellers():
    return jsonify(load('sellers'))

@app.route('/api/admin/seller-requests', methods=['GET'])
def admin_seller_requests():
    return jsonify(load('seller_requests'))

@app.route('/api/admin/seller-requests/<rid>/approve', methods=['POST'])
def approve_seller(rid):
    reqs = load('seller_requests')
    req = next((r for r in reqs if r['id'] == rid), None)
    if not req:
        return jsonify({'error': 'Not found'}), 404

    # add as seller
    sellers = load('sellers')
    s_id = str(uuid.uuid4())[:8]
    sellers.append({'id': s_id, **req})
    save('sellers', sellers)

    # add course
    courses = load('courses')
    plan = req.get('plan', 'monthly')
    days = 30 if plan == 'monthly' else 365
    expires = (datetime.now() + timedelta(days=days)).isoformat()
    courses.append({
        'id': 'c' + str(uuid.uuid4())[:8],
        'title': req['course_name'],
        'category': 'Seller Course',
        'price': int(req.get('course_price', 999)),
        'original_price': int(req.get('course_price', 999)) * 2,
        'duration': 'N/A',
        'lessons': 0,
        'upi': req['upi'],
        'seller_id': s_id,
        'description': req['course_details'],
        'features': ['Course Access', 'Certificate'],
        'thumbnail': 'https://images.unsplash.com/photo-1516321318423-f06f85e504b3?w=400',
        'views': 0,
        'purchases': 0,
        'active': True,
        'expires': expires
    })
    save('courses', courses)

    # update request status
    for r in reqs:
        if r['id'] == rid:
            r['status'] = 'approved'
    save('seller_requests', reqs)

    send_email(req['email'], 'Your course is LIVE on Course Crusher!',
        f"<h2>Congratulations!</h2><p>Your course '{req['course_name']}' is now live. It will be active until {expires[:10]}.</p>")
    log_event('seller_approved', f"Approved seller '{req['name']}'")
    return jsonify({'ok': True})

@app.route('/api/admin/seller-requests/<rid>/reject', methods=['POST'])
def reject_seller(rid):
    reqs = load('seller_requests')
    for r in reqs:
        if r['id'] == rid:
            r['status'] = 'rejected'
    save('seller_requests', reqs)
    log_event('seller_rejected', f"Rejected seller request '{rid}'")
    return jsonify({'ok': True})

@app.route('/api/admin/settings', methods=['GET'])
def get_settings():
    return jsonify(load('settings'))

@app.route('/api/admin/settings', methods=['PUT'])
def update_settings():
    s = load('settings')
    s.update(request.json)
    save('settings', s)
    log_event('settings_updated', 'Admin updated settings')
    return jsonify({'ok': True})

@app.route('/api/admin/purchases', methods=['GET'])
def admin_purchases():
    return jsonify(load('purchases'))

@app.route('/api/admin/logs', methods=['GET'])
def admin_logs():
    return jsonify(load('logs'))

# ── run ────────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    init_data()
    app.run(debug=True, port=5000)