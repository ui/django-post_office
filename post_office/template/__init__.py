from contextvars import ContextVar
from functools import lru_cache, partial
from typing import Any

from django.template import Engine, TemplateDoesNotExist, TemplateSyntaxError
from django.template.backends.base import BaseEngine
from django.template.loader import get_template, select_template


@lru_cache(maxsize=128)
def compile_template(template_code: str, engine: Engine | BaseEngine) -> Any:
    """
    Memoized engine.from_string(), per process and keyed on source and engine.
    Only for engines whose templates hold no per-render state.
    """
    return engine.from_string(template_code)


_current_part = ContextVar('post_office_email_part', default=None)


class EmailTemplateRenderer:
    """Render one email, sharing included template sources only within this message."""

    def __init__(self, template, context, from_string=None):
        self.template = template
        self.context = context
        self.from_string = from_string or partial(compile_template, engine=Engine.get_default())
        self.includes = {}
        self.stack = [template.name]

    def render(self, field):
        compiled = self.from_string(getattr(self.template, field))
        # Both Django backends and the low-level Engine reach the same template tag.
        # Keep per-message state off the cached template and out of the recipient's context.
        token = _current_part.set((self, field))
        try:
            return compiled.render(self.context), compiled
        finally:
            _current_part.reset(token)

    def get_template(self, name):
        from post_office.models import EmailTemplate

        if name in self.includes:
            return self.includes[name]

        # A missing translation falls back to the default, but an empty field is intentional.
        for language in dict.fromkeys((self.template.language, '')):
            try:
                self.includes[name] = EmailTemplate.objects.get(name=name, language=language)
            except EmailTemplate.DoesNotExist:
                continue
            return self.includes[name]
        raise TemplateDoesNotExist(name)


def render_included_template(context, name):
    current = _current_part.get()
    if current is None:
        raise TemplateSyntaxError('include_email_template requires an email template')
    renderer, field = current
    if name in renderer.stack:
        chain = ' -> '.join([*renderer.stack, name])
        raise TemplateSyntaxError(f'Recursive email template include: {chain}')

    source = getattr(renderer.get_template(name), field)
    template = compile_template(source, context.template.engine)
    renderer.stack.append(name)
    try:
        with context.push():
            return template.render(context)
    finally:
        renderer.stack.pop()


def render_to_string(template_name, context=None, request=None, using=None):
    """
    Loads a template and renders it with a context. Returns a tuple of the rendered string and a list of
    attached images for the post_office backend, otherwise just the rendered string.

    template_name may be a string or a list of strings.
    """
    if isinstance(template_name, (list, tuple)):
        template = select_template(template_name, using=using)
    else:
        template = get_template(template_name, using=using)
    content = template.render(context, request)
    if hasattr(template, '_attached_images'):
        return content, template._attached_images
    return content
