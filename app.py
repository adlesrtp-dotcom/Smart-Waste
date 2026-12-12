import os
import uuid
import sqlite3
from datetime import datetime, timedelta
import base64
from flask import session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from getpass import getpass
from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
from ultralytics import YOLO
app = Flask(__name__)
app.secret_key = os.environ.get(
    'SMARTWASTE_SECRET_KEY',
    'ganti-dengan-secret-key-acak-yang-panjang'
)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
SAMPLE_FOLDER = os.path.join(BASE_DIR, 'static', 'samples')
MODEL_PATH = os.path.join(BASE_DIR, 'best.pt')
DATABASE_PATH = os.path.join(BASE_DIR, 'database.db')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(SAMPLE_FOLDER, exist_ok=True)
TERJEMAHAN = {'cardboard': 'Kardus', 'glass': 'Kaca', 'metal': 'Logam', 'paper': 'Kertas', 'plastic': 'Plastik'}
SARAN = {'Kardus': 'Pisahkan kardus dari sampah basah dan lipat rapi sebelum dimasukkan ke tempat daur ulang.', 'Kertas': 'Kumpulkan kertas secara terpisah dan pastikan tetap kering untuk memudahkan daur ulang.', 'Plastik': 'Kosongkan sisa isi dan bilas kemasan, lalu kumpulkan di tempat sampah anorganik/plastik.', 'Logam': 'Pisahkan benda logam atau kaleng, pipihkan bila memungkinkan untuk efisiensi ruang daur ulang.', 'Kaca': 'Pisahkan kaca dengan hati-hati dalam wadah khusus, hindari kontak langsung dengan pecahan tajam.'}
SAMPLE_DATA = [{'id': 'kardus', 'file': 'kardus.jpg', 'label': 'Kardus', 'desc': 'Contoh kemasan karton/kardus'}, {'id': 'kaca', 'file': 'kaca.jpg', 'label': 'Kaca', 'desc': 'Contoh botol/wadah kaca'}, {'id': 'logam', 'file': 'logam.jpg', 'label': 'Logam', 'desc': 'Contoh kaleng minuman logam'}, {'id': 'kertas', 'file': 'kertas.jpg', 'label': 'Kertas', 'desc': 'Contoh lembaran kertas bekas'}, {'id': 'plastik', 'file': 'plastik.jpg', 'file_name': 'plastik.jpg', 'label': 'Plastik', 'desc': 'Contoh botol kemasan plastik'}]
for s in SAMPLE_DATA:
    if 'file_name' not in s:
        s['file_name'] = s['file']
CONFIDENCE_THRESHOLD = 50.0
model = None
if os.path.exists(MODEL_PATH):
    try:
        model = YOLO(MODEL_PATH)
        print('Model AI best.pt berhasil dimuat.')
    except Exception as e:
        print(f'Gagal memuat model: {e}')
else:
    print(f'Warning: File {MODEL_PATH} tidak ditemukan.')
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
def init_database():
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS riwayat_deteksi (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            image_url TEXT NOT NULL,
            nama_sampah TEXT NOT NULL,
            confidence REAL NOT NULL,
            saran TEXT,
            sumber TEXT,
            created_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS admin (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )
        """)

    conn.commit()
    conn.close()


def simpan_riwayat(image_url, nama_sampah, confidence, saran, sumber):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO riwayat_deteksi (
            image_url,
            nama_sampah,
            confidence,
            saran,
            sumber,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        image_url,
        nama_sampah,
        confidence,
        saran,
        sumber,
        datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    ))

    conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_id' not in session:
            return redirect(url_for('admin_login'))

        return f(*args, **kwargs)

    return decorated_function
def create_admin():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) AS total FROM admin")
    total = cursor.fetchone()['total']

    if total > 0:
        print("Akun admin sudah tersedia. Tidak membuat akun baru.")
        conn.close()
        return

    print("\n=== PEMBUATAN AKUN ADMIN SMARTWASTE ===")

    username = input("Masukkan username admin: ").strip()
    password = getpass("Masukkan password admin: ")
    konfirmasi = getpass("Konfirmasi password: ")

    if not username or not password:
        print("Username dan password tidak boleh kosong.")
        conn.close()
        return

    if password != konfirmasi:
        print("Konfirmasi password tidak cocok.")
        conn.close()
        return

    password_hash = generate_password_hash(password)

    cursor.execute("""
        INSERT INTO admin (username, password)
        VALUES (?, ?)
    """, (username, password_hash))

    conn.commit()
    conn.close()

    print("Akun admin berhasil dibuat!")


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():

    if 'admin_id' in session:
        return redirect(url_for('admin_dashboard_page'))

    pesan = None

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM admin WHERE username = ?",
            (username,)
        )

        admin = cursor.fetchone()
        conn.close()

        if admin and check_password_hash(admin['password'], password):
            session.clear()
            session['admin_id'] = admin['id']
            session['admin_username'] = admin['username']

            return redirect(url_for('admin_dashboard_page'))

        pesan = 'Username atau password salah.'

    return render_template('admin/login.html', pesan=pesan)


@app.route('/admin/logout', methods=['POST'])
@login_required
def admin_logout():
    session.clear()
    return redirect(url_for('admin_login'))
@app.route('/admin/dashboard')
@login_required
def admin_dashboard_page():
    return render_template('admin/dashboard.html')

@app.route('/admin/riwayat')
@login_required
def admin_riwayat_page():
    return render_template('admin/riwayat.html')


@app.route('/admin/dataset')
@login_required
def admin_dataset_page():
    return render_template('admin/dataset.html')


@app.route('/')
def index():
    return render_template('index.html', samples=SAMPLE_DATA)


@app.route('/deteksi', methods=['GET', 'POST'])
def deteksi():

    pesan = None
    hasil = None
    prediksi = None
    confidence = None
    saran = None
    sample_arg = request.args.get('sample') or (request.form.get('sample') if request.method == 'POST' else None)
    if sample_arg:
        clean_name = secure_filename(sample_arg)
        if not clean_name.endswith(('.jpg', '.jpeg', '.png', '.webp')):
                clean_name += '.jpg'
        filepath = os.path.join(SAMPLE_FOLDER, clean_name)
        if os.path.exists(filepath):
            if model is None:
                pesan = 'Model AI belum tersedia.'
            else:
                try:
                    results = model.predict(source=filepath, imgsz=224, verbose=False)
                    result = results[0]
                    class_id = int(result.probs.top1)
                    conf_val = float(result.probs.top1conf) * 100
                    nama_kelas = result.names[class_id]
                    confidence = round(conf_val, 2)
                    if confidence < CONFIDENCE_THRESHOLD:
                        prediksi = 'Sampah Tidak Terdeteksi / Ragu-ragu'
                        pesan = f'Model AI kurang yakin (Keyakinan: {confidence}%).'
                    else:
                        prediksi = TERJEMAHAN.get(nama_kelas.lower(), nama_kelas.title())
                        pesan = f'Hasil klasifikasi: {prediksi} (Keyakinan: {confidence}%).'
                    saran = SARAN.get(prediksi, 'Periksa kategori sampah.')
                    hasil = f'/static/samples/{clean_name}'

                    simpan_riwayat(
                        hasil,
                        prediksi,
                        confidence,
                        saran,
                        'Sampel'
                    )
                except Exception as e:
                    pesan = f'Gagal menganalisis: {e}'
        else:
            pesan = f'File sampel {clean_name} tidak ditemukan.'
    elif request.method == 'POST':
        file = request.files.get('gambar') or request.files.get('file')
        if not file or file.filename == '':
            pesan = 'Silakan pilih gambar.'
        elif not allowed_file(file.filename):
            pesan = 'Format gambar salah.'
        elif model is None:
            pesan = 'Model AI belum tersedia.'
        else:
            ekstensi = file.filename.rsplit('.', 1)[1].lower()
            filename = f'{uuid.uuid4().hex}.{ekstensi}'
            filepath = os.path.join(UPLOAD_FOLDER, filename)
            try:
                file.save(filepath)
                results = model.predict(source=filepath, imgsz=224, verbose=False)
                result = results[0]
                class_id = int(result.probs.top1)
                conf_val = float(result.probs.top1conf) * 100
                nama_kelas = result.names[class_id]
                confidence = round(conf_val, 2)
                if confidence < CONFIDENCE_THRESHOLD:
                    prediksi = 'Sampah Tidak Terdeteksi / Ragu-ragu'
                    pesan = f'Model AI kurang yakin (Keyakinan: {confidence}%).'
                else:
                    prediksi = TERJEMAHAN.get(nama_kelas.lower(), nama_kelas.title())
                    pesan = f'Hasil klasifikasi: {prediksi}. Keyakinan: {confidence}%.'
                saran = SARAN.get(prediksi, 'Periksa kategori sampah.')
                hasil = f'/uploads/{filename}'

                simpan_riwayat(
                    hasil,
                    prediksi,
                    confidence,
                    saran,
                    'Unggah'
                )
            except Exception as e:
                pesan = 'Gagal memproses gambar.'
                if os.path.exists(filepath): os.remove(filepath)
    return render_template('deteksi.html', pesan=pesan, hasil=hasil, prediksi=prediksi, confidence=confidence, saran=saran, samples=SAMPLE_DATA)
@app.route('/predict', methods=['POST'])
def predict_api():
    if model is None: return jsonify({'success': False, 'error': 'Model AI belum dimuat.'}), 500
    filepath = None
    is_temp = False
    image_url = None
    try:
        if request.is_json:
            data = request.get_json() or {}
            sample_name = data.get('sample')
            image_data = data.get('image')
            if sample_name:
                clean_name = secure_filename(sample_name)
                if not clean_name.endswith(('.jpg', '.jpeg', '.png', '.webp')):
                        clean_name += '.jpg'
                filepath = os.path.join(SAMPLE_FOLDER, clean_name)
                if not os.path.exists(filepath): return jsonify({'success': False, 'error': 'File tidak ditemukan.'}), 404
                image_url = f'/static/samples/{clean_name}'
            elif image_data:
                header, encoded = image_data.split(',', 1) if ',' in image_data else ('', image_data)
                file_bytes = base64.b64decode(encoded)
                filename = f'{uuid.uuid4().hex}.jpg'
                filepath = os.path.join(UPLOAD_FOLDER, filename)
                with open(filepath, 'wb') as f: f.write(file_bytes)
                is_temp = True
                image_url = f'/uploads/{filename}'
            else: return jsonify({'success': False, 'error': 'Gambar tidak ditemukan.'}), 400
        elif 'gambar' in request.files or 'file' in request.files:
            file = request.files.get('gambar') or request.files.get('file')
            if not file or file.filename == '': return jsonify({'success': False, 'error': 'File tidak dipilih.'}), 400
            ekstensi = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else 'jpg'
            filename = f'{uuid.uuid4().hex}.{ekstensi}'
            filepath = os.path.join(UPLOAD_FOLDER, filename)
            file.save(filepath)
            is_temp = True
            image_url = f'/uploads/{filename}'
        elif request.form.get('sample'):
            clean_name = secure_filename(request.form.get('sample'))
            if not clean_name.endswith(('.jpg', '.jpeg', '.png', '.webp')):
                clean_name += '.jpg'
            filepath = os.path.join(SAMPLE_FOLDER, clean_name)
            if not os.path.exists(filepath): return jsonify({'success': False, 'error': 'File sampel tidak ada.'}), 404
            image_url = f'/static/samples/{clean_name}'
        else: return jsonify({'success': False, 'error': 'Format tidak dikenal.'}), 400
        results = model.predict(source=filepath, imgsz=224, verbose=False)
        result = results[0]
        class_id = int(result.probs.top1)
        conf_val = float(result.probs.top1conf) * 100
        nama_kelas = result.names[class_id]
        confidence = round(conf_val, 1)
        prediksi = 'Sampah Tidak Terdeteksi / Ragu-ragu' if confidence < CONFIDENCE_THRESHOLD else TERJEMAHAN.get(nama_kelas.lower(), nama_kelas.title())
        saran = SARAN.get(prediksi, 'Periksa kategori sampah.')
        sumber = 'Sampel' if request.is_json and request.get_json().get('sample') else 'Unggah'

        simpan_riwayat(
            image_url,
            prediksi,
            confidence,
            saran,
            sumber
        )

        return jsonify({
            'success': True,
            'class': prediksi,
            'label': prediksi,
            'confidence': confidence,
            'saran': saran,
            'image_url': image_url
        })
    except Exception as e:
        if is_temp and filepath and os.path.exists(filepath):
            os.remove(filepath)

        return jsonify({
            'success': False,
            'error': 'Gagal memproses gambar.'
        }), 500
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)   
@app.route('/api/admin/dashboard', methods=['GET'])
@login_required 
def admin_dashboard():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Total seluruh deteksi
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM riwayat_deteksi
    """)
    total_deteksi = cursor.fetchone()['total']

    # Jumlah deteksi berdasarkan kategori
    cursor.execute("""
        SELECT nama_sampah, COUNT(*) AS jumlah
        FROM riwayat_deteksi
        GROUP BY nama_sampah
        ORDER BY jumlah DESC
    """)
    kategori = [
        dict(row) for row in cursor.fetchall()
    ]

    # Aktivitas deteksi 7 hari terakhir
    cursor.execute("""
        SELECT
            DATE(created_at) AS tanggal,
            COUNT(*) AS jumlah
        FROM riwayat_deteksi
        WHERE DATE(created_at) >= DATE('now', '-6 days', 'localtime')
        GROUP BY DATE(created_at)
        ORDER BY tanggal ASC
    """)
    aktivitas = [
        dict(row) for row in cursor.fetchall()
    ]

    # Lima deteksi terbaru
    cursor.execute("""
        SELECT *
        FROM riwayat_deteksi
        ORDER BY id DESC
        LIMIT 5
    """)
    terbaru = [
        dict(row) for row in cursor.fetchall()
    ]

    conn.close()

    return jsonify({
        'success': True,
        'total_deteksi': total_deteksi,
        'kategori': kategori,
        'aktivitas_7_hari': aktivitas,
        'deteksi_terbaru': terbaru
    })

# ==========================================
# API ADMIN - RIWAYAT DETEKSI
# ==========================================

@app.route('/api/admin/riwayat', methods=['GET'])
@login_required
def admin_riwayat():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Parameter pencarian dan filter
    keyword = request.args.get('search', '').strip()
    kategori = request.args.get('kategori', '').strip()

    try:
        page = max(1, int(request.args.get('page', 1)))
        limit = min(100, max(1, int(request.args.get('limit', 10))))
    except ValueError:
        conn.close()
        return jsonify({
            'success': False,
            'error': 'Parameter halaman atau limit tidak valid.'
        }), 400

    offset = (page - 1) * limit

    # Kondisi pencarian
    conditions = []
    params = []

    if keyword:
        conditions.append(
            "(nama_sampah LIKE ? OR sumber LIKE ?)"
        )
        params.extend([
            f'%{keyword}%',
            f'%{keyword}%'
        ])

    if kategori:
        conditions.append("nama_sampah = ?")
        params.append(kategori)

    where_clause = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    # Menghitung total data sesuai filter
    cursor.execute(f"""
        SELECT COUNT(*) AS total
        FROM riwayat_deteksi
        {where_clause}
    """, params)

    total_data = cursor.fetchone()['total']

    # Mengambil data riwayat
    cursor.execute(f"""
        SELECT *
        FROM riwayat_deteksi
        {where_clause}
        ORDER BY id DESC
        LIMIT ? OFFSET ?
    """, params + [limit, offset])

    riwayat = [
        dict(row) for row in cursor.fetchall()
    ]

    conn.close()

    return jsonify({
        'success': True,
        'data': riwayat,
        'pagination': {
            'page': page,
            'limit': limit,
            'total_data': total_data,
            'total_halaman': (total_data + limit - 1) // limit
        }
    })


def hitung_dataset():
    dataset_path = os.path.join(BASE_DIR, 'dataset_split')
    hasil = {
        'train': 0,
        'val': 0,
        'test': 0,
        'total': 0,
        'per_kelas': {}
    }

    for split in ['train', 'val', 'test']:
        split_path = os.path.join(dataset_path, split)

        if not os.path.isdir(split_path):
            continue

        for kelas in os.listdir(split_path):
            kelas_path = os.path.join(split_path, kelas)

            if not os.path.isdir(kelas_path):
                continue

            jumlah = sum(
                1 for nama in os.listdir(kelas_path)
                if nama.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))
            )

            hasil['per_kelas'][kelas] = (
                hasil['per_kelas'].get(kelas, 0) + jumlah
            )
            hasil[split] += jumlah

    hasil['total'] = hasil['train'] + hasil['val'] + hasil['test']
    return hasil


@app.route('/api/admin/dataset', methods=['GET'])
@login_required
def admin_dataset_api():
    ukuran_model = (
        round(os.path.getsize(MODEL_PATH) / (1024 * 1024), 2)
        if os.path.isfile(MODEL_PATH) else 0
    )

    dataset = hitung_dataset()

    return jsonify({
        'success': True,
        'model': {
            'nama': 'YOLOv8n-Classification',
            'file': 'best.pt',
            'status': 'Aktif' if model is not None else 'Tidak tersedia',
            'ukuran_mb': ukuran_model,
            'input_size': 224,
            'confidence_threshold': CONFIDENCE_THRESHOLD
        },
        'kelas': [
            'Kardus',
            'Kaca',
            'Logam',
            'Kertas',
            'Plastik'
        ],
        'dataset': dataset,
        'evaluasi': {
            'akurasi': 90.53,
            'jumlah_data_uji': 243
        }
    })

if __name__ == '__main__':
    init_database()

    import sys

    if len(sys.argv) > 1 and sys.argv[1] == 'create-admin':
        create_admin()
    else:
        app.run(debug=True, port=5000)