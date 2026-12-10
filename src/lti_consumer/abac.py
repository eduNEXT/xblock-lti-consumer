"""Attribute-based authorization experiment for reusable LTI configurations."""

from ccx_keys.locator import CCXLocator
from opaque_keys import InvalidKeyError
from opaque_keys.edx.keys import CourseKey

from lti_consumer.plugin import compat

RESOURCE_TYPE = 'lti-config'
MANAGE_ACTION = 'lti_config.manage_config'


def _attribute_api():
    """Return the optional AuthZ attribute API, or None when unavailable."""
    try:
        from openedx_authz.api.attributes import (  # pylint: disable=import-outside-toplevel
            is_attribute_allowed,
            register_attribute_policy,
        )
    except ImportError:
        return None
    return is_attribute_allowed, register_attribute_policy


def is_available():
    """Return whether the optional AuthZ attribute API is installed."""
    return _attribute_api() is not None


def _subject(user):
    return {
        'user': user,
        'authenticated': bool(getattr(user, 'is_authenticated', False)),
        'active': bool(getattr(user, 'is_active', False)),
    }


def _resource(context_type, context_key='', *, persisted):
    return {
        'type': RESOURCE_TYPE,
        'persisted': persisted,
        'context_type': context_type,
        'context_key': context_key,
    }


def _context(operation):
    return {'operation': operation}


class ReusableConfigurationAttributePolicy:
    """Evaluate reusable-configuration management from request attributes."""

    @staticmethod
    def _can_use_context(user, context_type, context_key):
        if not (
            bool(getattr(user, 'is_authenticated', False))
            and bool(getattr(user, 'is_active', False))
        ):
            return False
        is_global_staff = bool(compat.user_is_global_staff(user))
        if context_type in ('organization', 'site'):
            return is_global_staff
        if context_type is None:
            return is_global_staff
        if context_type != 'course' or not context_key:
            return False
        try:
            course_key = CourseKey.from_string(context_key)
        except (InvalidKeyError, TypeError, ValueError):
            return False
        if isinstance(course_key, CCXLocator):
            return is_global_staff
        return is_global_staff or bool(compat.user_is_course_admin(user, course_key))

    def __call__(self, request):
        """Return the decision represented by the supplied attributes."""
        resource = request.resource
        return self._can_use_context(
            request.subject.get('user'),
            resource.get('context_type'),
            resource.get('context_key', ''),
        )


def register():
    """Register the reusable-configuration policy with AuthZ when available."""
    api = _attribute_api()
    if api is None:
        return False
    _, register_attribute_policy = api
    register_attribute_policy(
        RESOURCE_TYPE,
        MANAGE_ACTION,
        ReusableConfigurationAttributePolicy(),
    )
    return True


def _configuration_attributes(configuration):
    return _resource(
        configuration.context_type,
        configuration.context_key or '',
        persisted=True,
    )


def can_manage_configuration(user, configuration):
    """Return an ABAC decision for a persisted reusable configuration."""
    api = _attribute_api()
    if api is None:
        return None
    is_attribute_allowed, _ = api
    return is_attribute_allowed(
        _subject(user),
        MANAGE_ACTION,
        _configuration_attributes(configuration),
        context=_context('manage'),
    )


def can_manage_context(user, context_type, context_key=''):
    """Return an ABAC decision for a prospective Creation Context."""
    api = _attribute_api()
    if api is None:
        return None
    is_attribute_allowed, _ = api
    return is_attribute_allowed(
        _subject(user),
        MANAGE_ACTION,
        _resource(context_type, context_key, persisted=False),
        context=_context('create'),
    )
