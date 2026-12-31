from django.contrib import admin
from django.template import Context, Template, TemplateDoesNotExist, TemplateSyntaxError
from django.test import TestCase, override_settings

from post_office.admin import EmailAdmin
from post_office.mail import create
from post_office.models import Email, EmailTemplate


class EmailTemplateIncludeTests(TestCase):
    def setUp(self):
        include = '{% load post_office %}{% include_email_template "footer" %}'
        self.parent = EmailTemplate.objects.create(
            name='letter', subject='Hello ' + include, content='Body ' + include, html_content='<p>Body</p>' + include
        )
        self.footer = EmailTemplate.objects.create(
            name='footer', subject='{{ name }}', content='Bye {{ name }}', html_content='<b>Bye {{ name }}</b>'
        )

    def test_matching_parts_and_recipient_context(self):
        for deferred in (False, True):
            with self.subTest(deferred=deferred):
                context = {'name': 'A & B'}
                email = create('sender@example.com', template=self.parent, context=context, render_on_delivery=deferred)
                message = email.prepare_email_message()
                self.assertEqual(message.subject, 'Hello A &amp; B')
                self.assertEqual(message.body, 'Body Bye A &amp; B')
                self.assertEqual(message.alternatives[0][0], '<p>Body</p><b>Bye A &amp; B</b>')
                self.assertEqual(context, {'name': 'A & B'})

    def test_translated_footer_and_fallback(self):
        translated = self.parent.translated_templates.create(language='fr', content=self.parent.content)
        email = create('sender@example.com', template=translated, context={'name': 'Sam'}, commit=False)
        self.assertEqual(email.message, 'Body Bye Sam')
        self.footer.translated_templates.create(language='fr', content='Salut {{ name }}')
        email = create('sender@example.com', template=translated, context={'name': 'Lou'}, render_on_delivery=True)
        self.assertEqual(email.prepare_email_message().body, 'Body Salut Lou')

    def test_lookup_is_shared_across_parts_but_not_messages(self):
        with self.assertNumQueries(1):
            first = create('sender@example.com', template=self.parent, context={'name': 'Ann'}, commit=False)
        self.footer.content = 'Updated {{ name }}'
        self.footer.save()
        second = create('sender@example.com', template=self.parent, context={'name': 'Bob'}, commit=False)
        self.assertEqual(first.message, 'Body Bye Ann')
        self.assertEqual(second.message, 'Body Updated Bob')

    def test_queued_subject_in_admin(self):
        email = Email.objects.create(from_email='sender@example.com', template=self.parent, context={'name': 'Sam'})
        self.assertEqual(EmailAdmin(Email, admin.site).shortened_subject(email), 'Hello Sam')

    def test_nested_includes_and_repeated_siblings(self):
        self.footer.content = '{% load post_office %}{% include_email_template "link" %}'
        self.footer.save()
        EmailTemplate.objects.create(name='link', content='{{ name }}')
        self.parent.content += ' / {% include_email_template "footer" %}'
        email = create('sender@example.com', template=self.parent, context={'name': 'Lou'}, commit=False)
        self.assertEqual(email.message, 'Body Lou / Lou')

    def test_missing_template(self):
        self.footer.delete()
        with self.assertRaisesMessage(TemplateDoesNotExist, 'footer'):
            create('sender@example.com', template=self.parent, context={}, commit=False)
        with self.assertRaisesMessage(TemplateSyntaxError, 'requires an email template'):
            Template(self.parent.content).render(Context())

    def test_recursion_reports_include_chain(self):
        self.footer.content = '{% load post_office %}{% include_email_template "letter" %}'
        self.footer.save()
        with self.assertRaisesMessage(TemplateSyntaxError, 'letter -> footer -> letter'):
            create('sender@example.com', template=self.parent, context={}, commit=False)

    @override_settings(POST_OFFICE={'TEMPLATE_ENGINE': 'post_office'})
    def test_included_inline_image_is_attached_to_the_parent(self):
        self.footer.html_content = '{% load post_office %}<img src="{% inline_image "dummy.png" %}">'
        self.footer.save()
        email = Email.objects.create(from_email='sender@example.com', template=self.parent, context={'name': 'Sam'})
        message = email.prepare_email_message()
        self.assertIn('src="cid:', message.alternatives[0][0])
        self.assertEqual(len(message.attachments), 1)
