
# ============================================================================
# apps/notifications/views.py
# ============================================================================

from django.utils import timezone

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Notification
from .serializers import NotificationSerializer
from .utils import update_unread_count


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet for managing notifications.
    """

    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Return notifications belonging to the current user."""
        return Notification.objects.filter(
            recipient=self.request.user
        ).select_related("sender")

    @action(detail=False, methods=["get"])
    def unread(self, request):
        """Return unread notifications and their count."""
        notifications = self.get_queryset().filter(is_read=False)

        serializer = self.get_serializer(
            notifications,
            many=True,
        )

        return Response({
            "count": notifications.count(),
            "results": serializer.data,
        })

    @action(detail=False, methods=["post"])
    def mark_all_read(self, request):
        """Mark all notifications belonging to the user as read."""
        updated = self.get_queryset().filter(
            is_read=False
        ).update(
            is_read=True,
            read_at=timezone.now(),
        )

        if updated:
            update_unread_count(request.user.id)

        return Response({
            "message": f"{updated} notifications marked as read"
        })

    @action(detail=True, methods=["post"])
    def mark_read(self, request, pk=None):
        """Mark one notification as read."""
        notification = self.get_object()

        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(
                update_fields=["is_read", "read_at"]
            )

            update_unread_count(request.user.id)

        return Response({
            "message": "Notification marked as read"
        })

    @action(detail=True, methods=["delete"])
    def delete_notification(self, request, pk=None):
        """Delete one notification."""
        notification = self.get_object()
        notification.delete()

        update_unread_count(request.user.id)

        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["delete"])
    def clear_all(self, request):
        """Delete all notifications belonging to the user."""
        deleted_count = self.get_queryset().delete()[0]

        if deleted_count:
            update_unread_count(request.user.id)

        return Response({
            "message": f"{deleted_count} notifications cleared"
        })
