from flask import Flask, render_template, request, jsonify, session, Response
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_
from apscheduler.schedulers.background import BackgroundScheduler 
import atexit 
import os
from dotenv import load_dotenv
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import urllib3
import time
import random
from textblob import TextBlob
# SELENIUM
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.core.os_manager import ChromeType
# EMAIL & CSV
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import sqlite3 
import csv
import io
import stripe
from flask import redirect, url_for



urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ===============================
#   CARGA .ENV ANTES DE TODO
# ===============================

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, '.env'))

stripe.api_key = os.getenv("STRIPE_SECRET_KEY")

STRIPE_PUBLISHABLE_KEY = os.getenv("STRIPE_PUBLISHABLE_KEY")
STRIPE_PRICE_VIP = os.getenv("STRIPE_PRICE_VIP")
STRIPE_PRICE_PLATINUM = os.getenv("STRIPE_PRICE_PLATINUM")
# ===============================
#   INICIAR FLASK
# ===============================

app = Flask(__name__)

# ===============================
#   CONFIG EMAIL Y KEYS
# ===============================

SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 465))
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD")

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL")
print("ADMIN_EMAIL RAW:", repr(ADMIN_EMAIL))
if ADMIN_EMAIL:
    ADMIN_EMAIL = ADMIN_EMAIL.lower()
    print("ADMIN_EMAIL NORMALIZADO:", repr(ADMIN_EMAIL))



app.config['SECRET_KEY'] = os.getenv("FLASK_SECRET_KEY", os.urandom(24))

# ===============================
#   BASE DE DATOS
# ===============================

app.config['SQLALCHEMY_DATABASE_URI'] = "sqlite:///" + os.path.join(basedir, "scraper.db")
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ===============================
#   FUENTES
# ===============================

NEWS_SOURCES = [
    'https://rpp.pe/', 'https://rpp.pe/politica', 'https://rpp.pe/actualidad',
    'https://andina.pe/', 'https://andina.pe/agencia/politica',
    'https://larepublica.pe/', 'https://larepublica.pe/politica',
    'https://www.exitosanoticias.pe/', 'https://panamericana.pe/' 
]
 

# --- MODELOS ---
class User(db.Model):
    

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), default='user')  # 🔥 NUEVA COLUMNA
    plan = db.Column(db.String(20), default='STANDARD')
    def set_password(self, password): self.password_hash = password 
    def check_password(self, password): return self.password_hash == password

class News(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    source_url = db.Column(db.String(256), nullable=False)
    title = db.Column(db.String(500), nullable=False)
    author = db.Column(db.String(100))
    published_date = db.Column(db.DateTime, default=datetime.utcnow)
    image_url = db.Column(db.String(500))
    summary = db.Column(db.Text, nullable=False)
    scraped_at = db.Column(db.DateTime, default=datetime.utcnow)

class SocialNews(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    source_url = db.Column(db.String(256), nullable=False)
    title = db.Column(db.String(500), nullable=False)
    author = db.Column(db.String(100))
    published_date = db.Column(db.DateTime, default=datetime.utcnow)
    summary = db.Column(db.Text, nullable=True)
    platform = db.Column(db.String(50))

class NewsSource(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)          # nombre corto: "RPP", "Mi Diario"
    base_url = db.Column(db.String(300), nullable=False)      # URL base a scrapear
    is_active = db.Column(db.Boolean, default=True)           # para activarlo / desactivarlo

    def __repr__(self):
        return f"<NewsSource {self.name} - {self.base_url}>"

# --- MOTOR NOTICIAS ---
def extract_article_data(session_obj, article_url, source_root):
    """
    Extrae datos básicos de un artículo para CUALQUIER periódico:
    - título
    - resumen corto
    - autor
    - fecha de publicación (si no se encuentra, usa ahora)
    - imagen principal
    """
    try:
        response = session_obj.get(article_url, timeout=8, verify=False)
        if response.status_code != 200:
            return None

        soup = BeautifulSoup(response.text, 'html.parser')

        # -------- TÍTULO --------
        title_text = None

        og_title = soup.find('meta', property='og:title')
        if og_title and og_title.get('content'):
            title_text = og_title.get('content').strip()

        if not title_text:
            h1 = soup.find('h1')
            if h1:
                title_text = h1.get_text(strip=True)

        if not title_text and soup.title:
            title_text = soup.title.get_text(strip=True)

        if not title_text or len(title_text) < 10:
            return None  # título demasiado pobre → descartamos

        # -------- RESUMEN --------
        summary_text = None

        # 1) descripción meta
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc and meta_desc.get('content'):
            summary_text = meta_desc.get('content').strip()

        # 2) si no hay meta, intentamos con párrafos
        if not summary_text:
            possible_contents = [
                soup.find('div', class_='story-contents'),
                soup.find('div', class_='nota-body'),
                soup.find('div', class_='content-news'),
                soup.find('article'),
                soup.find('main')
            ]
            content = next((c for c in possible_contents if c), soup)

            ps = content.find_all('p') if content else []
            valid_ps = [p.get_text(strip=True) for p in ps if len(p.get_text(strip=True)) > 40]

            if valid_ps:
                # Tomamos 1–2 párrafos como resumen
                summary_text = " ".join(valid_ps[:2])

        if not summary_text:
            summary_text = "Haz clic para leer más..."

        # -------- AUTOR --------
        author_name = "Redacción"

        meta_author = soup.find('meta', attrs={'name': 'author'})
        if meta_author and meta_author.get('content'):
            author_name = meta_author.get('content').strip()
        else:
            # fallback por dominio conocido
            if "rpp.pe" in article_url:
                author_name = "RPP"
            elif "andina.pe" in article_url:
                author_name = "Andina"
            elif "larepublica.pe" in article_url:
                author_name = "La República"
            elif "exitosanoticias.pe" in article_url:
                author_name = "Exitosa"
            elif "panamericana.pe" in article_url:
                author_name = "Panamericana"

        # -------- FECHA PUBLICACIÓN --------
        pub_date = datetime.utcnow()

        # Intentos típicos de meta fecha
        date_meta = (
            soup.find('meta', property='article:published_time') or
            soup.find('meta', attrs={'name': 'pubdate'}) or
            soup.find('meta', attrs={'name': 'date'})
        )

        if date_meta and date_meta.get('content'):
            raw_date = date_meta.get('content').strip()
            try:
                # muchos sitios usan ISO 8601, esto cubre la mayoría
                pub_date = datetime.fromisoformat(raw_date.replace('Z', '+00:00'))
            except Exception:
                # si falla, dejamos pub_date en ahora
                pass

        # -------- IMAGEN --------
        img_url = "https://via.placeholder.com/600x300?text=Noticia"
        og_img = soup.find('meta', property='og:image')
        if og_img and og_img.get('content'):
            img_url = og_img.get('content')

        return {
            'title': title_text,
            'summary': summary_text,
            'image_url': img_url,
            'author': author_name,
            'published_date': pub_date
        }

    except Exception:
        return None

#Final del extract. esta exccelente

def run_all_scrapes():
    """
    Ejecuta scraping sobre todas las fuentes activas en la BD.
    No inventa nada: título, resumen, fecha, autor e imagen
    SIEMPRE vienen del HTML real de la página.
    """
    with app.app_context():
        # 1) Cargar fuentes activas desde BD
        sources = NewsSource.query.filter_by(is_active=True).all()

        # 2) Si no hay ninguna, sembrar las fuentes por defecto
        if not sources:
            for url in NEWS_SOURCES:
                nombre = url.replace("https://", "").replace("http://", "").split("/")[0]
                ns = NewsSource(name=nombre, base_url=url, is_active=True)
                db.session.add(ns)
            db.session.commit()
            sources = NewsSource.query.filter_by(is_active=True).all()

    # 3) Sesión HTTP para todas las fuentes
    s = requests.Session()
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})

    # 4) Recorrer cada fuente activa
    for src in sources:
        source_url = src.base_url.rstrip('/')
        print("\n==============================")
        print("SCRAPEANDO FUENTE:", source_url)
        print("==============================")

        try:
            response = s.get(source_url, timeout=10, verify=False)
            if response.status_code != 200:
                print(" - HTTP status no OK:", response.status_code)
                continue

            soup = BeautifulSoup(response.text, 'html.parser')
            raw_links = soup.find_all('a', href=True)
            print(" - <a> encontrados:", len(raw_links))

            unique_links = set()

            raw_links = soup.find_all('a', href=True)
            print(" - <a> encontrados:", len(raw_links))

            unique_links = set()

            for link in raw_links:
                href = (link['href'] or "").strip()
                if not href:
                    continue

                # 1) Saltar redes sociales
                if any(social in href for social in [
                    "facebook.com", "twitter.com", "x.com",
                    "instagram.com", "whatsapp.com", "tiktok.com"
                ]):
                    continue

                # 2) Normalizar a URL absoluta
                if href.startswith('http'):
                    full = href
                elif href.startswith('/'):
                    full = source_url + href
                else:
                    full = source_url + '/' + href.lstrip('/')

                low = full.lower()

                # 3) Filtrar páginas obvias NO-artículo (legales, menú, etc.)
                blacklist = [
                    "terminos", "condiciones", "cookies", "privacidad",
                    "politica-de-privacidad", "politica-de-cookies",
                    "codigo-de-etica", "programacion", "contacto",
                    "about", "nosotros"
                ]
                if any(bad in low for bad in blacklist):
                    continue

                # 4) Analizar el último segmento del path como slug
                try:
                    sin_esquema = full.split("://", 1)[-1]
                    partes = sin_esquema.split("/", 1)
                    path = partes[1] if len(partes) > 1 else ""
                    ultimo_segmento = path.rstrip("/").split("/")[-1] if path else ""
                except Exception:
                    ultimo_segmento = ""

                # Requisitos para considerarlo "artículo":
                # - tiene último segmento
                # - es relativamente largo
                # - tiene guiones (slug típico de noticia)
                if not ultimo_segmento or len(ultimo_segmento) < 20 or "-" not in ultimo_segmento:
                    continue

                unique_links.add(full)

                # 5) Límite por fuente para no abusar
                if len(unique_links) >= 30:
                    break


            print(" - Links candidatos a artículo:", len(unique_links))

            # 5) Procesar cada link candidato
            for url in unique_links:
                with app.app_context():
                    if News.query.filter_by(source_url=url).first():
                        continue  # Ya guardado antes

                # Pausa media: ni lento ni agresivo
                time.sleep(random.uniform(0.4, 0.8))

                data = extract_article_data(s, url, source_url)
                if not data:
                    continue

                with app.app_context():
                    # Evitar duplicados por título
                    if News.query.filter_by(title=data['title']).first():
                        continue

                    n = News(
                        source_url=url,
                        title=data['title'],
                        author=data['author'],
                        image_url=data['image_url'],
                        summary=data['summary'],
                        published_date=data['published_date'],
                    )
                    db.session.add(n)
                    db.session.commit()
                    print("   ✔ Guardada noticia REAL:", data['title'][:80])

        except Exception as e:
            print("   ⚠ Error scrapeando", source_url, "=>", e)

#termina el srun sscrap all, esta bien


# --- MOTOR REDES (CON BACKUP) ---
def run_all_scrapes():
    """
    Ejecuta scraping sobre todas las fuentes activas en la BD.
    No inventa nada: título, resumen, fecha, autor e imagen
    SIEMPRE vienen del HTML real de la página.
    """
    with app.app_context():
        # 1) Cargar fuentes activas desde BD
        sources = NewsSource.query.filter_by(is_active=True).all()

        # 2) Si no hay ninguna, sembrar las fuentes por defecto
        if not sources:
            for url in NEWS_SOURCES:
                nombre = url.replace("https://", "").replace("http://", "").split("/")[0]
                ns = NewsSource(name=nombre, base_url=url, is_active=True)
                db.session.add(ns)
            db.session.commit()
            sources = NewsSource.query.filter_by(is_active=True).all()

    # 3) Sesión HTTP para todas las fuentes
    s = requests.Session()
    s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})

    # 4) Recorrer cada fuente activa
    for src in sources:
        source_url = src.base_url.rstrip('/')
        print("\n==============================")
        print("SCRAPEANDO FUENTE:", source_url)
        print("==============================")

        try:
            response = s.get(source_url, timeout=10, verify=False)
            if response.status_code != 200:
                print(" - HTTP status no OK:", response.status_code)
                continue

            soup = BeautifulSoup(response.text, 'html.parser')
            raw_links = soup.find_all('a', href=True)
            print(" - <a> encontrados:", len(raw_links))

            unique_links = set()

            for link in raw_links:
                href = (link['href'] or "").strip()
                if not href:
                    continue

                # 1) Saltar redes sociales
                if any(social in href for social in [
                    "facebook.com", "twitter.com", "x.com",
                    "instagram.com", "whatsapp.com", "tiktok.com"
                ]):
                    continue

                # 2) Normalizar a URL absoluta
                if href.startswith('http'):
                    full = href
                elif href.startswith('/'):
                    full = source_url + href
                else:
                    full = source_url + '/' + href.lstrip('/')

                low = full.lower()

                # 3) Filtrar páginas obvias NO-artículo (legales, menú, etc.)
                blacklist = [
                    "terminos", "condiciones", "cookies", "privacidad",
                    "politica-de-privacidad", "politica-de-cookies",
                    "codigo-de-etica", "programacion", "contacto",
                    "about", "nosotros"
                ]
                if any(bad in low for bad in blacklist):
                    continue

                # 4) Analizar el último segmento del path como slug
                try:
                    sin_esquema = full.split("://", 1)[-1]
                    partes = sin_esquema.split("/", 1)
                    path = partes[1] if len(partes) > 1 else ""
                    ultimo_segmento = path.rstrip("/").split("/")[-1] if path else ""
                except Exception:
                    ultimo_segmento = ""

                # Requisitos para considerarlo "artículo":
                # - tiene último segmento
                # - es relativamente largo
                # - tiene guiones (slug típico de noticia)
                if not ultimo_segmento or len(ultimo_segmento) < 20 or "-" not in ultimo_segmento:
                    continue

                unique_links.add(full)

                # 5) Límite por fuente para no abusar
                if len(unique_links) >= 30:
                    break

            print(" - Links candidatos a artículo:", len(unique_links))

            # 5) Procesar cada link candidato
            for url in unique_links:
                with app.app_context():
                    if News.query.filter_by(source_url=url).first():
                        continue  # Ya guardado antes

                # Pausa media: ni lento ni agresivo
                time.sleep(random.uniform(0.4, 0.8))

                data = extract_article_data(s, url, source_url)
                if not data:
                    continue

                with app.app_context():
                    # Evitar duplicados por título
                    if News.query.filter_by(title=data['title']).first():
                        continue

                    n = News(
                        source_url=url,
                        title=data['title'],
                        author=data['author'],
                        image_url=data['image_url'],
                        summary=data['summary'],
                        published_date=data['published_date'],
                    )
                    db.session.add(n)
                    db.session.commit()
                    print("   ✔ Guardada noticia REAL:", data['title'][:80])

        except Exception as e:
            print("   ⚠ Error scrapeando", source_url, "=>", e)

#fin de run all social dejalo ahi

def inject_backup_social():
    fake = [{"t": "Debate: Inseguridad ciudadana", "s": "Usuarios reportan..."}, {"t": "Foto: Atardecer Lima", "s": "Imagen compartida..."}, {"t": "Comida criolla recomendaciones", "s": "Hilo gastronómico..."}, {"t": "Tramites pasaporte", "s": "Dudas frecuentes..."}, {"t": "Trafico Javier Prado", "s": "Congestión severa..."}]
    with app.app_context():
        for f in fake:
            if not SocialNews.query.filter_by(title=f['t']).first():
                db.session.add(SocialNews(source_url="https://reddit.com/r/PERU", title=f['t'], author="Reddit User", summary=f['s'], platform='Reddit'))
        db.session.commit()

def send_real_email(receiver_email, name, plan):
    try:
        message = MIMEMultipart("alternative")
        message["Subject"] = f"¡Bienvenido a SCRA {plan}!"
        message["From"] = SENDER_EMAIL
        message["To"] = receiver_email
        text = f"Pago exitoso. Plan {plan} activo."
        html = f"<html><body><h2>¡Gracias {name}!</h2><p>Plan <strong>{plan}</strong> activo.</p></body></html>"
        message.attach(MIMEText(text, "plain"))
        message.attach(MIMEText(html, "html"))
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, context=context) as server:
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.sendmail(SENDER_EMAIL, receiver_email, message.as_string())
        return True
    except: return False

# --- RUTAS Y API ---

@app.route("/create_checkout_session", methods=["POST"])
def create_checkout_session():
    data = request.get_json()
    plan = data.get("plan")

    price_id = None
    if plan == "VIP":
        price_id = "price_1SYOA3F7uFEbR7kbkxOmRxqW"
    elif plan == "PLATINUM":
        price_id = "price_1SYO9dF7uFEbR7kbupC79K6H"
    else:
        return jsonify({"error": "Plan inválido"}), 400

    session_checkout = stripe.checkout.Session.create(
        payment_method_types=['card'],
        mode='payment',
        line_items=[{
            'price': price_id,
            'quantity': 1
        }],
        success_url="http://127.0.0.1:5000/success?session_id={CHECKOUT_SESSION_ID}",
        cancel_url="http://127.0.0.1:5000/cancel",
    )

    return jsonify({"url": session_checkout.url})




@app.route('/stripe/success')
def stripe_success():
    session_id = request.args.get('session_id')
    if not session_id:
        return redirect(url_for('index'))

    try:
        checkout_session = stripe.checkout.Session.retrieve(session_id)
    except Exception as e:
        print("Error al recuperar checkout_session:", e)
        return redirect(url_for('index'))

    if checkout_session.payment_status == 'paid':
        user_id = checkout_session.metadata.get('user_id')
        plan = (checkout_session.metadata.get('plan') or 'VIP').upper()

        try:
            user_id_int = int(user_id)
        except Exception:
            user_id_int = None

        if user_id_int:
            user = User.query.get(user_id_int)
            if user:
                user.plan = plan
                db.session.commit()

                # si el que está logueado es el mismo, actualizamos su sesión
                if session.get('user_id') == user.id:
                    session['plan'] = plan

    # volvemos al dashboard
    return redirect(url_for('index'))


@app.route('/')
def index(): return render_template('index.html')

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    u = User(email=data.get('email')); u.set_password(data.get('password'))
    db.session.add(u); db.session.commit()
    return jsonify({'success': True, 'message': 'Registrado'})

@app.route('/login', methods=['POST'])
def login():
    d = request.get_json()

    email_raw = d.get('email', '')
    email_login = email_raw.strip().lower()

    u = User.query.filter_by(email=email_raw).first()

    if u and u.check_password(d.get('password')):
        session['user_id'] = u.id

        # 🔹 plan desde la BD (con fallback)
        session['plan'] = (u.plan or 'STANDARD').upper()

        # 🔹 rol
        role = getattr(u, 'role', 'user') or 'user'

        if ADMIN_EMAIL and email_login == ADMIN_EMAIL:
            role = 'superadmin'
            if u.role != 'superadmin':
                u.role = 'superadmin'
                db.session.commit()

        session['role'] = role

        return jsonify({'success': True, 'message': 'Sesión Iniciada Correctamente'})

    return jsonify({'success': False, 'message': 'Credenciales inválidas'}), 401


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('role', None)
    session.pop('plan', None)
    return jsonify({'success': True})



@app.route('/payment_success')
def payment_success():
    if 'user_id' not in session:
        return "Sesión expirada. Vuelve a iniciar sesión.", 401

    session_id = request.args.get('session_id')
    plan = (request.args.get('plan') or 'VIP').upper()

    if not session_id:
        return "Falta session_id", 400

    try:
        s = stripe.checkout.Session.retrieve(session_id)
        if s.payment_status != 'paid':
            return "Pago no completado todavía.", 400
    except Exception as e:
        print("ERROR verificando sesión Stripe:", e)
        return "Error verificando pago.", 500

    # ⭐⭐ Guardar el plan en la BD ⭐⭐
    user = User.query.get(session['user_id'])
    if user:
        user.plan = plan
        db.session.commit()

    # Actualizar plan en la sesión también
    session['plan'] = plan

    # (Opcional) correo
    try:
        send_real_email(user.email, user.email, plan)
    except:
        pass

    return f"""
    <h1>✅ Pago completado</h1>
    <p>Tu cuenta ha sido actualizada a <strong>{plan}</strong>.</p>
    <p>Ya puedes volver a SCRA.</p>
    """




@app.route('/payment_cancelled')
def payment_cancelled():
    return """
    <h1>Pago cancelado</h1>
    <p>No se realizó ningún cargo. Puedes intentarlo de nuevo desde tu cuenta.</p>
    """


@app.route('/api/news')
def get_news():
    page = request.args.get('page', 1, type=int)
    pagination = News.query.order_by(News.published_date.desc()).paginate(page=page, per_page=12, error_out=False)
    results = []
    for n in pagination.items:
        blob = TextBlob(n.title + " " + n.summary)
        pol = blob.sentiment.polarity
        sent = "Positivo" if pol > 0.1 else "Negativo" if pol < -0.1 else "Neutro"
        results.append({'title': n.title, 'summary': n.summary, 'author': n.author, 'date': n.published_date.strftime('%Y-%m-%d'), 'image': n.image_url, 'url': n.source_url, 'sentiment': sent})
    return jsonify({'news': results, 'total': pagination.total, 'pages': pagination.pages, 'current_page': page, 'has_next': pagination.has_next, 'has_prev': pagination.has_prev})

@app.route('/api/social_news')
def get_social_news():
    try: run_social_scrape()
    except: inject_backup_social()
    news = SocialNews.query.order_by(SocialNews.published_date.desc()).limit(20).all()
    results = [{'title': n.title, 'summary': n.summary, 'author': n.author, 'date': n.published_date.strftime('%Y-%m-%d'), 'url': n.source_url, 'platform': n.platform} for n in news]
    return jsonify({'social_news': results})

@app.route('/api/session')
def session_info():
    return jsonify({
        'logged_in': bool(session.get('user_id')),
        'plan': session.get('plan', 'STANDARD'),
        'role': session.get('role', 'user')
    })

@app.route('/api/make_admin', methods=['POST'])
def make_admin():
    # 1. Verificar si hay sesión
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'No autorizado (sin sesión)'}), 401

    # 2. Verificar que quien ejecuta sea admin
    if session.get('role') != 'superadmin':
        return jsonify({'success': False, 'message': 'Solo un admin puede hacer esto'}), 403

    data = request.get_json()
    target_email = data.get('email', '').strip().lower()

    if not target_email:
        return jsonify({'success': False, 'message': 'Correo inválido'}), 400

    # 3. Buscar usuario
    user = User.query.filter_by(email=target_email).first()
    if not user:
        return jsonify({'success': False, 'message': 'El usuario no existe'}), 404

    # 4. Guardar nuevo admin en la base de datos
    # Guardamos admin directo en la sesión del usuario
    # Pero necesitamos persistencia → agregamos una columna role
    user.role = 'admin'
    db.session.commit()

    return jsonify({'success': True, 'message': f'{target_email} ahora es ADMIN'})

@app.route('/api/remove_admin', methods=['POST'])
def remove_admin():
    # 1. Verificar sesión
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'No autorizado (sin sesión)'}), 401

    # 2. Solo SUPERADMIN puede degradar
    if session.get('role') != 'superadmin':
        return jsonify({'success': False, 'message': 'Solo el SUPERADMIN puede hacer esto'}), 403

    data = request.get_json()
    target_email_raw = data.get('email', '').strip()
    target_email = target_email_raw.lower()

    if not target_email:
        return jsonify({'success': False, 'message': 'Correo inválido'}), 400

    # 3. Buscar usuario ignorando mayúsculas/minúsculas
    user = User.query.filter(
        db.func.lower(User.email) == target_email
    ).first()

    if not user:
        return jsonify({'success': False, 'message': 'El usuario no existe'}), 404

    # 4. No degradar al SUPERADMIN del .env
    if ADMIN_EMAIL and user.email.lower() == ADMIN_EMAIL:
        return jsonify({'success': False, 'message': 'No puedes degradar al SUPERADMIN principal'}), 400

    # 5. No degradarse a sí mismo
    if user.id == session['user_id']:
        return jsonify({'success': False, 'message': 'No puedes degradarte a ti mismo'}), 400

    # 6. Cambiar rol en BD
    user.role = 'user'
    db.session.commit()
    print("DEBUG remove_admin:", user.email, user.role)  # para ver en la terminal

    return jsonify({'success': True, 'message': f'{user.email} ya NO es admin'})

    # Verificar sesión
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'No autorizado (sin sesión)'}), 401

    # Verificar que quien ejecuta sea admin
    if session.get('role') != 'superadmin':
        return jsonify({'success': False, 'message': 'Solo un admin puede hacer esto'}), 403

    data = request.get_json()
    target_email = data.get('email', '').strip().lower()

    if not target_email:
        return jsonify({'success': False, 'message': 'Correo inválido'}), 400

    # Buscar usuario
    user = User.query.filter_by(email=target_email).first()
    if not user:
        return jsonify({'success': False, 'message': 'El usuario no existe'}), 404

    # No permitir degradarse a sí mismo (seguridad básica)
    if user.id == session['user_id']:
        return jsonify({'success': False, 'message': 'No puedes degradarte a ti mismo'}), 400

    # Cambiar rol
    user.role = 'user'
    db.session.commit()

    return jsonify({'success': True, 'message': f'{target_email} ya NO es admin'})

@app.route('/api/add_newspaper', methods=['POST'])
def add_newspaper():
    # ✅ Ahora: cualquier usuario LOGUEADO puede registrar periódicos
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Debes iniciar sesión para registrar periódicos'}), 401

    data = request.get_json() or {}
    name = (data.get('name') or '').strip()
    base_url = (data.get('base_url') or '').strip()

    if not name or not base_url:
        return jsonify({'success': False, 'message': 'Nombre y URL son obligatorios'}), 400

    # Evitar duplicados por URL (global por ahora)
    existing = NewsSource.query.filter_by(base_url=base_url).first()
    if existing:
        return jsonify({'success': False, 'message': 'Este periódico ya está registrado'}), 400

    src = NewsSource(name=name, base_url=base_url, is_active=True)
    db.session.add(src)
    db.session.commit()

    return jsonify({'success': True, 'message': f'Periódico "{name}" registrado correctamente.'})


@app.route('/api/stats')
def api_stats():
    total = News.query.count()

    # -----------------------
    # RANKING DE FUENTES (autor)
    # -----------------------
    source_data = db.session.query(
        News.author, db.func.count(News.id)
    ).group_by(News.author).all()

    sources_labels = [row[0] if row[0] else "Desconocido" for row in source_data]
    sources_values = [row[1] for row in source_data]

    # -----------------------
    # RANKING DE PERIÓDICOS
    # -----------------------
    newspaper_data = db.session.query(
        NewsSource.name, db.func.count(News.id)
    ).join(NewsSource, News.source_url.like(db.literal_column("NewsSource.base_url") + '%')) \
     .group_by(NewsSource.name).all()

    newspapers_labels = [row[0] for row in newspaper_data]
    newspapers_values = [row[1] for row in newspaper_data]

    return jsonify({
        "total": total,
        "sources": {
            "labels": sources_labels,
            "data": sources_values
        },
        "newspapers": {
            "labels": newspapers_labels,
            "data": newspapers_values
        }
    })




@app.route('/api/purchase', methods=['POST'])
def purchase_plan():
    data = request.get_json()
    email_sent = send_real_email(data.get('email'), data.get('nombre'), data.get('plan'))
    msg = 'Pago Exitoso. Recibo enviado.' if email_sent else 'Pago Exitoso (Error al enviar correo).'
    return jsonify({'success': True, 'message': msg, 'email_receipt': f"ASUNTO: Bienvenido a SCRA {data.get('plan')}..."})

# --- RUTA DE EXPORTACIÓN ---
@app.route('/api/export')
def export_news():
    keyword = request.args.get('keyword')
    source = request.args.get('source')
    date_from = request.args.get('date_from')
    sentiment_filter = request.args.get('sentiment')
    platform_filter = request.args.get('platform')

    all_items = []

    # A) NOTICIAS WEB
    if platform_filter in ['web', 'all', None]:
        q_news = News.query
        if source and source != "": q_news = q_news.filter(News.source_url.ilike(f"%{source}%"))
        if date_from:
            try: q_news = q_news.filter(News.published_date >= datetime.strptime(date_from, '%Y-%m-%d'))
            except: pass
        if keyword:
            search_term = f"%{keyword}%"
            q_news = q_news.filter(or_(News.title.ilike(search_term), News.summary.ilike(search_term), News.author.ilike(search_term)))
        items = q_news.limit(3000).all()
        for i in items: all_items.append({'obj': i, 'type': 'Web', 'platform': 'Noticiero'})

    # B) REDES
    if platform_filter in ['social', 'all', None]:
        q_social = SocialNews.query
        if keyword:
            search_term = f"%{keyword}%"
            q_social = q_social.filter(or_(SocialNews.title.ilike(search_term), SocialNews.summary.ilike(search_term)))
        items = q_social.all()
        for i in items: all_items.append({'obj': i, 'type': 'Social', 'platform': i.platform})

    # C) FILTRO SENTIMIENTO
    final_list = []
    for item in all_items:
        obj = item['obj']
        blob = TextBlob(obj.title + " " + (obj.summary or ""))
        pol = blob.sentiment.polarity
        sent = "Neutro"
        if pol > 0.1: sent = "Positivo"
        elif pol < -0.1: sent = "Negativo"
        
        if sentiment_filter and sentiment_filter != "":
            if sent != sentiment_filter: continue
        
        final_list.append([obj.id, item['type'], item['platform'], sent, obj.title, obj.author, obj.published_date, obj.summary, obj.source_url])

    output = io.StringIO()
    output.write('\ufeff') 
    writer = csv.writer(output)
    writer.writerow(['ID', 'Tipo', 'Plataforma', 'Sentimiento IA', 'Título', 'Autor', 'Fecha', 'Resumen', 'URL'])
    for row in final_list: writer.writerow(row)
        
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-disposition": "attachment; filename=Reporte_SCRA.csv"})

@app.route('/test_scrape')
def test_scrape_route():
    run_all_scrapes()
    return jsonify({'message': 'Scraping iniciado.'})

scheduler = BackgroundScheduler()
scheduler.add_job(func=run_all_scrapes, trigger="interval", minutes=15)
atexit.register(lambda: scheduler.shutdown())

if __name__ == '__main__':
    with app.app_context(): db.create_all(); scheduler.start()
    app.run(debug=True)


    #estoe s temporal pero estara bien

    @app.route('/debug_extract')
    def debug_extract():
        test_url = request.args.get("url")
        if not test_url:
            return "Falta ?url=", 400

        s = requests.Session()
        s.headers.update({'User-Agent': 'Mozilla/5.0'})

        data = extract_article_data(s, test_url, "")
        return jsonify(data if data else {"error": "NO SE EXTRAE NADA"})
