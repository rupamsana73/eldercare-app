from io import BytesIO

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CareLink, Medicine, MedicinePhoto


class FamilyTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="owner")
        self.member = users.create_user(username="member")
        self.other = users.create_user(username="other")
        self.link = CareLink.objects.create(owner=self.owner, member=self.member,
                    status="accepted", permissions=["view_medicines"])
        self.data = dict(name="Sample pack", dosage_unit="mg", food_timing="After Food",
            start_date=timezone.localdate(), reminder_times="10:30", is_reminder_enabled="on",
            frequency_type="daily", dose_per_day=1)
        self.client.force_login(self.owner)
        self.add = reverse("add_medicine_submit")

    def upload(self):
        buf = BytesIO()
        Image.new("RGB", (1400, 800), "blue").save(buf, "PNG")
        return SimpleUploadedFile("pack.png", buf.getvalue(), "image/png")

    def grant(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("care_update_permissions",args=[self.link.pk]),
            {"permissions":["manage_medicines"]},secure=True)
        self.link.refresh_from_db()
        self.assertIn("manage_medicines", self.link.permissions)
        self.assertIn("view_medicines", self.link.permissions)
        self.client.force_login(self.member)

    def test_photo(self):
        response = self.client.post(self.add,dict(self.data,photo=self.upload()), secure=True)
        self.assertEqual(response.status_code,302)
        med=Medicine.objects.get()
        photo=reverse("medicine_photo", args=[med.pk])
        response=self.client.get(photo,secure=True)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(Image.open(BytesIO(response.content)).size,(900,514))
        for name in ("dashboard","manage_medicine"):
            self.assertContains(self.client.get(reverse(name),secure=True),photo)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(photo,secure=True).status_code,403)
        self.assertEqual(self.client.get(reverse("medicine_detail",args=[med.pk]),secure=True).status_code,403)
        self.grant()
        self.assertEqual(self.client.get(photo,secure=True).status_code,200)
        self.client.post(reverse("edit_medicine_submit",args=[med.pk]),dict(self.data,remove_photo="on"),secure=True)
        self.assertFalse(MedicinePhoto.objects.exists())

    def test_invalid_photo(self):
        bad=SimpleUploadedFile("pack.jpg",b"invalid", "image/jpeg")
        self.assertEqual(self.client.post(self.add,dict(self.data,photo=bad),secure=True).status_code,400)
        self.assertFalse(Medicine.objects.exists())

    def test_access(self):
        self.client.force_login(self.member)
        data=dict(self.data,owner=self.owner.pk,tablets_left="99",tablets_used="1")
        self.assertEqual(self.client.post(self.add,data,secure=True).status_code,403)
        self.grant()
        self.assertEqual(self.client.post(self.add,dict(data,owner=self.other.pk),secure=True).status_code,403)
        self.assertContains(self.client.get(reverse("add_medicine"),{"owner":self.owner.pk},secure=True),
                            'name="owner"')
        response=self.client.post(self.add,data,secure=True)
        self.assertEqual(response.status_code,302)
        med=Medicine.objects.get(user=self.owner)
        self.assertFalse(hasattr(med,"stock"))
        self.assertContains(self.client.get(response.url,secure=True),reverse("edit_medicine",args=[med.pk]))
        self.assertEqual(self.client.post(reverse("delete_medicine",args=[med.pk]),secure=True).status_code,403)
        post=reverse("edit_medicine_submit",args=[med.pk])
        self.assertEqual(self.client.post(post,dict(self.data,name="Changed"),secure=True).status_code,302)
        self.link.status="revoked"
        self.link.save()
        self.assertEqual(self.client.post(post,self.data,secure=True).status_code,403)
        med.refresh_from_db()
        self.assertEqual(med.name,"Changed")
        self.assertEqual(med.user,self.owner)

    def test_hub(self):
        self.client.post(self.add,self.data,secure=True)
        self.client.force_login(self.member)
        url=reverse("care_hub")
        self.assertNotContains(self.client.get(url,secure=True),"Sample pack")
        self.assertNotContains(self.client.get(url,{"refresh":"1"},secure=True),"Sample pack")
        self.link.permissions=["view_medicines","view_adherence"]
        self.link.save()
        self.assertContains(self.client.get(url,secure=True),"Sample pack")
        self.link.status="revoked"
        self.link.save()
        self.assertNotContains(self.client.get(url,{"refresh":"1"},secure=True),"Sample pack")


    def test_locales_and_owner_fields(self):
        self.grant()
        for lang in ["bn", "hi", "en"]:
            self.client.cookies["mg_lang"] = lang
            response = self.client.get(reverse("add_medicine"), {"owner":self.owner.pk}, secure=True)
            self.assertContains(response, 'type="file"')
            self.assertNotContains(response, 'name="tablets_left"')
            self.assertContains(self.client.get(reverse("care_hub"), secure=True), 'id="family-cards"')
            self.assertContains(self.client.get(reverse("care_hub"), {"refresh":"1"}, secure=True), 'id="family-cards"')

    def test_invite_cannot_grant_edit(self):
        from accounts.forms import CareInviteForm
        form = CareInviteForm({"permissions":["manage_medicines"]})
        self.assertIn("permissions",form.errors)

