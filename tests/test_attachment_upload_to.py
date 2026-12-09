from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from post_office.models import Attachment, get_upload_path


def custom_upload_to(instance, filename):
    return f'custom/{instance.name}/{filename}'


class AttachmentUploadToTest(TestCase):
    @override_settings(POST_OFFICE={})
    def test_default_path(self):
        attachment = Attachment()
        path = get_upload_path(attachment, 'report.pdf')
        self.assertTrue(path.startswith('post_office_attachments/'))
        self.assertTrue(path.endswith('.pdf'))
        self.assertEqual(attachment.name, 'report.pdf')

    @override_settings(POST_OFFICE={'ATTACHMENT_UPLOAD_TO': 'tests.test_attachment_upload_to.custom_upload_to'})
    def test_configured_callable_is_used(self):
        attachment = Attachment()
        path = Attachment._meta.get_field('file').generate_filename(attachment, 'report.pdf')
        self.assertEqual(path, 'custom/report.pdf/report.pdf')

    @override_settings(POST_OFFICE={'ATTACHMENT_UPLOAD_TO': 'tests.test_attachment_upload_to.custom_upload_to'})
    def test_original_name_is_set_before_callable(self):
        attachment = Attachment()
        self.assertEqual(get_upload_path(attachment, 'report.pdf'), 'custom/report.pdf/report.pdf')
        self.assertEqual(attachment.name, 'report.pdf')

    @override_settings(POST_OFFICE={'ATTACHMENT_UPLOAD_TO': 'tests.test_attachment_upload_to.custom_upload_to'})
    def test_explicit_name_is_kept(self):
        attachment = Attachment(name='Quarterly report.pdf')
        self.assertEqual(get_upload_path(attachment, 'report.pdf'), 'custom/Quarterly report.pdf/report.pdf')

    @override_settings(POST_OFFICE={'ATTACHMENT_UPLOAD_TO': 'tests.test_attachment_upload_to.custom_upload_to'})
    def test_no_migration_needed(self):
        out = StringIO()
        call_command('makemigrations', 'post_office', check=True, dry_run=True, stdout=out)
