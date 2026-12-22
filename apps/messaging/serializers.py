from rest_framework import serializers

from apps.messaging.models import Conversation, Message
from apps.users.models import User


class MessageUserSerializer(serializers.ModelSerializer):
    """Minimal user information displayed alongside a private message."""

    class Meta:
        model = User
        fields = [
            'id',
            'username',
            'avatar',
            'is_online',
            'last_seen',
        ]
        read_only_fields = fields


class MessageSerializer(serializers.ModelSerializer):
    """Serialize individual private messages."""

    sender = MessageUserSerializer(read_only=True)

    class Meta:
        model = Message
        fields = [
            'id',
            'conversation',
            'sender',
            'content',
            'is_read',
            'read_at',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'conversation',
            'sender',
            'is_read',
            'read_at',
            'created_at',
            'updated_at',
        ]


class ConversationSerializer(serializers.ModelSerializer):
    """Serialize conversations and user-specific conversation details."""

    participant_one = MessageUserSerializer(read_only=True)
    participant_two = MessageUserSerializer(read_only=True)

    latest_message = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            'id',
            'participant_one',
            'participant_two',
            'latest_message',
            'unread_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_latest_message(self, obj):
        message = obj.messages.order_by('-created_at').first()

        if message is None:
            return None

        return MessageSerializer(message, context=self.context).data

    def get_unread_count(self, obj):
        request = self.context.get('request')

        if request is None or not request.user.is_authenticated:
            return 0

        return obj.messages.filter(
            is_read=False
        ).exclude(
            sender=request.user
        ).count()