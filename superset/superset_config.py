import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from flask import abort, jsonify, make_response, redirect, render_template_string, request, send_from_directory, url_for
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
GUEST_ROLE_NAME = 'SEDUC Public Viewer'
ENABLE_PROXY_FIX = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
TALISMAN_ENABLED = True
PUBLIC_ORIGIN = os.environ['SUPERSET_PUBLIC_ORIGIN'].rstrip('/')
DASHBOARD_SLUG = 'seduc-atendimento-gestor'
PUBLIC_DASHBOARDS = {
    'atendimento': DASHBOARD_SLUG,
    'censo': 'seduc-censo-escolar',
    'ideb': 'seduc-ideb',
}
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

    painel_html = (WEB_DIR / 'index.html').read_text(encoding='utf-8')

    def permitir_iframe_publico(response):
        if response.status_code != 200:
            return response
        if request.endpoint == 'EmbeddedView.embedded':
            try:
                embed_id = UUID(request.view_args['uuid'])
            except ValueError:
                return response
            public_embed = (
                db.session.query(EmbeddedDashboard.uuid)
                .join(EmbeddedDashboard.dashboard)
                .filter(EmbeddedDashboard.uuid == embed_id, Dashboard.published.is_(True),
                        Dashboard.slug.in_(PUBLIC_DASHBOARDS.values()))
                .first()
            )
            if public_embed is None:
                return response
        elif request.endpoint not in {'seduc_publico', 'seduc_painel_publico'}:
            return response
        policy = response.headers['Content-Security-Policy']
        response.headers['Content-Security-Policy'] = policy.replace(
            "frame-ancestors 'self'", 'frame-ancestors http: https:',
        )
        response.headers.pop('X-Frame-Options', None)
        return response

    # Flask executa os hooks de resposta em ordem inversa. Preserve a política e o nonce do Talisman.
    app.after_request_funcs.setdefault(None, []).insert(0, permitir_iframe_publico)

    def incorporacao(slug):
        return (
            db.session.query(EmbeddedDashboard)
            .join(EmbeddedDashboard.dashboard)
            .filter(Dashboard.slug == slug, Dashboard.published.is_(True))
            .one_or_none()
        )

    def resposta_convidado(embedded, username):
        embed_id = str(embedded.uuid)
        token = security_manager.create_guest_access_token(
            user={'username': username},
            resources=[{'type': 'dashboard', 'id': embed_id}], rls=[],
        )
        response = jsonify(embedId=embed_id, token=token)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/seduc/publico')
    def seduc_publico():
        response = make_response(render_template_string(painel_html))
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/seduc/publico/<painel>')
    def seduc_painel_publico(painel):
        if painel not in PUBLIC_DASHBOARDS:
            abort(404)
        return seduc_publico()

    @app.get('/seduc/publico/token/<painel>')
    def seduc_token_publico(painel):
        if request.headers.get('Sec-Fetch-Site') != 'same-origin':
            abort(403)
        slug = PUBLIC_DASHBOARDS.get(painel)
        embedded = incorporacao(slug) if slug else None
        if embedded is None:
            abort(404)
        return resposta_convidado(embedded, 'visitante-seduc')

    @app.get('/seduc/painel')
    def seduc_painel():
        if not current_user.is_authenticated:
            return redirect(url_for('AuthDBView.login', next=request.path))
        return seduc_publico()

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
        embedded = incorporacao(DASHBOARD_SLUG)
        if embedded is None or (embedded.allowed_domains and PUBLIC_ORIGIN not in embedded.allowed_domains):
            abort(404)
        if not security_manager.can_access_dashboard(embedded.dashboard):
            abort(403)
        return resposta_convidado(embedded, current_user.username)
