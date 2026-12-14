import os
from pathlib import Path
from urllib.parse import urlsplit

from flask import abort, jsonify, redirect, request, send_from_directory, url_for
from flask_login import current_user
from sqlalchemy.engine import URL
from superset.config import TALISMAN_CONFIG as DEFAULT_TALISMAN_CONFIG


SECRET_KEY = os.environ['SUPERSET_SECRET_KEY']
GUEST_TOKEN_JWT_SECRET = os.environ['SUPERSET_GUEST_SECRET']
GUEST_TOKEN_JWT_EXP_SECONDS = 300
SQLALCHEMY_DATABASE_URI = URL.create(
    'postgresql+psycopg2', username='superset',
    password=os.environ['SUPERSET_METADATA_PASSWORD'], host='metadata', database='superset',
).render_as_string(hide_password=False)
FEATURE_FLAGS = {'EMBEDDED_SUPERSET': True, 'DASHBOARD_RBAC': True}
GUEST_ROLE_NAME = 'Gamma'
ENABLE_PROXY_FIX = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
TALISMAN_ENABLED = True
PUBLIC_ORIGIN = os.environ['SUPERSET_PUBLIC_ORIGIN'].rstrip('/')
DASHBOARD_SLUG = 'seduc-atendimento-gestor'
WEB_DIR = Path(__file__).with_name('web')
origin = urlsplit(PUBLIC_ORIGIN)
if origin.scheme != 'https' or not origin.hostname or any((origin.path, origin.query, origin.fragment, origin.username)):
    raise ValueError('SUPERSET_PUBLIC_ORIGIN deve ser uma origem HTTPS')
if min(len(SECRET_KEY), len(GUEST_TOKEN_JWT_SECRET)) < 32 or SECRET_KEY == GUEST_TOKEN_JWT_SECRET:
    raise ValueError('Configure duas chaves distintas de pelo menos 32 caracteres')

TALISMAN_CONFIG = {
    **DEFAULT_TALISMAN_CONFIG,
    'force_https': False,  # O proxy termina TLS. Healthcheck e importação são internos.
    'frame_options': 'SAMEORIGIN',
    'content_security_policy': {
        **DEFAULT_TALISMAN_CONFIG['content_security_policy'],
        'frame-ancestors': ["'self'"],
    },
}


def FLASK_APP_MUTATOR(app):
    from superset import db, security_manager
    from superset.models.dashboard import Dashboard
    from superset.models.embedded_dashboard import EmbeddedDashboard

    @app.get('/seduc/painel')
    def seduc_painel():
        if not current_user.is_authenticated:
            return redirect(url_for('AuthDBView.login', next=request.path))
        return send_from_directory(WEB_DIR, 'index.html')

    @app.get('/seduc/static/<name>')
    def seduc_static(name):
        if name not in {'sdk.js', 'painel.js', 'painel.css'}:
            abort(404)
        return send_from_directory(WEB_DIR, name)

    @app.get('/seduc/guest')
    def seduc_guest():
        if not current_user.is_authenticated:
            abort(401)
        if request.headers.get('Sec-Fetch-Site') != 'same-origin':
            abort(403)
        embedded = (
            db.session.query(EmbeddedDashboard)
            .join(EmbeddedDashboard.dashboard)
            .filter(Dashboard.slug == DASHBOARD_SLUG, Dashboard.published.is_(True))
            .one_or_none()
        )
        if embedded is None or PUBLIC_ORIGIN not in embedded.allowed_domains:
            abort(404)
        if not security_manager.can_access_dashboard(embedded.dashboard):
            abort(403)
        embed_id = str(embedded.uuid)
        token = security_manager.create_guest_access_token(
            user={'username': current_user.username},
            resources=[{'type': 'dashboard', 'id': embed_id}], rls=[],
        )
        response = jsonify(embedId=embed_id, token=token)
        response.headers['Cache-Control'] = 'no-store'
        return response
