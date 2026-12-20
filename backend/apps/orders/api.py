from django.db import transaction
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.billing import services as pay
from core.order_fsm import S, TransitionError
from core.stl import STLError

from . import services
from .models import Batch, BatchItem, Order, OrderItem

ALLOWED_EXT = (".stl",)
MAX_SIZE = 100 * 1024 * 1024


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ["id", "model_file", "file_name", "material", "color", "layer_height", "infill",
                  "quantity", "volume_mm3", "size_x", "size_y", "size_z", "watertight", "quote", "price"]
        read_only_fields = ["file_name", "volume_mm3", "size_x", "size_y", "size_z", "watertight", "quote", "price"]

    def validate_model_file(self, f):
        if not f.name.lower().endswith(ALLOWED_EXT):
            raise serializers.ValidationError("Підтримуються лише файли STL")
        if f.size > MAX_SIZE:
            raise serializers.ValidationError("Розмір файлу перевищує 100 МБ")
        return f

    def validate(self, attrs):
        if not 0.05 <= attrs.get("layer_height", 0.2) <= 0.4:
            raise serializers.ValidationError({"layer_height": "Допустимо від 0,05 до 0,4 мм"})
        if not 0 <= attrs.get("infill", 0.2) <= 1:
            raise serializers.ValidationError({"infill": "Заповнення задається від 0 до 1"})
        return attrs


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = ["id", "status", "urgent", "delivery_address", "total", "created_at", "items"]
        read_only_fields = ["status", "total"]


class IsOwnerOrAdmin(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        return request.user.role == "admin" or obj.client_id == request.user.id


class OrderViewSet(viewsets.ModelViewSet):
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrAdmin]
    filterset_fields = ["status"]

    def get_queryset(self):
        qs = Order.objects.prefetch_related("items")
        return qs if self.request.user.role == "admin" else qs.filter(client=self.request.user)

    def perform_create(self, serializer):
        serializer.save(client=self.request.user)

    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def items(self, request, pk=None):
        order = self.get_object()
        if order.status not in (S.DRAFT.value, S.QUOTED.value):
            return Response({"detail": "Замовлення вже оплачено"}, status=409)
        ser = OrderItemSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        item = ser.save(order=order, file_name=request.data["model_file"].name)
        try:
            services.analyze_item(item)
        except STLError as e:
            item.delete()
            return Response({"model_file": str(e)}, status=400)
        if order.status == S.QUOTED.value:
            order.transition(S.DRAFT, note="Додано позицію")
        return Response(OrderItemSerializer(item).data, status=201)

    @action(detail=True, methods=["post"])
    def quote(self, request, pk=None):
        order = self.get_object()
        total = services.quote_order(order)
        return Response({"total": str(total), "order": OrderSerializer(order).data})

    @action(detail=True, methods=["post"])
    def checkout(self, request, pk=None):
        order = self.get_object()
        if order.status != S.QUOTED.value:
            return Response({"detail": "Спочатку розрахуйте вартість"}, status=409)
        return Response(pay.checkout_payload(order))

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        order = self.get_object()
        try:
            pay.complete_order(order)
        except TransitionError as e:
            return Response({"detail": str(e)}, status=409)
        return Response(OrderSerializer(order).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        order = self.get_object()
        with transaction.atomic():
            if order.status in (S.DRAFT.value, S.QUOTED.value):
                order.transition(S.CANCELLED)
            elif order.status in (S.PAID.value, S.QUEUED.value):
                BatchItem.objects.filter(order_item__order=order).delete()
                pay.refund_order(order, "скасовано замовником")
            else:
                return Response({"detail": "Замовлення вже друкується"}, status=409)
        return Response(OrderSerializer(order).data)


class BatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Batch
        fields = ["id", "printer", "material", "layout", "utilization", "est_hours",
                  "planned_start", "planned_end", "status"]


class MakerBatchViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Черга пакетів друку виробника."""
    serializer_class = BatchSerializer

    def get_queryset(self):
        return Batch.objects.filter(printer__owner=self.request.user).order_by("planned_start")

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        return self._move(Batch.Status.PRINTING, S.PRINTING)

    @action(detail=True, methods=["post"])
    def done(self, request, pk=None):
        return self._move(Batch.Status.DONE, S.QC)

    @action(detail=True, methods=["post"])
    def failed(self, request, pk=None):
        """Брак: позиції повертаються в оплачені для повторного нестингу."""
        return self._move(Batch.Status.FAILED, S.QUEUED)

    @transaction.atomic
    def _move(self, batch_status, order_status):
        batch = self.get_object()
        batch.status = batch_status
        batch.save(update_fields=["status"])
        orders = {bi.order_item.order for bi in batch.items.select_related("order_item__order")}
        for o in orders:
            try:
                o.transition(order_status, actor=self.request.user)
            except TransitionError:
                pass  # замовлення з кількох пакетів переходить після останнього
        return Response(BatchSerializer(batch).data, status=status.HTTP_200_OK)
