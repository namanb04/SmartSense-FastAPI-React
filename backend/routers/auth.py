"""
routers/auth.py — /auth endpoints.

GET /auth/me — validates the stored JWT and returns basic user info.

Note: SmartSense uses Supabase Auth directly from the React frontend
(signup, login, logout, email verification). This server never handles
passwords — it only validates the JWT that Supabase issues.

The only server-side auth route needed is /auth/me, which React calls
on app load to confirm the stored JWT is still valid before showing
the main app. If this returns 401, React redirects to the login page.
"""

import logging

from fastapi import APIRouter, Depends

from ..dependencies import get_current_user
from ..schemas import AuthMeResponse

log = logging.getLogger("smartsense.auth")

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=AuthMeResponse)
def auth_me(user: dict = Depends(get_current_user)):
    """
    Validates the JWT in the Authorization header and returns the user's
    UUID and email from the token payload.

    React calls this once on app load:

        const res = await fetch("/auth/me", {
            headers: { Authorization: "Bearer " + jwt }
        })

        if (res.status === 401) {
            // JWT expired or invalid — redirect to login
            navigate("/login")
        } else {
            const { user_id, email } = await res.json()
            setUser({ id: user_id, email })
        }

    This replaces the Streamlit auth gate at the top of app.py.
    """
    return AuthMeResponse(
        user_id=user["sub"],
        email=user.get("email", ""),
    )
