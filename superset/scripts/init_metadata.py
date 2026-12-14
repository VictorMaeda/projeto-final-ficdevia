import os

from superset import security_manager
from superset.app import create_app


with create_app().app_context():
    username = os.environ.get('SUPERSET_ADMIN_USERNAME', 'admin')
    if not security_manager.find_user(username=username):
        if not security_manager.add_user(
            username, 'Admin', 'SEDUC', os.environ['SUPERSET_ADMIN_EMAIL'],
            security_manager.find_role('Admin'), password=os.environ['SUPERSET_ADMIN_PASSWORD'],
        ):
            raise RuntimeError('Falha ao criar conta administrativa do Superset')
