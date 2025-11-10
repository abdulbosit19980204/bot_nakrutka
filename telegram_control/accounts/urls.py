from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import TelegramAccountViewSet

router = DefaultRouter()
router.register("", TelegramAccountViewSet, basename="telegram-account")

urlpatterns = [
    path("", include(router.urls)),
]

