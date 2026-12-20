from rest_framework import permissions, serializers, viewsets

from apps.catalog.models import Material

from .models import Printer


class IsMaker(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in ("maker", "admin")


class PrinterSerializer(serializers.ModelSerializer):
    class Meta:
        model = Printer
        exclude = ["owner"]


class PrinterViewSet(viewsets.ModelViewSet):
    serializer_class = PrinterSerializer
    permission_classes = [IsMaker]

    def get_queryset(self):
        return Printer.objects.filter(owner=self.request.user).prefetch_related("loaded_materials")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class MaterialSerializer(serializers.ModelSerializer):
    class Meta:
        model = Material
        fields = ["id", "code", "name", "technology", "price_per_kg", "colors"]


class MaterialViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Material.objects.filter(is_active=True)
    serializer_class = MaterialSerializer
    permission_classes = [permissions.AllowAny]
