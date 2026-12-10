"""Tests for the reusable-LTI ABAC experiment."""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from opaque_keys.edx.keys import CourseKey

from lti_consumer.abac import (
    MANAGE_ACTION,
    RESOURCE_TYPE,
    ReusableConfigurationAttributePolicy,
    can_manage_configuration,
    can_manage_context,
)

COURSE_KEY = 'course-v1:Org+Course+Run'


def actor(is_staff=False, is_authenticated=True, is_active=True):
    return SimpleNamespace(
        is_authenticated=is_authenticated,
        is_active=is_active,
        is_staff=is_staff,
    )


class ReusableConfigurationAttributePolicyTests(SimpleTestCase):
    """The policy evaluates subject and resource attributes."""

    def test_ineligible_subject_is_denied_before_role_lookup(self):
        subject = actor(is_authenticated=False)
        with patch('lti_consumer.abac.compat.user_is_global_staff') as global_staff:
            allowed = ReusableConfigurationAttributePolicy()(
                SimpleNamespace(
                    subject={'user': subject},
                    resource={
                        'type': RESOURCE_TYPE,
                        'context_type': 'site',
                        'context_key': '',
                    },
                ),
            )
        self.assertFalse(allowed)
        global_staff.assert_not_called()

    def test_course_context_uses_canonical_course_key_for_role_lookup(self):
        subject = actor()
        request = SimpleNamespace(
            subject={'user': subject},
            resource={
                'type': RESOURCE_TYPE,
                'context_type': 'course',
                'context_key': COURSE_KEY,
            },
        )
        with patch('lti_consumer.abac.compat.user_is_global_staff', return_value=False), patch(
            'lti_consumer.abac.compat.user_is_course_admin',
            return_value=True,
        ) as course_admin:
            self.assertTrue(ReusableConfigurationAttributePolicy()(request))
        course_admin.assert_called_once_with(subject, CourseKey.from_string(COURSE_KEY))

    def test_unknown_resource_context_denies(self):
        request = SimpleNamespace(
            subject={'user': actor(is_staff=True)},
            resource={
                'type': RESOURCE_TYPE,
                'context_type': 'library',
                'context_key': 'library-v1:Org+Library',
            },
        )
        with patch('lti_consumer.abac.compat.user_is_global_staff', return_value=True):
            self.assertFalse(ReusableConfigurationAttributePolicy()(request))


class AbacRequestConstructionTests(SimpleTestCase):
    """The adapter builds explicit subject, resource and operation attributes."""

    def setUp(self):
        self.calls = []

        def fake_api():
            return self.is_allowed, lambda *_args: None

        self.is_allowed = self._capture
        self.api_patcher = patch('lti_consumer.abac._attribute_api', side_effect=fake_api)
        self.api_patcher.start()
        self.addCleanup(self.api_patcher.stop)

    def _capture(self, subject, action, resource, *, context):
        self.calls.append((subject, action, resource, context))
        return True

    def test_persisted_configuration_request(self):
        configuration = SimpleNamespace(context_type='organization', context_key='Org')
        user = actor()

        self.assertTrue(can_manage_configuration(user, configuration))

        subject, action, resource, context = self.calls[0]
        self.assertIs(subject['user'], user)
        self.assertEqual(action, MANAGE_ACTION)
        self.assertEqual(
            resource,
            {
                'type': RESOURCE_TYPE,
                'persisted': True,
                'context_type': 'organization',
                'context_key': 'Org',
            },
        )
        self.assertEqual(context, {'operation': 'manage'})

    def test_prospective_context_request(self):
        user = actor()

        self.assertTrue(can_manage_context(user, 'course', COURSE_KEY))

        _, action, resource, context = self.calls[0]
        self.assertEqual(action, MANAGE_ACTION)
        self.assertEqual(resource['persisted'], False)
        self.assertEqual(resource['context_type'], 'course')
        self.assertEqual(context, {'operation': 'create'})

