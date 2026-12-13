"""django-allauth adapters: role assignment and safe post-login redirects."""

from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.urls import reverse


class MedigurdianAccountAdapter(DefaultAccountAdapter):
    """Keep allauth's behaviour but route users to the Medigurdian dashboard."""

    def get_login_redirect_url(self, request):
        return request.GET.get("next") or reverse("dashboard")

    def get_signup_redirect_url(self, request):
        return reverse("onboarding")

    def is_open_for_signup(self, request):
        return True


class MedigurdianSocialAccountAdapter(DefaultSocialAccountAdapter):
    """Create a usable Medigurdian account from a Google profile."""

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        if not user.first_name and data.get("name"):
            parts = data["name"].split(" ", 1)
            user.first_name = parts[0][:150]
            if len(parts) > 1:
                user.last_name = parts[1][:150]
        return user

    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form)
        profile = getattr(user, "profile", None)
        if profile:
            from .constants import Role

            if not profile.role:
                profile.role = Role.ELDERLY
            picture = (sociallogin.account.extra_data or {}).get("picture")
            if picture and not profile.profile_image:
                # Store the Google avatar URL when it is https — no download,
                # so no extra network call during signup.
                if isinstance(picture, str) and picture.startswith("https://"):
                    from .models import UserProfile

                    UserProfile.objects.filter(pk=profile.pk).update(
                        avatar_url=picture
                    )
        return user

    def get_connect_redirect_url(self, request, socialaccount):
        return reverse("dashboard")

    def is_open_for_signup(self, request, sociallogin):
        return getattr(settings, "SOCIALACCOUNT_AUTO_SIGNUP", True)
