from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_mysqldb import MySQL
import MySQLdb.cursors
import re
import os
from werkzeug.utils import secure_filename
import uuid
import requests

app = Flask(__name__)
app.secret_key = 'tu_clave_secreta'

# -------------------- CONFIGURACIÓN MYSQL --------------------
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = 'XcuberoX'
app.config['MYSQL_DB'] = 'fiestas'

# -------------------- CONFIG ARCHIVOS --------------------
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads', 'servicios')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

mysql = MySQL(app)

# -------------------- FUNCIONES AUXILIARES --------------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_uploaded_file(file_storage):
    if not file_storage or file_storage.filename == '':
        return None
    if not allowed_file(file_storage.filename):
        return None
    filename = secure_filename(file_storage.filename)
    unique = f"{uuid.uuid4().hex}_{filename}"
    path = os.path.join(app.config['UPLOAD_FOLDER'], unique)
    file_storage.save(path)
    return '/' + path.replace('\\', '/')

def save_image_from_url(url):
    try:
        resp = requests.get(url, timeout=8)
        if resp.status_code != 200:
            return None
        content_type = resp.headers.get('Content-Type', '')
        if 'image' not in content_type:
            return None
        ext = content_type.split('/')[-1].split(';')[0]
        if ext not in ALLOWED_EXTENSIONS:
            ext = 'jpg'
        unique = f"{uuid.uuid4().hex}.{ext}"
        path = os.path.join(app.config['UPLOAD_FOLDER'], unique)
        with open(path, 'wb') as f:
            f.write(resp.content)
        return '/' + path.replace('\\', '/')
    except Exception as e:
        print("Error saving image from url:", e)
        return None

# -------------------- LOGIN --------------------
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST' and 'usuario' in request.form and 'contraseña' in request.form:
        usuario = request.form['usuario']
        contraseña = request.form['contraseña']
        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute('SELECT * FROM usuarios WHERE usuario = %s AND contraseña = %s', (usuario, contraseña,))
        cuenta = cursor.fetchone()
        cursor.close()
        if cuenta:
            session['loggedin'] = True
            session['id'] = cuenta['id']
            session['usuario'] = cuenta['usuario']
            return redirect(url_for('inicio'))
        else:
            flash('Usuario o contraseña incorrectos', 'danger')
    return render_template('login.html')

# -------------------- REGISTRO --------------------
@app.route('/registro', methods=['POST'])
def registro():
    if request.method == 'POST' and 'usuario' in request.form and 'contraseña' in request.form and 'correo' in request.form:
        usuario = request.form['usuario']
        contraseña = request.form['contraseña']
        correo = request.form['correo']

        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute('SELECT * FROM usuarios WHERE usuario = %s', (usuario,))
        cuenta = cursor.fetchone()

        if cuenta:
            flash('El usuario ya existe', 'warning')
        elif not re.match(r'[^@]+@[^@]+\.[^@]+', correo):
            flash('Correo inválido', 'warning')
        else:
            cursor.execute('INSERT INTO usuarios (usuario, correo, contraseña) VALUES (%s, %s, %s)', (usuario, correo, contraseña))
            mysql.connection.commit()
            flash('Registro exitoso 🎉', 'success')

        cursor.close()
    return redirect(url_for('login'))

# -------------------- INICIO --------------------
@app.route('/inicio')
def inicio():
    if 'loggedin' in session:
        return render_template('inicio.html', usuario=session['usuario'])
    return redirect(url_for('login'))

# -------------------- PERFIL --------------------
@app.route('/perfil', methods=['GET', 'POST'])
def perfil():
    if 'loggedin' not in session:
        return redirect(url_for('login'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    cursor.execute('''
        SELECT f.id, f.nombre AS fiesta_nombre, f.tipo,
               c.nombre AS comida_nombre, s.nombre AS salon_nombre,
               d.nombre AS dj_nombre, e.nombre AS entretenimiento_nombre, f.invitados
        FROM fiestas f
        LEFT JOIN comidas c ON f.comida_id = c.id
        LEFT JOIN salones s ON f.salon_id = s.id
        LEFT JOIN djs d ON f.dj_id = d.id
        LEFT JOIN entretenimientos e ON f.entretenimiento_id = e.id
        WHERE f.usuario_id = %s
    ''', (session['id'],))
    fiestas = cursor.fetchall()

    cursor.execute('SELECT * FROM salones')
    salones = cursor.fetchall()
    cursor.execute('SELECT * FROM comidas')
    comidas = cursor.fetchall()
    cursor.execute('SELECT * FROM djs')
    djs = cursor.fetchall()
    cursor.execute('SELECT * FROM entretenimientos')
    entretenimientos = cursor.fetchall()
    cursor.close()

    return render_template('perfil.html', fiestas=fiestas, salones=salones, comidas=comidas, djs=djs, entretenimientos=entretenimientos)

# -------------------- CHAT / RED SOCIAL --------------------
@app.route('/chat', methods=['GET', 'POST'])
def chat():
    if 'loggedin' not in session:
        return redirect(url_for('login'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # Si el usuario publica algo nuevo
    if request.method == 'POST':
        contenido = request.form.get('contenido')
        file = request.files.get('imagen')
        imagen_url = save_uploaded_file(file) if file and file.filename else None

        if contenido:
            cursor.execute(
                'INSERT INTO publicaciones (usuario_id, contenido, imagen_url) VALUES (%s, %s, %s)',
                (session['id'], contenido, imagen_url))
            mysql.connection.commit()
            flash('🪩 Publicación agregada con éxito', 'success')

        # ✅ Redirigir para evitar publicaciones duplicadas al recargar
        cursor.close()
        return redirect(url_for('chat'))

    # Mostrar todas las publicaciones (más recientes primero)
    cursor.execute('''
        SELECT p.id, p.contenido, p.imagen_url, p.fecha_publicacion, p.usuario_id,
               u.usuario, u.foto
        FROM publicaciones p
        JOIN usuarios u ON p.usuario_id = u.id
        ORDER BY p.fecha_publicacion DESC
    ''')
    publicaciones = cursor.fetchall()

    # Cargar comentarios
    for pub in publicaciones:
        cursor.execute('''
            SELECT c.comentario, c.fecha_comentario, u.usuario, u.foto
            FROM comentarios c
            JOIN usuarios u ON c.usuario_id = u.id
            WHERE c.publicacion_id = %s
            ORDER BY c.fecha_comentario ASC
        ''', (pub['id'],))
        pub['comentarios'] = cursor.fetchall()

    cursor.close()
    return render_template('chat.html', publicaciones=publicaciones, usuario=session['usuario'])

# -------------------- COMENTAR --------------------
@app.route('/comentar/<int:pub_id>', methods=['POST'])
def comentar(pub_id):
    if 'loggedin' not in session:
        return redirect(url_for('login'))

    comentario = request.form.get('comentario')
    if not comentario:
        flash('⚠️ El comentario no puede estar vacío', 'warning')
        return redirect(url_for('chat'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute('INSERT INTO comentarios (publicacion_id, usuario_id, comentario) VALUES (%s, %s, %s)',
                   (pub_id, session['id'], comentario))
    mysql.connection.commit()
    cursor.close()
    flash('💬 Comentario agregado', 'info')
    return redirect(url_for('chat'))

# -------------------- EDITAR PUBLICACIÓN --------------------
@app.route('/actualizar_publicacion/<int:id>', methods=['POST'])
def actualizar_publicacion(id):
    if 'loggedin' not in session:
        return redirect(url_for('login'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute('SELECT * FROM publicaciones WHERE id = %s AND usuario_id = %s', (id, session['id']))
    pub = cursor.fetchone()

    if not pub:
        cursor.close()
        flash('🚫 No puedes editar esta publicación.', 'danger')
        return redirect(url_for('chat'))

    contenido = request.form.get('contenido')
    file = request.files.get('imagen')
    imagen_url = save_uploaded_file(file) if file and file.filename else pub['imagen_url']

    cursor.execute('UPDATE publicaciones SET contenido = %s, imagen_url = %s WHERE id = %s',
                   (contenido, imagen_url, id))
    mysql.connection.commit()
    cursor.close()
    flash('✅ Publicación actualizada correctamente', 'success')
    return redirect(url_for('chat'))

# -------------------- ELIMINAR PUBLICACIÓN --------------------
@app.route('/eliminar_publicacion/<int:id>', methods=['POST'])
def eliminar_publicacion(id):
    if 'loggedin' not in session:
        return redirect(url_for('login'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute('SELECT * FROM publicaciones WHERE id = %s AND usuario_id = %s', (id, session['id']))
    pub = cursor.fetchone()

    if not pub:
        cursor.close()
        flash('🚫 No puedes eliminar esta publicación.', 'danger')
        return redirect(url_for('chat'))

    cursor.execute('DELETE FROM publicaciones WHERE id = %s', (id,))
    mysql.connection.commit()
    cursor.close()
    flash('🗑️ Publicación eliminada correctamente', 'info')
    return redirect(url_for('chat'))

# -------------------- LOGOUT --------------------
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# -------------------- MAIN --------------------
if __name__ == '__main__':
    app.run(debug=True)
