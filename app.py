import os
import socket
import json
import subprocess
import atexit
from threading import Thread
from flask import Flask, render_template, request, redirect, url_for, jsonify, send_from_directory
from flask_socketio import SocketIO, join_room, emit
from dotenv import load_dotenv
from wuerfelsystem import roll_dice_advanced  # deine Würfellogik

# --- env ---
load_dotenv()
ACCESS_PASSWORD = os.getenv("ACCESS_PASSWORD")

# --- app setup ---
app = Flask(__name__, static_folder='Würfelsymbole')
app.config['SECRET_KEY'] = 'secret!'
socketio = SocketIO(app, cors_allowed_origins="*")

# Arbeitsverzeichnis auf das Projekt setzen
basedir = r"C:\Users\aaron\PycharmProjects\vtt_minimal"
os.chdir(basedir)
users = {}

music_library_file = os.path.join(basedir, "musik.json")
if os.path.exists(music_library_file):
    with open(music_library_file, "r", encoding="utf-8") as f:
        data = json.load(f)
        SONG_LIBRARY = data.get("songs", [])
else:
    print("⚠️ musik.json nicht gefunden!")
    SONG_LIBRARY = []

# --- Anmeldung ---
@app.route('/', methods=['GET', 'POST'])
def anmeldung():
    if request.method == 'POST':
        entered_pw = request.form['password']
        if entered_pw != ACCESS_PASSWORD:
            return render_template('anmeldung.html', error="Falsches Passwort!")
        name = request.form['name']
        role = request.form['role']
        room = request.form['room']
        color = request.form['color']
        users[name] = {'role': role, 'room': room, 'color': color}

        room_path = os.path.join(basedir, "räume", room)
        shared_path = os.path.join(room_path, "SharedNotes")
        user_private_path = os.path.join(room_path, "Nutzer", name, "PrivateNotes")
        for path in [shared_path, user_private_path]:
            os.makedirs(path, exist_ok=True)

        shared_file = os.path.join(shared_path, "shared.json")
        if not os.path.exists(shared_file):
            with open(shared_file, "w", encoding="utf-8") as f:
                json.dump({"note": ""}, f)

        private_file = os.path.join(user_private_path, "private.json")
        if not os.path.exists(private_file):
            with open(private_file, "w", encoding="utf-8") as f:
                json.dump({"note": ""}, f)

        return redirect(url_for('raum', username=name))
    return render_template('anmeldung.html')

# --- Raum ---
@app.route('/raum/<username>')
def raum(username):
    user = users.get(username)
    if not user:
        return redirect(url_for('anmeldung'))
    return render_template('raum.html', username=username, raum=user['room'], role=user['role'])

# --- SocketIO Chat ---
@socketio.on('join')
def handle_join(data):
    username = data['username']
    room = data['room']
    join_room(room)
    emit('message', {'msg': f"{username} has entered the room."}, room=room)

@socketio.on('send_message')
def handle_message(data):
    room = data['room']
    msg = data['msg']
    username = data['username']
    emit('message', {'msg': f"{username}: {msg}"}, room=room)

# --- Private Notes ---
def get_private_note_path(room, username):
    return os.path.join(basedir, "räume", room, "Nutzer", username, "PrivateNotes", "private.json")

@app.route('/notes/<room>/<username>', methods=['GET'])
def get_private_notes(room, username):
    filename = get_private_note_path(room, username)
    if os.path.exists(filename):
        with open(filename, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return jsonify(data)
    return jsonify({"note": ""})

@app.route('/notes/<room>/<username>', methods=['POST'])
def save_private_notes(room, username):
    data = request.get_json()
    note_text = data.get('note', '')
    filename = get_private_note_path(room, username)
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump({"note": note_text}, f)
    return jsonify({"status": "ok"})

# --- Shared Notes ---
def get_shared_note_path(room):
    return os.path.join(basedir, "räume", room, "SharedNotes", "shared.json")

@app.route('/notes/shared/<room>', methods=['GET'])
def get_shared_notes(room):
    filename = get_shared_note_path(room)
    if os.path.exists(filename):
        with open(filename, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return jsonify(data)
    return jsonify({"note": ""})

@app.route('/notes/shared/<room>', methods=['POST'])
def save_shared_notes(room):
    data = request.get_json()
    note_text = data.get('note', '')
    filename = get_shared_note_path(room)
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump({"note": note_text}, f)
    socketio.emit('shared_note_update', {'note': note_text}, room=room)
    return jsonify({"status": "ok"})

# --- Musik: Tags und Songs ---
@socketio.on('request_songs_by_tags')
def handle_request_songs_by_tags(data):
    room = data.get('room')
    tags = data.get('tags', [])
    matched = []
    for song in SONG_LIBRARY:
        if any(tag.lower() in (t.lower() for t in song.get("tags", [])) for tag in tags):
            matched.append(song)
    if matched:
        socketio.emit('songs_for_tags', matched, room=request.sid)
    else:
        socketio.emit('songs_for_tags', [], room=request.sid)

@socketio.on('play_song')
def handle_play_song(data):
    room = data.get('room')
    song = data.get('song')
    socketio.emit('song_changed', song, room=room)

@app.route('/api/tags')
def get_tags():
    tags = set()
    for song in SONG_LIBRARY:
        for t in song.get("tags", []):
            tags.add(t)
    return jsonify(sorted(list(tags)))

# --- Soundeffekte ---
@app.route('/soundeffekte/<path:filename>')
def serve_sfx(filename):
    return send_from_directory(os.path.join(basedir, "soundeffekte"), filename)

@app.route('/api/custom_sfx', methods=['GET'])
def get_custom_sfx():
    filepath = os.path.join(basedir, "soundeffekte", "custom_sfx.json")
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        return jsonify(data)
    return jsonify([])

@app.route('/api/custom_sfx/add', methods=['POST'])
def add_custom_sfx():
    data = request.get_json()
    filepath = os.path.join(basedir, "soundeffekte", "custom_sfx.json")
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            sfx_list = json.load(f)
    else:
        sfx_list = []
    sfx_list.append(data['sfx'])
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(sfx_list, f, indent=2)
    return jsonify({"status":"ok"})

@app.route('/api/custom_sfx/remove', methods=['POST'])
def remove_custom_sfx():
    data = request.get_json()
    filepath = os.path.join(basedir, "soundeffekte", "custom_sfx.json")
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            sfx_list = json.load(f)
        sfx_list = [s for s in sfx_list if s['url'] != data['sfx']['url']]
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(sfx_list, f, indent=2)
    return jsonify({"status":"ok"})

SFX_FOLDER = os.path.join(basedir, "soundeffekte")
@app.route("/api/sfx")
def list_sfx():
    if not os.path.exists(SFX_FOLDER):
        return jsonify([])
    files = [f for f in os.listdir(SFX_FOLDER) if f.lower().endswith(".mp3")]
    return jsonify(files)

# --- Würfel ---
@socketio.on('roll_dice_advanced')
def handle_roll_dice_advanced(data):
    username = data.get('username')
    room = data.get('room')
    dice = data.get('dice', [])
    mode = data.get('mode', 'normal')
    modifier = int(data.get('modifier', 0))
    result = roll_dice_advanced(dice, mode, modifier)

    # Payload anpassen, damit Frontend alles bekommt
    payload = {
        "username": username,
        "total": result["total"],
        "details": result["rolls"],   # vorher rolls
        "mode": result["mode"],
        "modifier": result["modifier"]
    }

    socketio.emit('dice_roll_result', payload, room=room)

    # Chat-Meldung
    mod_text = f" (Mod: {modifier:+})" if modifier else ""
    message = f"{username} 🎲 {result['total']}{mod_text}"
    socketio.emit('message', {'msg': message}, room=room)


# --- Gespeicherte Würfel-Pins ---
def get_saved_dice_pin_path(room, username):
    return os.path.join(basedir, "räume", room, "Nutzer", username, f"{username}_saved_rolls.json")

@app.route('/saved_rolls/<room>/<username>', methods=['GET'])
def get_saved_rolls(room, username):
    path = get_saved_dice_pin_path(room, username)
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return jsonify(json.load(f))
    return jsonify([])

@app.route('/saved_rolls/<room>/<username>/add', methods=['POST'])
def add_saved_roll(room, username):
    data = request.get_json()
    path = get_saved_dice_pin_path(room, username)
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            pins = json.load(f)
    else:
        pins = []
    pins = [p for p in pins if p['name'] != data['shortcut']['name']]
    pins.append(data['shortcut'])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(pins, f, indent=2)
    return jsonify({"status": "ok"})

@app.route('/saved_rolls/<room>/<username>/remove', methods=['POST'])
def remove_saved_roll(room, username):
    data = request.get_json()
    path = get_saved_dice_pin_path(room, username)
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            pins = json.load(f)
        pins = [p for p in pins if p['name'] != data['name']]
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(pins, f, indent=2)
    return jsonify({"status": "ok"})

def get_charactersheet_path(room, username):
    user_path = os.path.join(basedir, "räume", room, "Nutzer", username)
    os.makedirs(user_path, exist_ok=True)
    return os.path.join(user_path, f"{username}_charaktersheet.pdf")

# --- Charakterbogen Upload ---
def get_charactersheet_folder(room, username):
    return os.path.join(basedir, "räume", room, "Nutzer", username, "Charakterbogen")

@app.route('/upload_charactersheet', methods=['POST'])
def upload_charactersheet():
    file = request.files.get('file')
    username = request.form.get('username')
    room = request.form.get('room')
    if not file or file.filename == '':
        return jsonify({'success': False, 'error': 'Keine Datei'})

    folder = get_charactersheet_folder(room, username)
    os.makedirs(folder, exist_ok=True)

    # sicheren Dateinamen erzeugen
    filename = file.filename
    save_path = os.path.join(folder, filename)
    counter = 1
    # falls gleiche Datei schon existiert → umbenennen
    while os.path.exists(save_path):
        name, ext = os.path.splitext(filename)
        filename = f"{name}_{counter}{ext}"
        save_path = os.path.join(folder, filename)
        counter += 1

    file.save(save_path)

    url = url_for('serve_charactersheet', room=room, username=username, filename=filename)
    return jsonify({'success': True, 'url': url, 'filename': filename})

@app.route('/charactersheets/<room>/<username>/<filename>')
def serve_charactersheet(room, username, filename):
    folder = get_charactersheet_folder(room, username)
    return send_from_directory(folder, filename)

@app.route('/get_charactersheets')
def get_charactersheets():
    room = request.args.get('room')
    username = request.args.get('username')
    folder = get_charactersheet_folder(room, username)
    files = []
    if os.path.exists(folder):
        for fname in os.listdir(folder):
            if fname.lower().endswith(".pdf"):
                url = url_for('serve_charactersheet', room=room, username=username, filename=fname)
                files.append({'name': fname, 'url': url})
    return jsonify({'files': files})

@app.route('/download_charactersheet')
def download_charactersheet():
    room = request.args.get('room')
    username = request.args.get('username')
    path = get_charactersheet_path(room, username)
    return send_from_directory(os.path.dirname(path), os.path.basename(path))


# --- Flask Startfunktion ---
def start_flask():
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, use_reloader=False)

# --- Main ---
if __name__ == '__main__':
    port = 5000
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)

    print("VTT läuft auf:")
    print(f"http://127.0.0.1:{port}   (lokal)")
    print(f"http://{local_ip}:{port}   (im Heimnetz)")

    # Flask starten
    flask_thread = Thread(target=start_flask, daemon=True)
    flask_thread.start()

    # Pfad zu cloudflared
    cloudflared_paths = [
        r"C:\Program Files\Cloudflare\cloudflared.exe",
        r"C:\Program Files (x86)\Cloudflare\cloudflared.exe",
        r"C:\Users\aaron\AppData\Local\Microsoft\WinGet\Packages\Cloudflare.cloudflared_Microsoft.Winget.Source_8wekyb3d8bbwe\cloudflared.exe"
    ]
    cloudflared_exe = next((p for p in cloudflared_paths if os.path.exists(p)), None)
    if not cloudflared_exe:
        raise FileNotFoundError("cloudflared.exe wurde nicht gefunden.")

    cloudflared_cmd = [cloudflared_exe, "tunnel", "--url", f"http://localhost:{port}"]
    cloudflared_proc = subprocess.Popen(cloudflared_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    # Tunnel sauber schließen
    def cleanup():
        cloudflared_proc.terminate()
        cloudflared_proc.wait()
    atexit.register(cleanup)

    print("Quick Tunnel wird gestartet...")

    try:
        for line in cloudflared_proc.stdout:
            print(line.strip())
            if "https://" in line:
                tunnel_url = line.strip().split()[0]
                print(f"\nQuick Tunnel ist online unter: {tunnel_url}\n")
    except KeyboardInterrupt:
        cleanup()


