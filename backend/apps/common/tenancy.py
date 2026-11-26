"""Tenant resolution for panel endpoints.

``TenantContextMiddleware`` sets ``request.tenant_merchant_id`` from the
verified JWT. Panel code must never fall back to a merchant identifier coming
from the query string, the request body or a header: that is exactly how an
earlier version let any unauthenticated caller read and write any company.
"""

from rest_framework.exceptions import ValidationError


def resolve_tenant_merchant_id(request):
    return getattr(request, "tenant_merchant_id", None)


def require_tenant_merchant_id(request):
    mid = resolve_tenant_merchant_id(request)
    if mid is None:
        raise ValidationError({"merchant": "tenant context required; sign in again."})
    return mid
