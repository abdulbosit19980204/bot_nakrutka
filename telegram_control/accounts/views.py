import logging

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import TelegramAccount
from .serializers import TelegramAccountSerializer
from .telethon_utils import (
    TelegramFloodWait,
    TelegramInvalidCode,
    TelegramInvalidPhone,
    TelegramTwoFactorRequired,
    request_login_code,
    verify_login_code,
)

logger = logging.getLogger(__name__)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class TelegramAccountViewSet(viewsets.ModelViewSet):
    queryset = TelegramAccount.objects.all()
    serializer_class = TelegramAccountSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ["is_active", "status"]
    search_fields = ["name", "phone_number", "description"]
    ordering_fields = ["name", "created_at", "last_used_at", "status"]
    ordering = ["name"]

    @action(detail=True, methods=["post"])
    def send_code(self, request, pk=None):
        account = self.get_object()
        try:
            request_login_code(account)
        except TelegramFloodWait as exc:
            serializer = self.get_serializer(account)
            return Response(
                {
                    "detail": str(exc),
                    "wait_seconds": account.wait_seconds_remaining,
                    "account": serializer.data,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        except TelegramInvalidPhone:
            serializer = self.get_serializer(account)
            return Response(
                {"detail": "Invalid phone number.", "account": serializer.data},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as exc:  # pylint: disable=broad-except
            logger.exception("Failed to send login code for account %s", account.id)
            serializer = self.get_serializer(account)
            return Response(
                {
                    "detail": account.last_error or str(exc) or "Failed to send login code.",
                    "account": serializer.data,
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        serializer = self.get_serializer(account)
        return Response(serializer.data, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=["post"])
    def verify_code(self, request, pk=None):
        account = self.get_object()
        code = request.data.get("code")
        password = request.data.get("password")

        if not code:
            return Response(
                {"detail": "Code is required."}, status=status.HTTP_400_BAD_REQUEST
            )

        try:
            verify_login_code(account, code=code, password=password)
        except TelegramTwoFactorRequired:
            serializer = self.get_serializer(account)
            return Response(
                {
                    "detail": "Two-factor password required.",
                    "account": serializer.data,
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        except TelegramInvalidCode:
            serializer = self.get_serializer(account)
            return Response(
                {"detail": "Invalid or expired code.", "account": serializer.data},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except TelegramFloodWait as exc:
            serializer = self.get_serializer(account)
            return Response(
                {
                    "detail": str(exc),
                    "wait_seconds": account.wait_seconds_remaining,
                    "account": serializer.data,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        except Exception as exc:  # pylint: disable=broad-except
            logger.exception("Failed to verify login code for account %s", account.id)
            serializer = self.get_serializer(account)
            return Response(
                {
                    "detail": account.last_error or str(exc) or "Failed to verify login code.",
                    "account": serializer.data,
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        serializer = self.get_serializer(account)
        return Response(serializer.data, status=status.HTTP_200_OK)
