"""Deny-by-default role gate and tenant scope checks.

Tenant and caller always come from the authenticated credential. A request body that names another
tenant or caller is refused, so tenant identity is never taken from user-supplied text.
"""

from .contracts import DomainError, LabRunRequest, Principal, Role

ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    "viewer": frozenset({"read"}),
    "engineer": frozenset({"read", "run"}),
    "operator": frozenset({"read", "run", "metrics"}),
}


def authorize(principal: Principal, permission: str) -> None:
    """Deny by default: a role gains a permission only when it is listed above."""
    if permission not in ROLE_PERMISSIONS.get(principal.role, frozenset()):
        raise DomainError(403, "ROLE_NOT_PERMITTED", f"Role {principal.role} may not {permission}")


def bind_scope(principal: Principal, body: LabRunRequest) -> None:
    """Refuse a body that claims a tenant or caller other than the credential's."""
    if body.tenant_id != principal.tenant_id or body.caller_id != principal.caller_id:
        raise DomainError(403, "TENANT_MISMATCH", "Body tenant and caller must match the credential")
