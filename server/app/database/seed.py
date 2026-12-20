"""Database initialization and RBAC role/permission seeding."""

from sqlalchemy.orm import Session

from app.models.entities import Permission, Role, RolePermission

DEFAULT_PERMISSIONS = [
    ("devices:read", "View devices and hardware inventory"),
    ("devices:write", "Rename, group, and update devices"),
    ("devices:approve", "Approve or reject pending device enrollments"),
    ("devices:delete", "Revoke credentials or remove devices"),
    ("monitoring:read", "View live and historical telemetry"),
    ("remote:session", "Initiate and terminate authorized remote desktop sessions"),
    ("files:read", "Browse permitted device directories and download files"),
    ("files:write", "Upload, rename, create folders, or delete permitted files"),
    ("software:read", "View installed software inventory"),
    ("software:manage", "Install, update, or uninstall approved software"),
    ("processes:read", "View running processes"),
    ("processes:manage", "Terminate running processes with confirmation"),
    ("power:manage", "Request restart, shutdown, or scheduled maintenance"),
    ("audit:read", "View and export audit logs"),
    ("security:manage", "Manage administrators, roles, MFA, and credentials"),
    ("settings:manage", "Modify server and agent settings"),
]

ROLE_MATRIX = {
    "super_admin": [p[0] for p in DEFAULT_PERMISSIONS],
    "admin": [
        "devices:read", "devices:write", "devices:approve", "devices:delete",
        "monitoring:read", "remote:session", "files:read", "files:write",
        "software:read", "software:manage", "processes:read", "processes:manage",
        "power:manage", "audit:read", "settings:manage",
    ],
    "operator": [
        "devices:read", "devices:write", "monitoring:read", "remote:session",
        "files:read", "software:read", "processes:read", "audit:read",
    ],
    "viewer": [
        "devices:read", "monitoring:read", "software:read", "processes:read", "audit:read",
    ],
}


def seed_rbac(db: Session) -> None:
    existing_perms = {p.code: p for p in db.query(Permission).all()}
    for code, desc in DEFAULT_PERMISSIONS:
        if code not in existing_perms:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
            existing_perms[code] = perm

    existing_roles = {r.name: r for r in db.query(Role).all()}
    for role_name, perm_codes in ROLE_MATRIX.items():
        role = existing_roles.get(role_name)
        if not role:
            role = Role(name=role_name, description=f"Built-in {role_name} role")
            db.add(role)
            db.flush()
            existing_roles[role_name] = role

        current_perm_ids = {
            rp.permission_id
            for rp in db.query(RolePermission).filter_by(role_id=role.id).all()
        }
        for code in perm_codes:
            perm = existing_perms[code]
            if perm.id not in current_perm_ids:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    db.commit()
