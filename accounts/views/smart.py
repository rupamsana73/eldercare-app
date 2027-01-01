from datetime import timedelta, date
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from accounts.models import Appointment, Notification


class VisitForm(forms.ModelForm):
    starts_at = forms.DateTimeField(label="Date and time", widget=forms.DateTimeInput(
        format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}))

    class Meta:
        model = Appointment
        fields = ["doctor", "clinic", "starts_at", "lead_minutes"]
        labels = {"doctor": "Doctor or specialist", "clinic": "Clinic or location (optional)",
                  "lead_minutes": "Remind me"}

    def clean_starts_at(self):
        value = self.cleaned_data["starts_at"]
        if value <= timezone.now():
            raise forms.ValidationError("Choose a future time.")
        return value


def dismiss(visit):
    Notification.objects.filter(user=visit.owner, care_key__startswith=f"visit:{visit.pk}:").update(
        valid_until=timezone.now(), is_read=True)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def planner(request, pk=None):
    visits = Appointment.objects.filter(owner=request.user)
    visit = get_object_or_404(visits, pk=pk) if pk else None
    form = VisitForm(request.POST if request.method == "POST" else None, instance=visit)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.owner = request.user
        if visits.exclude(pk=pk).filter(doctor__iexact=item.doctor, starts_at=item.starts_at).exists():
            form.add_error("starts_at", "This appointment is already saved.")
        else:
            if pk:
                dismiss(item)
            item.save()
            messages.success(request, "Appointment saved.")
            return redirect("planner")
    return render(request, "health/planner.html", {"form": form, "visit": visit,
        "visits": visits.filter(starts_at__gt=timezone.now()), "zone": timezone.get_current_timezone_name()})


@login_required
@require_POST
@transaction.atomic
def cancel(request, pk):
    visit = get_object_or_404(Appointment, owner=request.user, pk=pk)
    dismiss(visit)
    visit.delete()
    messages.success(request, "Appointment removed from your calendar.")
    return redirect("planner")


@login_required
@never_cache
@require_GET
def report(request):
    from accounts.services.monthly import build
    try:
        month = date.fromisoformat(request.GET.get("month", "") + "-01")
        if month.year < 1900 or month > timezone.localdate():
            raise ValueError
    except ValueError:
        return HttpResponseBadRequest("Select a valid month up to this month.")
    response = HttpResponse(build(request.user, month), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="Mediguardian-{month:%Y-%m}.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response
