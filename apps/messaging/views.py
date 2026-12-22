
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.messaging.models import Conversation, Message
from apps.messaging.serializers import (
    ConversationSerializer,
    MessageSerializer,
)
from apps.users.models import User


class ConversationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """
    API endpoints for one-to-one private conversations.

    Supported operations:
    - GET: List conversations.
    - GET: Retrieve a conversation.
    - POST: Create or retrieve a conversation.
    - GET: Retrieve conversation messages.
    - POST: Send a message.
    - POST: Mark messages as read.
    """

    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user

        return Conversation.objects.filter(
            Q(participant_one=user) |
            Q(participant_two=user)
        ).select_related(
            'participant_one',
            'participant_two',
        ).prefetch_related('messages')

    def create(self, request, *args, **kwargs):
        recipient_id = request.data.get('recipient_id')

        if not recipient_id:
            return Response(
                {'error': 'recipient_id is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            recipient = User.objects.get(pk=recipient_id)
        except (User.DoesNotExist, ValueError, TypeError):
            return Response(
                {'error': 'Recipient not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if recipient.pk == request.user.pk:
            return Response(
                {
                    'error': (
                        'You cannot start a conversation '
                        'with yourself.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        conversation, created = (
            Conversation.get_or_create_for_users(
                request.user,
                recipient,
            )
        )

        serializer = self.get_serializer(conversation)

        return Response(
            serializer.data,
            status=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            ),
        )

    @action(detail=True, methods=['get', 'post'])
    def messages(self, request, pk=None):
        """
        GET: Retrieve conversation messages.
        POST: Send a new message.
        """

        conversation = self.get_object()

        if request.method == 'GET':
            messages = conversation.messages.select_related(
                'sender'
            ).order_by('created_at', 'id')

            serializer = MessageSerializer(
                messages,
                many=True,
                context={'request': request},
            )

            return Response(serializer.data)

        content = request.data.get('content')

        if not isinstance(content, str) or not content.strip():
            return Response(
                {'error': 'Message content cannot be empty.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        content = content.strip()

        if len(content) > 5000:
            return Response(
                {'error': 'Message cannot exceed 5000 characters.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            message = Message.objects.create(
                conversation=conversation,
                sender=request.user,
                content=content,
            )

            conversation.save(update_fields=['updated_at'])

        serializer = MessageSerializer(
            message,
            context={'request': request},
        )

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        """
        Mark messages received from the other participant as read.
        """

        conversation = self.get_object()

        now = timezone.now()

        updated_count = conversation.messages.filter(
            is_read=False
        ).exclude(
            sender=request.user
        ).update(
            is_read=True,
            read_at=now,
        )

        return Response({
            'message': 'Messages marked as read.',
            'updated_count': updated_count,
        })
