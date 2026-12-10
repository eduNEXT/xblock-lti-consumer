"""Optional explicit-check integration with Open edX AuthZ."""

from opaque_keys import InvalidKeyError
from opaque_keys.edx.keys import CourseKey

LTI_CONFIG_MANAGE_ACTION = 'lti_config.manage_config'
COURSE_CONTENT_ACTION = 'courses.edit_course_content'


def _load_authz_api():
    """Return the optional AuthZ user API, or None when unavailable."""
    try:
        from openedx_authz.api.users import is_user_allowed  # pylint: disable=import-outside-toplevel
    except ModuleNotFoundError as exc:
        if exc.name != 'openedx_authz':
            raise
        return None
    return is_user_allowed


def is_available():
    """Return whether the optional explicit AuthZ integration is installed."""
    return _load_authz_api() is not None


def _username(actor):
    return str(getattr(actor, 'username', '') or '')


def _context_checks(context_type, context_key):
    """Return explicit AuthZ checks for one Creation Context."""
    if context_type == 'course':
        try:
            course_key = CourseKey.from_string(context_key)
        except (InvalidKeyError, TypeError, ValueError):
            return ()
        return (
            (LTI_CONFIG_MANAGE_ACTION, f'lti-config:{course_key.org}:*'),
            (COURSE_CONTENT_ACTION, str(course_key)),
        )
    if context_type == 'organization':
        return ((LTI_CONFIG_MANAGE_ACTION, f'lti-config:{context_key}:*'),)
    if context_type == 'site':
        return ((LTI_CONFIG_MANAGE_ACTION, 'lti-config:*'),)
    return ()


def can_manage_context(actor, context_type, context_key=''):
    """Return whether explicit AuthZ checks allow a prospective context."""
    is_user_allowed = _load_authz_api()
    if is_user_allowed is None:
        return None
    username = _username(actor)
    return any(
        is_user_allowed(username, action, scope)
        for action, scope in _context_checks(context_type, context_key)
    )


def can_manage_configuration(actor, configuration):
    """Return whether explicit AuthZ checks allow a persisted configuration."""
    if configuration.context_type is None:
        return False
    return can_manage_context(
        actor,
        configuration.context_type,
        configuration.context_key or '',
    )


__all__ = [
    'can_manage_configuration',
    'can_manage_context',
    'is_available',
]
