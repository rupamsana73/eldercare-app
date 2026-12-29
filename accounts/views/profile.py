"""Profile pages and the account settings screen."""

from __future__ import annotations

from io import BytesIO
from PIL import Image, ImageOps
from django.http import HttpResponse, Http404
from django.views.decorators.cache import never_cache
from accounts.models import ProfilePhoto
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from accounts.forms import UserProfileForm, UserProfilePhotoForm
from accounts.permissions import get_profile, get_role, user_display_name


@login_required
@require_GET
def profile_view(request):
    profile = get_profile(request.user)
    return render(
        request,
        "profile/profile.html",
        {
            "profile": profile,
            "display_name": user_display_name(request.user),
            "role": get_role(request.user),
            "page_title": "My profile",
        },
    )


@login_required
@require_GET
def profile_edit_view(request):
    profile = get_profile(request.user)
    return render(
        request,
        "profile/profile_edit.html",
        {
            "form": UserProfileForm(instance=profile),
            "photo_form": UserProfilePhotoForm(),
            "password_form": PasswordChangeForm(request.user),
            "profile": profile,
            "page_title": "Edit profile",
        },
    )


@login_required
@require_POST
def profile_edit_submit(request):
    profile = get_profile(request.user)
    form = UserProfileForm(request.POST, instance=profile)
    if not form.is_valid():
        messages.error(request, "Please check the highlighted fields.")
        return render(
            request,
            "profile/profile_edit.html",
            {
                "form": form,
                "photo_form": UserProfilePhotoForm(),
                "password_form": PasswordChangeForm(request.user),
                "profile": profile,
                "page_title": "Edit profile",
            },
            status=400,
        )
    form.save()
    # Keep the Django User name/email in sync with what people type in.
    first_name = (request.POST.get("first_name") or "").strip()[:150]
    last_name = (request.POST.get("last_name") or "").strip()[:150]
    email = (request.POST.get("email") or "").strip()
    user = request.user
    changed = []
    if first_name != user.first_name:
        user.first_name = first_name
        changed.append("first_name")
    if last_name != user.last_name:
        user.last_name = last_name
        changed.append("last_name")
    if email and email != user.email:
        from django.contrib.auth.models import User

        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            messages.warning(request, "That email is already used by another account.")
        else:
            user.email = email
            changed.append("email")
    if changed:
        user.save(update_fields=changed)
    messages.success(request, "Your profile has been updated.")
    return redirect("profile")


@login_required
@require_POST
def profile_photo_upload_view(request):
    form = UserProfilePhotoForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, " ".join(str(error) for errors in form.errors.values() for error in errors))
        return redirect("profile_edit")
    upload = form.cleaned_data["profile_image"]
    try:
        upload.seek(0)
        with Image.open(upload) as source:
            if source.width * source.height > 25000000:
                raise ValueError("Image too large")
            source.thumbnail((512, 512), Image.Resampling.LANCZOS)
            photo = ImageOps.exif_transpose(source).convert("RGB")
            data = BytesIO()
            photo.save(data, "JPEG", quality=88, optimize=True)
    except (ValueError, OSError, Image.DecompressionBombError):
        messages.error(request, "Please choose a readable JPG, PNG or WebP photo under 25 megapixels.")
        return redirect("profile_edit")
    ProfilePhoto.objects.update_or_create(user=request.user, defaults={"data": data.getvalue()})
    messages.success(request, "Profile photo updated.")
    return redirect("profile")


@login_required
@never_cache
@require_GET
def profile_photo(request):
    photo = ProfilePhoto.objects.filter(user=request.user).first()
    if not photo:
        raise Http404
    return HttpResponse(bytes(photo.data), content_type="image/jpeg")


@login_required
@require_POST
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST)
    if form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Password changed successfully.")
    else:
        messages.error(
            request,
            " ".join(error for errors in form.errors.values() for error in errors),
        )
    return redirect("profile_edit")
