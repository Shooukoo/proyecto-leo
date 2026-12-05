from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Cliente, Direccion, HistorialEstado, Pedido


class AltaPorClienteMixin:
    """Cuando escribe un rol `cliente`, la ficha sale de su token y no del cuerpo."""

    def _es_cliente(self):
        request = self.context.get("request")
        return getattr(getattr(request, "user", None), "role", None) == "cliente"

    def get_fields(self):
        fields = super().get_fields()
        if self._es_cliente():
            fields["cliente"] = serializers.PrimaryKeyRelatedField(read_only=True)
        return fields

    def _ficha_propia(self):
        ficha = Cliente.objects.filter(usuario_id=self.context["request"].user.id).first()
        if not ficha:
            raise serializers.ValidationError({"cliente": "Tu cuenta no tiene ficha de cliente."})
        return ficha


class DireccionSerializer(AltaPorClienteMixin, serializers.ModelSerializer):
    class Meta:
        model = Direccion
        fields = "__all__"

    def validate_codigo_postal(self, value):
        if not (value.isdigit() and len(value) == 5):
            raise serializers.ValidationError("El código postal debe tener 5 dígitos.")
        return value

    def validate(self, attrs):
        if self._es_cliente():
            attrs["cliente"] = self._ficha_propia()
        lat, lng = attrs.get("latitud"), attrs.get("longitud")
        if (lat is None) != (lng is None):
            raise serializers.ValidationError("Latitud y longitud deben enviarse juntas.")
        if lat is not None and not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise serializers.ValidationError("Coordenadas fuera de rango.")
        return attrs


class ClienteSerializer(serializers.ModelSerializer):
    direcciones = DireccionSerializer(many=True, read_only=True)

    class Meta:
        model = Cliente
        fields = ["id", "nombre", "telefono", "email", "usuario_id", "creado", "direcciones"]
        read_only_fields = ["creado"]


class HistorialEstadoSerializer(serializers.ModelSerializer):
    class Meta:
        model = HistorialEstado
        fields = "__all__"


class DireccionDetalleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Direccion
        exclude = ["id", "cliente"]


class RecibeSerializer(serializers.Serializer):
    nombre = serializers.CharField()
    telefono = serializers.CharField()


class PedidoSerializer(AltaPorClienteMixin, serializers.ModelSerializer):
    cliente_nombre = serializers.CharField(source="cliente.nombre", read_only=True)
    origen_detalle = DireccionDetalleSerializer(source="direccion_origen", read_only=True)
    destino_detalle = DireccionDetalleSerializer(source="direccion_destino", read_only=True)
    recibe = serializers.SerializerMethodField()

    class Meta:
        model = Pedido
        fields = "__all__"
        read_only_fields = ["folio", "estado", "creado", "actualizado"]

    @extend_schema_field(RecibeSerializer)
    def get_recibe(self, pedido):
        """Destinatario capturado en el pedido o, si no hay, la ficha dueña del destino."""
        if pedido.destinatario_nombre or pedido.destinatario_telefono:
            return {"nombre": pedido.destinatario_nombre, "telefono": pedido.destinatario_telefono}
        ficha = pedido.direccion_destino.cliente
        # Un cliente no ve el contacto de la ficha de otra persona.
        if self._es_cliente() and ficha.pk != pedido.cliente_id:
            return {"nombre": "", "telefono": ""}
        return {"nombre": ficha.nombre, "telefono": ficha.telefono}

    def validate(self, attrs):
        if self._es_cliente():
            ficha = self._ficha_propia()
            attrs["cliente"] = ficha
            attrs.pop("repartidor_id", None)
            for campo in ("direccion_origen", "direccion_destino"):
                if attrs[campo].cliente_id != ficha.pk:
                    raise serializers.ValidationError({campo: "La dirección debe ser tuya."})
        inst = self.instance
        es_cod = attrs.get("es_cod", inst.es_cod if inst else False)
        monto = attrs.get("monto_cod", inst.monto_cod if inst else None)
        if es_cod and (monto is None or monto <= 0):
            raise serializers.ValidationError(
                {"monto_cod": "Un pedido contra entrega requiere un monto mayor a 0."}
            )
        if not es_cod and monto is not None:
            raise serializers.ValidationError(
                {"monto_cod": "Solo los pedidos contra entrega llevan monto."}
            )
        cliente = attrs.get("cliente", inst.cliente if inst else None)
        destino = attrs.get("direccion_destino", inst.direccion_destino if inst else None)
        origen = attrs.get("direccion_origen", inst.direccion_origen if inst else None)
        if origen and destino and origen.pk == destino.pk:
            raise serializers.ValidationError("Origen y destino no pueden ser la misma dirección.")
        if cliente and origen and origen.cliente_id != cliente.pk:
            raise serializers.ValidationError(
                {"direccion_origen": "La dirección de origen debe pertenecer al cliente."}
            )
        return attrs


class CambioEstadoSerializer(serializers.Serializer):
    estado = serializers.ChoiceField(choices=Pedido.Estado.choices)
    comentario = serializers.CharField(max_length=255, required=False, allow_blank=True)


class FichaPropiaSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=120)
    telefono = serializers.CharField(max_length=20)


class AvisoSerializer(serializers.ModelSerializer):
    folio = serializers.UUIDField(source="pedido.folio", read_only=True)

    class Meta:
        model = HistorialEstado
        fields = ["id", "pedido", "folio", "estado_anterior", "estado_nuevo", "comentario", "fecha"]


class FiltroMetricasSerializer(serializers.Serializer):
    desde = serializers.DateField(required=False)
    hasta = serializers.DateField(required=False)
    ciudad = serializers.CharField(required=False)
