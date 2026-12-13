import os

from flask import abort, jsonify, request
from superset.config import TALISMAN_CONFIG as DEFAULT_TALISMAN_CONFIG


SECRET_KEY = os.environ['SUPERSET_SECRET_KEY']
SQLALCHEMY_DATABASE_URI = 'sqlite:////app/superset_home/superset.db?check_same_thread=false'
FEATURE_FLAGS = {'EMBEDDED_SUPERSET': True, 'DASHBOARD_RBAC': True}
GUEST_ROLE_NAME = 'Gamma'
GUEST_TOKEN_JWT_SECRET = os.environ['SUPERSET_GUEST_SECRET']
GUEST_TOKEN_JWT_AUDIENCE = 'seduc-local'
GUEST_TOKEN_JWT_EXP_SECONDS = 300
LIVE_SERVER_ORIGIN = 'http://127.0.0.1:5500'
SUPERSET_HOST = '127.0.0.1:8088'
DASHBOARD_SLUG = 'seduc-atendimento-gestor'
TALISMAN_ENABLED = True
TALISMAN_CONFIG = {
    **DEFAULT_TALISMAN_CONFIG,
    'force_https': False,
    'frame_options': None,
    'content_security_policy': {
        **DEFAULT_TALISMAN_CONFIG['content_security_policy'],
        'frame-ancestors': ["'self'", LIVE_SERVER_ORIGIN],
    },
}


def FLASK_APP_MUTATOR(app):
    from superset import db, security_manager
    from superset.models.dashboard import Dashboard
    from superset.models.embedded_dashboard import EmbeddedDashboard

    @app.get('/seduc/guest')
    def seduc_guest():
        if request.host != SUPERSET_HOST or request.headers.get('Origin') != LIVE_SERVER_ORIGIN:
            abort(403)

        embedded = (
            db.session.query(EmbeddedDashboard)
            .join(EmbeddedDashboard.dashboard)
            .filter(Dashboard.slug == DASHBOARD_SLUG, Dashboard.published.is_(True))
            .one_or_none()
        )
        if embedded is None or LIVE_SERVER_ORIGIN not in embedded.allowed_domains:
            abort(404)

        embed_id = str(embedded.uuid)
        token = security_manager.create_guest_access_token(
            user={'username': 'painel-gestor-local'},
            resources=[{'type': 'dashboard', 'id': embed_id}],
            rls=[],
        )
        response = jsonify(embedId=embed_id, token=token, slug=DASHBOARD_SLUG)
        response.headers['Access-Control-Allow-Origin'] = LIVE_SERVER_ORIGIN
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Vary'] = 'Origin'
        return response
