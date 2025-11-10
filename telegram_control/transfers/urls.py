from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ChannelSourceViewSet, ChannelTargetViewSet, TransferJobViewSet

router = DefaultRouter()
router.register("sources", ChannelSourceViewSet, basename="channel-source")
router.register("targets", ChannelTargetViewSet, basename="channel-target")
router.register("jobs", TransferJobViewSet, basename="transfer-job")

urlpatterns = [
    path("", include(router.urls)),
]

