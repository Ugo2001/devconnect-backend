
from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Conversation(models.Model):
    """One-to-one private conversation between two users."""

    participant_one = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='conversations_as_participant_one'
    )
    participant_two = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='conversations_as_participant_two'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'messaging_conversations'
        ordering = ['-updated_at']
        constraints = [
            models.UniqueConstraint(
                fields=['participant_one', 'participant_two'],
                name='unique_messaging_participant_pair'
            ),
            models.CheckConstraint(
    		check=Q(participant_one__lt=F('participant_two')),
    		name='messaging_participants_ordered'
	    ),
        ]
        indexes = [
            models.Index(fields=['participant_one', '-updated_at']),
            models.Index(fields=['participant_two', '-updated_at']),
        ]

    def __str__(self):
        return (
            f"Conversation {self.pk}: "
            f"{self.participant_one} and {self.participant_two}"
        )

    def has_participant(self, user):
        return user.pk in (
            self.participant_one_id,
            self.participant_two_id
        )

    @classmethod
    def get_or_create_for_users(cls, user_a, user_b):
        """Return the unique conversation for two distinct users."""

        if user_a.pk == user_b.pk:
            raise ValueError("Users cannot start a conversation with themselves.")

        participant_one, participant_two = sorted(
            [user_a, user_b],
            key=lambda user: user.pk
        )

        return cls.objects.get_or_create(
            participant_one=participant_one,
            participant_two=participant_two
        )


class Message(models.Model):
    """A message sent within a private conversation."""

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_private_messages'
    )

    content = models.TextField(max_length=5000)

    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'messaging_messages'
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['conversation', 'created_at']),
            models.Index(fields=['conversation', 'is_read']),
            models.Index(fields=['sender', '-created_at']),
        ]

    def __str__(self):
        return f"Message {self.pk} from {self.sender}"
