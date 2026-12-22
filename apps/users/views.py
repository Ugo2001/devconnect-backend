
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q, F

from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response

from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import (
    UserRegistrationSerializer,
    UserSerializer,
    UserUpdateSerializer,
)

from .models import Follow

User = get_user_model()


class UserViewSet(viewsets.ModelViewSet):
    """ViewSet for user operations."""

    queryset = User.objects.all().order_by('-created_at')

    def get_serializer_class(self):
        if self.action == 'create':
            return UserRegistrationSerializer

        if self.action in ['update', 'partial_update']:
            return UserUpdateSerializer

        return UserSerializer

    def get_permissions(self):
        """Set permissions based on action."""

        if self.action == 'create':
            return [permissions.AllowAny()]

        if self.action in ['update', 'partial_update', 'destroy', 'me']:
            return [permissions.IsAuthenticated()]

        return [permissions.IsAuthenticatedOrReadOnly()]

    def get_queryset(self):
        """Annotate users with relationship and post counts."""

        return User.objects.annotate(
            total_followers=Count(
                'followers',
                distinct=True
            ),
            total_following=Count(
                'following',
                distinct=True
            ),
            total_posts=Count(
                'posts',
                filter=Q(posts__status='published'),
                distinct=True
            )
        )

    def create(self, request, *args, **kwargs):
        """Register a new user."""

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        refresh = RefreshToken.for_user(user)

        user_serializer = UserSerializer(user)

        return Response(
            {
                'user': user_serializer.data,
                'tokens': {
                    'refresh': str(refresh),
                    'access': str(refresh.access_token),
                },
                'message': 'Registration successful!'
            },
            status=status.HTTP_201_CREATED
        )

    def update(self, request, *args, **kwargs):
        """Update user profile, allowing only the owner."""

        instance = self.get_object()

        if instance != request.user:
            return Response(
                {
                    'detail': 'You can only update your own profile.'
                },
                status=status.HTTP_403_FORBIDDEN
            )

        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        """Delete the authenticated user's account and reconcile follow counters."""

        with transaction.atomic():
            instance = self.get_object()

            if instance != request.user:
                return Response(
                    {
                        'detail': 'You can only delete your own account.'
                    },
                    status=status.HTTP_403_FORBIDDEN
                )

            affected_user_ids = set(
                Follow.objects.filter(follower=instance)
                .exclude(following=instance)
                .values_list('following_id', flat=True)
            )
            affected_user_ids.update(
                Follow.objects.filter(following=instance)
                .exclude(follower=instance)
                .values_list('follower_id', flat=True)
            )

            response = super().destroy(request, *args, **kwargs)

            for user_id in affected_user_ids:
                User.objects.filter(pk=user_id).update(
                    following_count=Follow.objects.filter(
                        follower_id=user_id
                    ).count(),
                    followers_count=Follow.objects.filter(
                        following_id=user_id
                    ).count()
                )

            return response

    @action(detail=False, methods=['get'])
    def me(self, request):
        """Get the current user's profile."""

        serializer = self.get_serializer(request.user)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def follow(self, request, pk=None):
        """Follow another user and update relationship counters."""

        user_to_follow = self.get_object()

        if user_to_follow == request.user:
            return Response(
                {'detail': 'You cannot follow yourself.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():
            follow, created = Follow.objects.get_or_create(
                follower=request.user,
                following=user_to_follow
            )

            if not created:
                return Response(
                    {'detail': 'You are already following this user.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            User.objects.filter(pk=request.user.pk).update(
                following_count=F('following_count') + 1
            )

            User.objects.filter(pk=user_to_follow.pk).update(
                followers_count=F('followers_count') + 1
            )

        return Response(
            {'detail': 'Successfully followed user.'},
            status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=['post'])
    def unfollow(self, request, pk=None):
        """Unfollow a user and update relationship counters."""

        user_to_unfollow = self.get_object()

        with transaction.atomic():
            deleted_count, _ = Follow.objects.filter(
                follower=request.user,
                following=user_to_unfollow
            ).delete()

            if deleted_count == 0:
                return Response(
                    {'detail': 'You are not following this user.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            User.objects.filter(
                pk=request.user.pk,
                following_count__gt=0
            ).update(
                following_count=F('following_count') - 1
            )

            User.objects.filter(
                pk=user_to_unfollow.pk,
                followers_count__gt=0
            ).update(
                followers_count=F('followers_count') - 1
            )

        return Response(
            {'detail': 'Successfully unfollowed user.'},
            status=status.HTTP_200_OK
        )

    @action(detail=True, methods=['get'])
    def followers(self, request, pk=None):
        """Get users who follow the requested user."""

        target_user = self.get_object()

        followers = User.objects.filter(
            following__following=target_user
        ).annotate(
            total_followers=Count('followers', distinct=True),
            total_following=Count('following', distinct=True),
            total_posts=Count(
                'posts',
                filter=Q(posts__status='published'),
                distinct=True
            )
        )

        serializer = UserSerializer(
            followers,
            many=True,
            context=self.get_serializer_context()
        )

        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def following(self, request, pk=None):
        """Get users followed by the requested user."""

        target_user = self.get_object()

        following_users = User.objects.filter(
            followers__follower=target_user
        ).annotate(
            total_followers=Count('followers', distinct=True),
            total_following=Count('following', distinct=True),
            total_posts=Count(
                'posts',
                filter=Q(posts__status='published'),
                distinct=True
            )
        )

        serializer = UserSerializer(
            following_users,
            many=True,
            context=self.get_serializer_context()
        )

        return Response(serializer.data)
