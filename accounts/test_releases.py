import hashlib
from django.test import TestCase
from django.contrib.auth import get_user_model


class ReleaseTests(TestCase):
    def test_public_download_matches_version_and_digest(self):
        root = '/android/releases/'
        response = self.client.get(root+'latest.json', secure=True)
        self.assertIn('no-store', response['Cache-Control'])
        meta = response.json()
        version = meta['versionCode']
        self.assertGreaterEqual(version, 7)
        for query in ('', '?v='+str(version)):
            apk = self.client.get(root+'Mediguardian.apk'+query, secure=True)
            self.assertIn('attachment', apk['Content-Disposition'])
            data = b''.join(apk.streaming_content)
            self.assertEqual(len(data), meta['bytes'])
            self.assertEqual(hashlib.sha256(data).hexdigest(), meta['sha256'])
        self.assertEqual(self.client.get(root+'Mediguardian.apk?v=1',secure=True).status_code,404)

    def test_only_legacy_android_needs_bootstrap(self):
        self.client.force_login(get_user_model().objects.create_user(username='demo'))
        for suffix, expected in [('wv)', True), ('wv) MediguardianUpdater/1', False), ('Chrome', False)]:
            response = self.client.get('/dashboard/', secure=True, HTTP_USER_AGENT='Android 13; '+suffix)
            self.assertEqual(b'id="legacy-update"' in response.content, expected)
