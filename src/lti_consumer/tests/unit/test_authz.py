"""Tests for the explicit AuthZ integration experiment."""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from lti_consumer.authz import (
    COURSE_CONTENT_ACTION,
    LTI_CONFIG_MANAGE_ACTION,
    can_manage_configuration,
    can_manage_context,
)

COURSE_KEY = 'course-v1:Org+Course+Run'


class ExplicitAuthzTests(SimpleTestCase):
    """Context checks map directly to existing AuthZ user decisions."""

    def setUp(self):
        self.checks = []

        def fake_api():
            return self._is_user_allowed

        self.api_patcher = patch('lti_consumer.authz._load_authz_api', side_effect=fake_api)
        self.api_patcher.start()
        self.addCleanup(self.api_patcher.stop)

    def _is_user_allowed(self, username, action, scope):
        self.checks.append((username, action, scope))
        return action == COURSE_CONTENT_ACTION

    def test_course_context_checks_course_content_and_organization_lti_scope(self):
        actor = SimpleNamespace(username='alice')

        self.assertTrue(can_manage_context(actor, 'course', COURSE_KEY))
        self.assertEqual(
            self.checks,
            [
                ('alice', LTI_CONFIG_MANAGE_ACTION, 'lti-config:Org:*'),
                ('alice', COURSE_CONTENT_ACTION, COURSE_KEY),
            ],
        )

    def test_organization_and_site_contexts_use_lti_manager_action(self):
        actor = SimpleNamespace(username='alice')

        can_manage_context(actor, 'organization', 'org')
        can_manage_context(actor, 'site')

        self.assertEqual(
            self.checks,
            [
                ('alice', LTI_CONFIG_MANAGE_ACTION, 'lti-config:org:*'),
                ('alice', LTI_CONFIG_MANAGE_ACTION, 'lti-config:*'),
            ],
        )

    def test_persisted_configuration_delegates_to_its_stored_context(self):
        actor = SimpleNamespace(username='alice')
        configuration = SimpleNamespace(context_type='organization', context_key='org')

        self.assertFalse(can_manage_configuration(actor, configuration))
        self.assertEqual(
            self.checks,
            [('alice', LTI_CONFIG_MANAGE_ACTION, 'lti-config:org:*')],
        )

    def test_authz_unavailable_returns_none(self):
        self.api_patcher.stop()
        self.api_patcher = patch('lti_consumer.authz._load_authz_api', return_value=None)
        self.api_patcher.start()

        self.assertIsNone(can_manage_context(SimpleNamespace(username='alice'), 'site'))
