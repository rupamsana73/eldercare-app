"""Translate the app's own fixed UI copy before rendering any personal data."""
import json
import re
from html import unescape, escape
from pathlib import Path

from django.template import Library
from django.template.loaders import cached, filesystem
from django.utils import translation
from django.utils.cache import patch_vary_headers

register = Library()
CATALOG = json.loads(Path(__file__).with_name("interface.json").read_text(encoding="utf8"))
LANGS = {"bn": 0, "hi": 1}


def language():
    code = translation.get_language()
    return code if code in LANGS else "en"


def preferences(get_response):
    def middleware(request):
        lang = request.COOKIES.get("mg_lang")
        with translation.override(lang if lang in LANGS else "en"):
            response = get_response(request)
            if response.get("Content-Type", "").startswith("text/html"):
                response.setdefault("Content-Language", language())
                patch_vary_headers(response, ["Cookie"])
            return response
    return middleware


def context(request):
    code = language()
    return {"ui_lang": code, "ui_labels": {key: val[LANGS[code]] for key, val in CATALOG.items()
            if len(key) <= 55} if code in LANGS else {}}


@register.filter
def interface_label(value):
    code = language()
    if code not in LANGS:
        return value
    return CATALOG.get(str(value), [value, value])[LANGS[code]]


class LanguageCache(cached.Loader):
    def cache_key(self, template_name, skip=None):
        return language() + ":" + super().cache_key(template_name, skip)


# Keep executable content, URLs, submitted values and template expressions intact.
PART = re.compile(r"(<(?:script|style|svg)\b.*?</(?:script|style|svg)>|<!--.*?-->|{#.*?#}|{%.*?%}|{{.*?}}|<[^>]+>)", re.S | re.I)
ATTR = re.compile(r'((?:placeholder|aria-label|title|data-confirm)=")([^"{}<>]+)"')
LABEL = re.compile(r"{{\s*((?:[\w.]+\.)?(?:get_\w+_display|food_timing|choice_label|short_metric|label|status|metric_label)(?:\|capfirst)?)\s*}}")


def localized_source(source, code):
    def literal(text):
        key = " ".join(unescape(text).split())
        if key not in CATALOG:
            return text
        return text.replace(text.strip(), escape(CATALOG[key][LANGS[code]], quote=True))

    parts = PART.split(source)
    for i, token in enumerate(parts):
        if not i % 2:
            parts[i] = literal(token)
        elif token.startswith("{{"):
            if "|pluralize" in token and not "|pluralize:" in token:
                parts[i] = ""
            else:
                parts[i] = LABEL.sub(r"{{ \1|interface_label }}", token)
        elif token.startswith("<") and not token.lower().startswith(("<style", "<script", "<svg", "<!")):
            parts[i] = ATTR.sub(lambda m: m[1]+literal(m[2])+'"', token)
    return "".join(parts)


class InterfaceLoader(filesystem.Loader):
    def get_contents(self, origin):
        source = super().get_contents(origin)
        if language() == "en" or not origin.template_name.endswith(".html"):
            return source
        return localized_source(source, language())
