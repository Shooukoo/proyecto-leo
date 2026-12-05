from django.db import transaction
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from . import metricas
from .filters import PedidoFilter
from .models import Cliente, Direccion, HistorialEstado, Pedido
from .permissions import (
    EsCliente,
    EsGestion,
    LecturaGestionOAltaCliente,
    LecturaOGestion,
    PuedeCambiarEstado,
)
from .serializers import (
    AvisoSerializer,
    CambioEstadoSerializer,
    ClienteSerializer,
    DireccionSerializer,
    FichaPropiaSerializer,
    FiltroMetricasSerializer,
    HistorialEstadoSerializer,
    PedidoSerializer,
)


class AlcanceClienteMixin:
    """`cliente` solo ve lo suyo y `repartidor` lo asignado; gestión ve todo."""

    campo_cliente = "usuario_id"
    campo_repartidor = None

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.role == "cliente":
            return qs.filter(**{self.campo_cliente: user.id})
        if user.role == "repartidor":
            if not self.campo_repartidor:
                return qs.none()
            return qs.filter(**{self.campo_repartidor: user.id})
        return qs


class ClienteViewSet(AlcanceClienteMixin, viewsets.ModelViewSet):
    queryset = Cliente.objects.prefetch_related("direcciones")
    serializer_class = ClienteSerializer
    permission_classes = [LecturaOGestion]
    search_fields = ["nombre", "telefono", "email"]
    ordering_fields = ["nombre", "creado"]

    @extend_schema(request=FichaPropiaSerializer, responses=ClienteSerializer)
    @action(detail=False, methods=["get", "post"], permission_classes=[EsCliente])
    def me(self, request):
        """Ficha del cliente autenticado. POST la crea si no existe; nunca la modifica."""
        if request.method == "GET":
            ficha = Cliente.objects.filter(usuario_id=request.user.id).first()
            if not ficha:
                raise NotFound("Tu cuenta no tiene ficha de cliente.")
            return Response(ClienteSerializer(ficha).data)
        entrada = FichaPropiaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        ficha, creada = Cliente.objects.get_or_create(
            usuario_id=request.user.id,
            defaults={**entrada.validated_data, "email": request.user.email},
        )
        codigo = status.HTTP_201_CREATED if creada else status.HTTP_200_OK
        return Response(ClienteSerializer(ficha).data, status=codigo)


class DireccionViewSet(AlcanceClienteMixin, viewsets.ModelViewSet):
    campo_cliente = "cliente__usuario_id"
    queryset = Direccion.objects.select_related("cliente")
    serializer_class = DireccionSerializer
    permission_classes = [LecturaGestionOAltaCliente]
    filterset_fields = ["cliente", "ciudad", "estado", "codigo_postal"]
    search_fields = ["calle", "colonia", "ciudad"]
    ordering_fields = ["ciudad", "colonia"]


class PedidoViewSet(AlcanceClienteMixin, viewsets.ModelViewSet):
    campo_cliente = "cliente__usuario_id"
    campo_repartidor = "repartidor_id"
    queryset = Pedido.objects.select_related(
        "cliente", "direccion_origen", "direccion_destino__cliente"
    )
    serializer_class = PedidoSerializer
    permission_classes = [LecturaGestionOAltaCliente]
    filterset_class = PedidoFilter
    search_fields = ["descripcion", "cliente__nombre", "direccion_destino__colonia"]
    ordering_fields = ["creado", "prioridad", "peso_kg", "estado"]

    def get_permissions(self):
        if self.action == "cambiar_estado":
            return [PuedeCambiarEstado()]
        return super().get_permissions()

    @extend_schema(request=CambioEstadoSerializer, responses=PedidoSerializer)
    @action(detail=True, methods=["post"], url_path="cambiar-estado")
    def cambiar_estado(self, request, pk=None):
        pedido = self.get_object()
        entrada = CambioEstadoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        nuevo = entrada.validated_data["estado"]
        if not pedido.puede_pasar_a(nuevo):
            return Response(
                {"estado": f"Transición inválida: {pedido.estado} → {nuevo}."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            HistorialEstado.objects.create(
                pedido=pedido,
                estado_anterior=pedido.estado,
                estado_nuevo=nuevo,
                usuario_id=request.user.id,
                comentario=entrada.validated_data.get("comentario", ""),
            )
            pedido.estado = nuevo
            pedido.save(update_fields=["estado", "actualizado"])
        return Response(self.get_serializer(pedido).data)

    @extend_schema(responses=HistorialEstadoSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def historial(self, request, pk=None):
        pedido = self.get_object()
        return Response(HistorialEstadoSerializer(pedido.historial.all(), many=True).data)

    @extend_schema(responses=AvisoSerializer(many=True), filters=False)
    @action(detail=False, pagination_class=None)
    def avisos(self, request):
        """Últimos 30 cambios de estado de los pedidos visibles para el usuario."""
        cambios = HistorialEstado.objects.filter(pedido__in=self.get_queryset())
        cambios = cambios.select_related("pedido").order_by("-fecha", "-id")[:30]
        return Response(AvisoSerializer(cambios, many=True).data)

    @extend_schema(
        parameters=[FiltroMetricasSerializer], responses=OpenApiTypes.OBJECT, filters=False
    )
    @action(detail=False, permission_classes=[EsGestion], pagination_class=None)
    def metricas(self, request):
        entrada = FiltroMetricasSerializer(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        filtros = {"desde": "creado__date__gte", "hasta": "creado__date__lte"}
        filtros["ciudad"] = "direccion_destino__ciudad__iexact"
        pedidos = Pedido.objects.filter(
            **{filtros[k]: v for k, v in entrada.validated_data.items()}
        )
        return Response(metricas.calcular(pedidos))
