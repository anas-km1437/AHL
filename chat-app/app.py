import eventlet
eventlet.monkey_patch()

from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, join_room, emit, leave_room as flask_leave_room
from flask_sqlalchemy import SQLAlchemy
import os
import json
import subprocess
import requests
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'anas_chat_437_ultra'
app.config['UPLOAD_FOLDER'] = 'static/uploads'

# إعداد قاعدة البيانات الدائمة (Neon PostgreSQL)
db_url = os.environ.get('DATABASE_URL', 'sqlite:///anas_chat_v14.db')
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

ADMIN_PASSWORD = "anas_anas_anas_anas_anas"

db = SQLAlchemy(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

class SiteSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    global_password = db.Column(db.String(100), default="anas2026")

class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True)
    password = db.Column(db.String(50))

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room = db.Column(db.String(50))
    username = db.Column(db.String(50))
    content = db.Column(db.String(2000))
    reply_to = db.Column(db.String(1000))
    file = db.Column(db.String(1000))
    file_type = db.Column(db.String(20))
    time = db.Column(db.String(20))
    reactions = db.Column(db.String(2000), default="{}")

class BannedDevice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    device_id = db.Column(db.String(150), unique=True)

class BannedIP(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ip_address = db.Column(db.String(100), unique=True)

class VisitorLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50))
    ip_address = db.Column(db.String(100))
    device_id = db.Column(db.String(150))
    room_name = db.Column(db.String(50))
    last_visit = db.Column(db.String(50))

with app.app_context():
    db.create_all()
    if not SiteSetting.query.first():
        db.session.add(SiteSetting(global_password="anas2026"))
        db.session.commit()

active_sessions = {}
offline_history = {}

def get_ip():
    return request.headers.get('X-Forwarded-For', request.remote_addr).split(',')[0]

def compress_video(input_path):
    output_path = input_path + "_compressed.mp4"
    try:
        cmd = f"ffmpeg -y -i {input_path} -vcodec libx264 -crf 28 -preset fast -acodec aac {output_path}"
        subprocess.run(cmd, shell=True, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.exists(output_path) and os.path.getsize(output_path) < os.path.getsize(input_path):
            os.remove(input_path)
            os.rename(output_path, input_path)
    except:
        if os.path.exists(output_path):
            os.remove(output_path)

def upload_to_catbox(filepath):
    url = "https://catbox.moe/user/api.php"
    try:
        with open(filepath, 'rb') as f:
            files = {"fileToUpload": f}
            data = {"reqtype": "fileupload"}
            response = requests.post(url, data=data, files=files, timeout=60)
        if response.status_code == 200 and response.text.startswith("http"):
            return response.text
        return None
    except:
        return None

@app.before_request
def check_global_ip_ban():
    if request.endpoint and request.endpoint.startswith('static'):
        return
    if BannedIP.query.filter_by(ip_address=get_ip()).first():
        return "<h1>أنت محظور نهائياً من دخول هذا الموقع.</h1>", 403

@app.route('/admin_gate')
def admin_gate():
    p = request.args.get('pass')
    if p == ADMIN_PASSWORD:
        online = [v for v in active_sessions.values()]
        banned_devs = BannedDevice.query.all()
        banned_ips = BannedIP.query.all()
        history = VisitorLog.query.order_by(VisitorLog.id.desc()).all()
        rooms = Room.query.all()
        config = SiteSetting.query.first()
        global_pass = config.global_password if config else "anas2026"
        return render_template('admin.html', online=online, banned_devs=banned_devs, banned_ips=banned_ips, history=history, rooms=rooms, global_pass=global_pass)
    return "خطأ في كلمة السر", 401

@app.route('/api/check_global_pass', methods=['POST'])
def check_global_pass():
    data = request.json
    config = SiteSetting.query.first()
    current_pass = config.global_password if config else "anas2026"
    if data.get('password') == current_pass:
        return jsonify({"status": "success"})
    return jsonify({"status": "wrong"}), 401

@app.route('/api/admin/update_global_pass', methods=['POST'])
def admin_update_global_pass():
    data = request.json
    if data.get('pass') == ADMIN_PASSWORD:
        new_pass = data.get('new_global_pass').strip()
        if not new_pass: return jsonify({"status": "error"}), 400
        config = SiteSetting.query.first()
        if not config:
            db.session.add(SiteSetting(global_password=new_pass))
        else:
            config.global_password = new_pass
        db.session.commit()
        return jsonify({"status": "success"})
    return jsonify({"status": "unauthorized"}), 401

@app.route('/api/admin/delete_room', methods=['POST'])
def admin_delete_room():
    data = request.json
    if data.get('pass') == ADMIN_PASSWORD:
        room = Room.query.get(data.get('room_id'))
        if room:
            Message.query.filter_by(room=room.name).delete()
            db.session.delete(room)
            db.session.commit()
            return jsonify({"status": "success"})
    return jsonify({"status": "unauthorized"}), 401

@app.route('/api/admin/delete_log', methods=['POST'])
def admin_delete_log():
    data = request.json
    if data.get('pass') == ADMIN_PASSWORD:
        log_id = data.get('log_id')
        if log_id == "all":
            VisitorLog.query.delete()
            offline_history.clear()
            for r in Room.query.all():
                socketio.emit('offline_history_update', {}, to=r.name)
        else:
            log = VisitorLog.query.get(log_id)
            if log:
                if log.room_name in offline_history and log.username in offline_history[log.room_name]:
                    del offline_history[log.room_name][log.username]
                    socketio.emit('offline_history_update', offline_history[log.room_name], to=log.room_name)
                db.session.delete(log)
        db.session.commit()
        return jsonify({"status": "success"})
    return jsonify({"status": "unauthorized"}), 401

@app.route('/api/ban', methods=['POST'])
def api_ban():
    data = request.json
    if data.get('pass') == ADMIN_PASSWORD:
        dev_id, ip = data.get('device_id'), data.get('ip')
        if dev_id and not BannedDevice.query.filter_by(device_id=dev_id).first():
            db.session.add(BannedDevice(device_id=dev_id))
        if ip and not BannedIP.query.filter_by(ip_address=ip).first():
            db.session.add(BannedIP(ip_address=ip))
        db.session.commit()
        for sid, s in list(active_sessions.items()):
            if (dev_id and s['device_id'] == dev_id) or (ip and s['ip'] == ip):
                socketio.emit('kick_banned', {}, to=sid)
        return jsonify({"status": "success"})
    return jsonify({"status": "unauthorized"}), 401

@app.route('/api/unban', methods=['POST'])
def api_unban():
    data = request.json
    if data.get('pass') == ADMIN_PASSWORD:
        dev_id, ip = data.get('device_id'), data.get('ip')
        if dev_id:
            b = BannedDevice.query.filter_by(device_id=dev_id).first()
            if b: db.session.delete(b)
        if ip:
            b = BannedIP.query.filter_by(ip_address=ip).first()
            if b: db.session.delete(b)
        db.session.commit()
        return jsonify({"status": "success"})
    return jsonify({"status": "unauthorized"}), 401

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/create_room', methods=['POST'])
def create_room():
    data = request.json
    if Room.query.filter_by(name=data['name']).first():
        return jsonify({"msg": "اسم الغرفة موجود مسبقاً!"})
    db.session.add(Room(name=data['name'], password=data['password']))
    db.session.commit()
    return jsonify({"msg": "تم الإنشاء بنجاح ✅"})

@app.route('/upload_chunk', methods=['POST'])
def upload_chunk():
    file, fname = request.files['chunk'], request.form['filename']
    with open(os.path.join(app.config['UPLOAD_FOLDER'], fname), "ab") as f:
        f.write(file.read())
    return jsonify({"status": "success"})

@app.route('/api/user-disconnect', methods=['POST'])
def api_user_disconnect():
    try:
        data = json.loads(request.data.decode('utf-8'))
        user, room = data.get('user'), data.get('room')
        ts = data.get('time', datetime.now().strftime("%I:%M %p"))
        keys_to_delete = [sid for sid, s in active_sessions.items() if s['user'] == user and s['room'] == room]
        for sid in keys_to_delete: active_sessions.pop(sid, None)
        if room:
            if room not in offline_history: offline_history[room] = {}
            offline_history[room][user] = {'time': ts, 'reason': data.get('reason', 'خروج')}
            socketio.emit('offline_history_update', offline_history[room], to=room)
        socketio.emit('update_users', {'users': [s['user'] for s in active_sessions.values() if s['room'] == room]}, to=room)
    except: pass
    return jsonify({"status": "ok"})

@socketio.on('join')
def on_join(data):
    dev_id, ip = data.get('device_id'), get_ip()
    if BannedDevice.query.filter_by(device_id=dev_id).first() or BannedIP.query.filter_by(ip_address=ip).first():
        emit('join_status', 'banned')
        return
    if Room.query.filter_by(name=data['room'], password=data['password']).first():
        join_room(data['room'])
        active_sessions[request.sid] = {'user': data['username'], 'room': data['room'], 'ip': ip, 'device_id': dev_id}
        log = VisitorLog.query.filter_by(device_id=dev_id, room_name=data['room']).first()
        if not log:
            db.session.add(VisitorLog(username=data['username'], ip_address=ip, device_id=dev_id, room_name=data['room'], last_visit=datetime.now().strftime("%Y-%m-%d %H:%M")))
        else:
            log.username, log.ip_address, log.last_visit = data['username'], ip, datetime.now().strftime("%Y-%m-%d %H:%M")
        db.session.commit()
        emit('join_status', 'success')
        if data['room'] in offline_history and data['username'] in offline_history[data['room']]:
            del offline_history[data['room']][data['username']]
            emit('offline_history_update', offline_history[data['room']], to=data['room'])
        emit('update_users', {'users': [s['user'] for s in active_sessions.values() if s['room'] == data['room']]}, to=data['room'])
        recent_msgs = Message.query.filter_by(room=data['room']).order_by(Message.id.desc()).limit(150).all()
        emit('load_history', [{"id": m.id, "username": m.username, "msg": m.content, "reply_to": m.reply_to, "file": m.file, "file_type": m.file_type, "time": m.time, "reactions": m.reactions} for m in reversed(recent_msgs)])
    else:
        emit('join_status', 'error')

@socketio.on('request_more_messages')
def request_more_messages(data):
    room, oldest_id = data.get('room'), data.get('oldest_id')
    if not room or not oldest_id: return
    older_msgs = Message.query.filter(Message.room == room, Message.id < oldest_id).order_by(Message.id.desc()).limit(150).all()
    emit('receive_more_messages', [{"id": m.id, "username": m.username, "msg": m.content, "reply_to": m.reply_to, "file": m.file, "file_type": m.file_type, "time": m.time, "reactions": m.reactions} for m in older_msgs], to=request.sid)

@socketio.on('leave_room')
def on_leave_room_client(data):
    active_sessions.pop(request.sid, None)
    room, user = data.get('room'), data.get('username')
    ts = datetime.now().strftime("%I:%M %p")
    if room:
        flask_leave_room(room)
        if room not in offline_history: offline_history[room] = {}
        offline_history[room][user] = {'time': ts, 'reason': data.get('reason', 'خروج عادي')}
        socketio.emit('offline_history_update', offline_history[room], to=room)
    socketio.emit('update_users', {'users': [s['user'] for s in active_sessions.values() if s['room'] == room]}, to=room)

@socketio.on('disconnect')
def on_disconnect():
    s = active_sessions.pop(request.sid, None)
    if s:
        room, user, ts = s['room'], s['user'], datetime.now().strftime("%I:%M %p")
        if room not in offline_history: offline_history[room] = {}
        offline_history[room][user] = {'time': ts, 'reason': "انقطاع الاتصال"}
        socketio.emit('offline_history_update', offline_history[room], to=room)
        socketio.emit('update_users', {'users': [ss['user'] for ss in active_sessions.values() if ss['room'] == room]}, to=room)
        socketio.emit('message', {"id": f"sys_leave_{request.sid}", "username": "⚙️ النظام", "msg": f"لقد غادر/ت {user} الدردشة.", "reply_to": None, "file": None, "file_type": None, "time": ts, "reactions": "{}"}, to=room)

@socketio.on('message')
def handle_msg(data):
    s_data = active_sessions.get(request.sid)
    if not s_data or BannedDevice.query.filter_by(device_id=s_data['device_id']).first() or BannedIP.query.filter_by(ip_address=s_data['ip']).first(): return
    ts = datetime.now().strftime("%I:%M %p")
    ft = final_url = None
    if data.get('file'):
        ext = data['file'].split('.')[-1].lower()
        ft = 'image' if ext in ['jpg', 'jpeg', 'png', 'gif', 'webp'] else 'video' if ext in ['mp4', 'webm', 'ogg', 'mov'] else 'audio' if ext in ['mp3', 'wav', 'weba', 'm4a'] else 'file'
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], data['file'])
        if os.path.exists(filepath):
            if ft == 'video': compress_video(filepath)
            catbox_url = upload_to_catbox(filepath)
            final_url = catbox_url if catbox_url else data['file']
            try: os.remove(filepath)
            except: pass
    new_m = Message(room=data['room'], username=data['username'], content=data.get('msg'), reply_to=data.get('reply_to'), file=final_url, file_type=ft, time=ts, reactions="{}")
    db.session.add(new_m)
    db.session.commit()
    emit('message', {"id": new_m.id, "username": data['username'], "msg": data.get('msg'), "reply_to": data.get('reply_to'), "file": final_url, "file_type": ft, "time": ts, "reactions": "{}"}, to=data['room'])

@socketio.on('delete_message')
def delete_msg(data):
    m = Message.query.get(data['id'])
    s_data = active_sessions.get(request.sid)
    if m and s_data and m.username == s_data['user']:
        room = m.room
        db.session.delete(m)
        db.session.commit()
        emit('message_deleted', {'id': data['id']}, to=room)

@socketio.on('send_reaction')
def handle_reaction(data):
    s_data = active_sessions.get(request.sid)
    if not s_data: return
    msg_id, emoji, username = data.get('msg_id'), data.get('emoji'), s_data['user']
    m = Message.query.get(msg_id)
    if m:
        try: rx = json.loads(m.reactions or "{}")
        except: rx = {}
        if emoji not in rx: rx[emoji] = []
        if username in rx[emoji]:
            rx[emoji].remove(username)
            if not rx[emoji]: del rx[emoji]
        else: rx[emoji].append(username)
        m.reactions = json.dumps(rx)
        db.session.commit()
        emit('update_reaction', {'msg_id': msg_id, 'reactions': rx}, to=m.room)

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=10000)