from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def admin_required(view_func):
    """Allow only authenticated staff/admin users; raise 403 otherwise."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied('Admin privileges are required to access this page.')
        return view_func(request, *args, **kwargs)

    return _wrapped
