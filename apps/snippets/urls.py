from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    SnippetViewSet,
    SnippetCommentViewSet,
    LanguageViewSet,
)

router = DefaultRouter()

# Register specific prefixes before the empty prefix.
router.register(r'comments', SnippetCommentViewSet, basename='snippet-comment')
router.register(r'languages', LanguageViewSet, basename='language')
router.register(r'', SnippetViewSet, basename='snippet')

urlpatterns = [
    path('', include(router.urls)),
]