from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from . import services


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AnonRateThrottle])
def liqpay_callback(request):
    try:
        p = services.handle_liqpay_callback(request.data["data"], request.data["signature"])
    except PermissionError:
        return Response({"detail": "invalid signature"}, status=403)
    return Response({"status": p.status})
