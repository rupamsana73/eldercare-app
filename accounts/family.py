"""Shared medicine editor and private medicine photos."""
from io import BytesIO

from PIL import Image, ImageOps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import CareLink, MedicinePhoto


def encode_photo(upload):
    if not upload:
        return None
    if upload.size > 4 * 1024 * 1024:
        raise ValidationError("Choose a photo under 4 MB.")
    try:
        with Image.open(upload, formats=["JPEG", "PNG", "WEBP"]) as src:
            if src.width * src.height > 20000000 or getattr(src, "is_animated", False):
                raise ValidationError("Choose a single photo under 20 megapixels.")
            src.thumbnail((900, 900))
            image = ImageOps.exif_transpose(src).convert("RGB")
            image.info.clear()
            data = BytesIO()
            image.save(data, "JPEG", quality=84, optimize=True)
            return data.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValidationError("Choose a valid JPG, PNG or WebP photo.") from exc


def editor(actor, owner, lock=False):
    if actor.pk == owner.pk:
        return True
    links = CareLink.objects.filter(owner=owner, owner__is_active=True, member=actor,
                                    status=CareLink.Status.ACCEPTED)
    if lock:
        links = links.select_for_update()
    return any(link.has_permission("manage_medicines") and link.has_permission("view_medicines")
               for link in links)


def authorize(actor, owner, lock=False):
    if not editor(actor, owner, lock):
        raise PermissionDenied("Medicine editing access is required.")


def photo_ids(actor, owner):
    if not editor(actor, owner):
        return set()
    return set(MedicinePhoto.objects.filter(medicine__user=owner).values_list("medicine_id", flat=True))


def destination(actor, owner):
    return reverse("manage_medicine") + (f"?owner={owner.pk}" if actor.pk != owner.pk else "")


@login_required
@never_cache
@require_GET
def photo(request, med_id):
    record = get_object_or_404(MedicinePhoto.objects.select_related("medicine__user"), medicine_id=med_id)
    authorize(request.user, record.medicine.user)
    response = HttpResponse(bytes(record.jpeg), content_type="image/jpeg")
    response["X-Content-Type-Options"] = "nosniff"
    return response
