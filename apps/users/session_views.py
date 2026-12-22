
import json

from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST


def _json_body(request):
    """Parse a JSON request body safely."""
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None

    return data if isinstance(data, dict) else None


@require_POST
@csrf_protect
def session_login(request):
    """Authenticate a user and establish a Django browser session."""
    data = _json_body(request)

    if data is None:
        return JsonResponse(
            {"detail": "Request body must be a valid JSON object."},
            status=400,
        )

    username = data.get("username")
    password = data.get("password")

    if not isinstance(username, str) or not username.strip():
        return JsonResponse(
            {"detail": "Username is required."},
            status=400,
        )

    if not isinstance(password, str) or not password:
        return JsonResponse(
            {"detail": "Password is required."},
            status=400,
        )

    user = authenticate(
        request,
        username=username.strip(),
        password=password,
    )

    if user is None:
        return JsonResponse(
            {"detail": "Invalid username or password."},
            status=401,
        )

    login(request, user)

    # Generate a CSRF token for subsequent authenticated write requests.
    csrf_token = get_token(request)

    return JsonResponse({
        "authenticated": True,
        "user": {
            "id": user.pk,
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
        },
        "csrf_token": csrf_token,
    })


@require_GET
@ensure_csrf_cookie
def session_status(request):
    """Return the current browser session's authentication status."""
    csrf_token = get_token(request)

    if not request.user.is_authenticated:
        return JsonResponse({
            "authenticated": False,
            "csrf_token": csrf_token,
        })

    user = request.user

    return JsonResponse({
        "authenticated": True,
        "user": {
            "id": user.pk,
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
        },
        "csrf_token": csrf_token,
    })


@require_POST
@csrf_protect
def session_logout(request):
    """Terminate the current Django browser session."""
    if not request.user.is_authenticated:
        return JsonResponse({
            "authenticated": False,
            "detail": "No active authenticated session.",
        })

    logout(request)

    return JsonResponse({
        "authenticated": False,
        "detail": "Successfully logged out.",
    })
