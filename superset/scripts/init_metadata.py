import os

from superset import security_manager
from superset.app import create_app


app = create_app()
with app.app_context():
    username = os.environ.get('SUPERSET_ADMIN_USERNAME', 'admin')
    if not security_manager.find_user(username=username):
        if not security_manager.add_user(
            username, 'Admin', 'SEDUC', os.environ['SUPERSET_ADMIN_EMAIL'],
            security_manager.find_role('Admin'), password=os.environ['SUPERSET_ADMIN_PASSWORD'],
        ):
            raise RuntimeError('Falha ao criar conta administrativa do Superset')

    if app.config['GUEST_ROLE_NAME'] == 'SEDUC Public Viewer':
        role = security_manager.add_role(app.config['GUEST_ROLE_NAME'])
        resources = {'Chart', 'Dashboard', 'Dataset', 'EmbeddedDashboard'}
        permissions = [
            security_manager.find_permission_view_menu('can_read', name)
            for name in sorted(resources)
        ]
        if any(permission is None for permission in permissions):
            raise RuntimeError('Faltam permissões de leitura para os painéis públicos.')
        for permission in list(role.permissions):
            if permission not in permissions:
                security_manager.del_permission_role(role, permission)
        for permission in permissions:
            security_manager.add_permission_role(role, permission)
