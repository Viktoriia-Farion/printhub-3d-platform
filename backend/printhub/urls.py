from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.billing.api import liqpay_callback
from apps.orders.api import MakerBatchViewSet, OrderViewSet
from apps.printers.api import MaterialViewSet, PrinterViewSet

router = DefaultRouter()
router.register("orders", OrderViewSet, basename="order")
router.register("maker/batches", MakerBatchViewSet, basename="batch")
router.register("maker/printers", PrinterViewSet, basename="printer")
router.register("materials", MaterialViewSet, basename="material")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/token/", TokenObtainPairView.as_view()),
    path("api/auth/refresh/", TokenRefreshView.as_view()),
    path("api/payments/liqpay/callback/", liqpay_callback),
    path("api/", include(router.urls)),
]
