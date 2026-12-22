
from django.contrib.auth import get_user_model
from django.db import transaction
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from PIL import Image, UnidentifiedImageError

from .models import UserProfile

User = get_user_model()


class UserRegistrationSerializer(serializers.ModelSerializer):
    """Serializer for user registration."""

    password = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'}
    )

    password_confirm = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'}
    )

    email = serializers.EmailField(required=True)

    class Meta:
        model = User
        fields = (
            'username',
            'email',
            'password',
            'password_confirm',
            'first_name',
            'last_name',
        )
        extra_kwargs = {
            'first_name': {'required': True},
            'last_name': {'required': True},
        }

    def validate_username(self, value):
        """Validate username uniqueness and format."""

        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(
                "A user with this username already exists."
            )

        if len(value) < 3:
            raise serializers.ValidationError(
                "Username must be at least 3 characters long."
            )

        if not value.replace('_', '').replace('-', '').isalnum():
            raise serializers.ValidationError(
                "Username can only contain letters, numbers, underscores, and hyphens."
            )

        return value

    def validate_email(self, value):
        """Validate email uniqueness."""

        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "A user with this email already exists."
            )

        return value.lower()

    def validate_password(self, value):
        """Validate password against Django's password validators."""

        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))

        return value

    def validate(self, attrs):
        """Ensure password confirmation matches."""

        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({
                'password_confirm': 'Passwords do not match.'
            })

        return attrs

    def create(self, validated_data):
        """Create a new user."""

        validated_data.pop('password_confirm')

        return User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=validated_data.get('first_name', ''),
            last_name=validated_data.get('last_name', '')
        )


class UserProfileSerializer(serializers.ModelSerializer):
    """Serializer for extended professional profile information."""

    class Meta:
        model = UserProfile
        fields = (
            'job_title',
            'company',
            'skills',
            'languages',
            'experience_years',
            'linkedin_url',
            'portfolio_url',
        )


class UserSerializer(serializers.ModelSerializer):
    """Serializer for user details, including professional information."""

    total_followers = serializers.IntegerField(read_only=True)
    total_following = serializers.IntegerField(read_only=True)
    total_posts = serializers.IntegerField(read_only=True)

    profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'avatar',
            'bio',
            'location',
            'website',
            'github_username',
            'twitter_handle',
            'profile',
            'total_followers',
            'total_following',
            'total_posts',
        )
        read_only_fields = ('id',)

    def get_profile(self, obj):
        """Return professional profile data when a profile exists."""

        try:
            profile = obj.profile
        except UserProfile.DoesNotExist:
            return None

        return UserProfileSerializer(profile).data


class UserUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating user and extended profile information."""

    profile = UserProfileSerializer(required=False)
    def validate_avatar(self, value):
        """Validate uploaded profile images."""

        # Allow users to remove their profile picture.
        if value is None:
            return value

        max_size = 5 * 1024 * 1024
        allowed_formats = {"JPEG", "PNG", "WEBP"}

        if value.size > max_size:
            raise serializers.ValidationError(
                "Profile picture must not exceed 5 MB."
            )

        try:
            image = Image.open(value)
            image.verify()

            if image.format not in allowed_formats:
                raise serializers.ValidationError(
                    "Only JPEG, PNG, and WebP images are accepted."
                )

        except UnidentifiedImageError:
            raise serializers.ValidationError(
                "Please upload a valid image."
            )
        except OSError:
            raise serializers.ValidationError(
                "The uploaded image is corrupted or invalid."
            )
        finally:
            value.seek(0)

        return value

    class Meta:
        model = User
        fields = (
            'first_name',
            'last_name',
            'bio',
            'location',
            'website',
            'github_username',
            'twitter_handle',
            'avatar',
            'profile',
        )

    @transaction.atomic
    def update(self, instance, validated_data):
        """Update user fields and, when supplied, nested profile fields."""

        profile_data = validated_data.pop('profile', None)

        instance = super().update(instance, validated_data)

        if profile_data is not None:
            profile, created = UserProfile.objects.get_or_create(
                user=instance
            )

            for field, value in profile_data.items():
                setattr(profile, field, value)

            profile.save()

        return instance
