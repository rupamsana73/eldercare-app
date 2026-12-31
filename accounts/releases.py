"""Public Android release files. Publish the verified APK and its metadata together."""
import json
from django.conf import settings
from django.http import FileResponse, Http404, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

ROOT = settings.BASE_DIR / 'android' / 'release'


@never_cache
@require_safe
def latest(request):
    return JsonResponse(json.loads((ROOT / 'latest.json').read_text(encoding='utf-8')))


@never_cache
@require_safe
def download(request):
    info = json.loads((ROOT / 'latest.json').read_text(encoding='utf-8'))
    version = str(info['versionCode'])
    if request.GET.get('v', version) != version:
        raise Http404
    return FileResponse((ROOT / 'Mediguardian.apk').open('rb'), as_attachment=True,
                        filename=f'Mediguardian-v{version}.apk',
                        content_type='application/vnd.android.package-archive')
