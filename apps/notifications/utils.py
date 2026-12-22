
# ============================================================================
# apps/notifications/utils.py
# ============================================================================

import json

from rest_framework.renderers import JSONRenderer
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from .models import Notification
from .serializers import NotificationSerializer


def _send_to_user_group(user_id, event):
    """Send an event to an authenticated user's notification group."""
    try:
        channel_layer = get_channel_layer()

        if channel_layer is None:
            return False

        async_to_sync(channel_layer.group_send)(
            f"notifications_{user_id}",
            event,
        )
        return True

    except Exception as exc:
        print(f"WebSocket event delivery failed for user {user_id}: {exc}")
        return False


def send_notification_to_user(user_id, notification):
    """Send a serialized notification to a user via WebSocket."""
    try:
        serialized_notification = json.loads(
            JSONRenderer().render(
                NotificationSerializer(notification).data
            )
        ).data

        return _send_to_user_group(
            user_id,
            {
                "type": "notification_message",
                "notification": dict(serialized_notification),
            },
        )

    except Exception as exc:
        print(f"WebSocket notification serialization failed: {exc}")
        return False


def update_unread_count(user_id):
    """Broadcast the user's current unread notification count."""
    try:
        count = Notification.objects.filter(
            recipient_id=user_id,
            is_read=False,
        ).count()

        return _send_to_user_group(
            user_id,
            {
                "type": "unread_count_update",
                "count": count,
            },
        )

    except Exception as exc:
        print(f"Unread count update failed for user {user_id}: {exc}")
        return False


def create_notification(
    recipient,
    sender=None,
    notification_type=None,
    title=None,
    message=None,
    link="",
    data=None,
    **kwargs,
):
    """
    Create a notification and attempt WebSocket delivery.

    Supports the newer argument format and selected legacy keywords:
    actor, verb, target, and action_object.
    """

    if data is None:
        data = {}

    # Handle legacy actor/verb/target arguments.
    if "actor" in kwargs:
        sender = kwargs["actor"]

    if "verb" in kwargs and not title:
        title = kwargs["verb"].title()
        message = kwargs["verb"]

    if "target" in kwargs and not link:
        target = kwargs["target"]

        if hasattr(target, "slug"):
            link = (
                f"/{target.__class__.__name__.lower()}s/"
                f"{target.slug}"
            )

    if not notification_type:
        notification_type = "system"

    if not title:
        title = "New Notification"

    if not message:
        message = "You have a new notification"

    notification = Notification.objects.create(
        recipient=recipient,
        sender=sender,
        notification_type=notification_type,
        title=title,
        message=message,
        link=link,
        data=data,
    )

    # Database creation remains successful even if WebSocket delivery fails.
    send_notification_to_user(recipient.id, notification)
    update_unread_count(recipient.id)

    return notification
