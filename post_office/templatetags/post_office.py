from email.mime.image import MIMEImage
import hashlib
import os

from django import template
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.files.images import ImageFile

from post_office.attachments import parse_mime_part
from post_office.settings import PRE_DJANGO_6
from post_office.template import render_included_template

register = template.Library()


@register.simple_tag(takes_context=True)
def include_email_template(context, name):
    """Render the corresponding part of another database email template."""
    return render_included_template(context, name)


@register.simple_tag(takes_context=True)
def inline_image(context, file):
    attached_images = getattr(context, '_post_office_attached_images', None)
    assert attached_images is not None, (
        "You must use template engine 'post_office' when rendering images using templatetag 'inline_image'."
    )
    if isinstance(file, ImageFile):
        raw_data = file.read()
    elif os.path.isabs(file) and os.path.exists(file):
        with open(file, 'rb') as image_file:
            raw_data = image_file.read()
    else:
        try:
            absfilename = finders.find(file)
            if absfilename is None:
                raise FileNotFoundError(f'No such file: {file}')
        except Exception:
            if settings.DEBUG:
                raise
            return ''
        with open(absfilename, 'rb') as image_file:
            raw_data = image_file.read()
    image = MIMEImage(raw_data)
    md5sum = hashlib.md5(raw_data).hexdigest()
    image.add_header('Content-Disposition', 'inline', filename=md5sum)
    image.add_header('Content-ID', f'<{md5sum}>')
    attached_images.append(image if PRE_DJANGO_6 else parse_mime_part(image.as_bytes()))
    return f'cid:{md5sum}'
