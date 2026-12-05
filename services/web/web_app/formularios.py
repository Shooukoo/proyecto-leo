"""Formularios HTML. La validación de negocio la hacen las APIs; aquí van tipos y obligatorios."""

from django import forms

PRIORIDADES = [("normal", "Normal"), ("baja", "Baja"), ("alta", "Alta"), ("urgente", "Urgente")]
ROLES = [
    ("cliente", "cliente"),
    ("repartidor", "repartidor"),
    ("operador", "operador"),
    ("gerente", "gerente"),
    ("admin_sistema", "admin_sistema"),
]


def aplicar_errores(form, error):
    """Pinta los errores devueltos por la API en el campo que corresponda."""
    for campo, mensaje in error.errores():
        if campo in form.fields:
            form.add_error(campo, mensaje)
        else:
            form.add_error(None, f"{campo}: {mensaje}" if campo else mensaje)


def clave(label="Contraseña", **kwargs):
    return forms.CharField(label=label, widget=forms.PasswordInput, strip=False, **kwargs)


class LoginForm(forms.Form):
    email = forms.EmailField(label="Correo")
    password = clave()


class RegistroForm(forms.Form):
    first_name = forms.CharField(label="Nombre", max_length=60)
    last_name = forms.CharField(label="Apellidos", max_length=59, required=False)
    email = forms.EmailField(label="Correo")
    telefono = forms.CharField(label="Teléfono", max_length=20)
    password = clave(help_text="Al menos 8 caracteres.")


class FichaForm(forms.Form):
    nombre = forms.CharField(label="Nombre", max_length=120)
    telefono = forms.CharField(label="Teléfono", max_length=20)


class ClienteForm(FichaForm):
    email = forms.EmailField(label="Correo", required=False)
    usuario_id = forms.IntegerField(
        label="ID de usuario",
        min_value=1,
        required=False,
        help_text="Vincula la cuenta de acceso del cliente.",
    )


class DireccionForm(forms.Form):
    calle = forms.CharField(label="Calle", max_length=150)
    numero = forms.CharField(label="Número", max_length=20)
    colonia = forms.CharField(label="Colonia", max_length=100)
    ciudad = forms.CharField(label="Ciudad", max_length=100)
    codigo_postal = forms.CharField(label="Código postal", max_length=5, help_text="5 dígitos.")
    estado = forms.CharField(label="Estado", max_length=100, initial="Michoacán")
    referencias = forms.CharField(label="Referencias", required=False)
    latitud = forms.DecimalField(label="Latitud", required=False, max_digits=9, decimal_places=6)
    longitud = forms.DecimalField(label="Longitud", required=False, max_digits=9, decimal_places=6)

    def datos(self):
        datos = dict(self.cleaned_data)
        for campo in ("latitud", "longitud"):
            datos[campo] = None if datos[campo] is None else str(datos[campo])
        return datos


def _opciones(pares, vacio):
    return [("", vacio), *pares]


class EnvioForm(forms.Form):
    """Datos de un envío; el cliente usa estos campos y gestión les suma los suyos."""

    direccion_origen = forms.ChoiceField(label="Dirección de origen")
    direccion_destino = forms.ChoiceField(label="Dirección de destino")
    destinatario_nombre = forms.CharField(label="Quién recibe", max_length=120, required=False)
    destinatario_telefono = forms.CharField(
        label="Teléfono de quien recibe", max_length=20, required=False
    )
    descripcion = forms.CharField(label="Descripción", max_length=255, required=False)
    peso_kg = forms.DecimalField(label="Peso (kg)", min_value=0.01, max_digits=7, decimal_places=2)
    prioridad = forms.ChoiceField(label="Prioridad", choices=PRIORIDADES)
    es_cod = forms.BooleanField(label="Pago contra entrega", required=False)
    monto_cod = forms.DecimalField(
        label="Monto a cobrar",
        required=False,
        max_digits=10,
        decimal_places=2,
        help_text="Solo si es contra entrega.",
    )

    def __init__(self, *args, origenes=(), destinos=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["direccion_origen"].choices = _opciones(origenes, "Elige una dirección")
        self.fields["direccion_destino"].choices = _opciones(destinos, "Elige una dirección")

    def datos(self):
        datos = dict(self.cleaned_data)
        datos["peso_kg"] = str(datos["peso_kg"])
        datos["monto_cod"] = None if datos["monto_cod"] is None else str(datos["monto_cod"])
        return datos


class PedidoForm(EnvioForm):
    repartidor_id = forms.ChoiceField(label="Repartidor", required=False)

    field_order = ["direccion_origen", "direccion_destino", "repartidor_id"]

    def __init__(self, *args, repartidores=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["repartidor_id"].choices = _opciones(repartidores, "Sin asignar")

    def datos(self):
        datos = super().datos()
        datos["repartidor_id"] = datos["repartidor_id"] or None
        return datos


class UsuarioForm(forms.Form):
    email = forms.EmailField(label="Correo")
    password = clave(required=False, help_text="Obligatoria al crear.")
    first_name = forms.CharField(label="Nombre", max_length=150, required=False)
    last_name = forms.CharField(label="Apellidos", max_length=150, required=False)
    telefono = forms.CharField(label="Teléfono", max_length=20, required=False)
    rol = forms.ChoiceField(label="Rol", choices=ROLES)
    is_active = forms.BooleanField(label="Usuario activo", required=False, initial=True)


class EntregaForm(forms.Form):
    recibe = forms.CharField(label="Nombre de quien recibe", max_length=120)
    comentario = forms.CharField(label="Comentario", max_length=255, required=False)
    foto = forms.FileField(
        label="Foto",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/*", "capture": "environment"}),
    )
    firma = forms.CharField(required=False, widget=forms.HiddenInput)
    latitud = forms.FloatField(
        required=False, min_value=-90, max_value=90, widget=forms.HiddenInput
    )
    longitud = forms.FloatField(
        required=False, min_value=-180, max_value=180, widget=forms.HiddenInput
    )


class IncidenciaForm(forms.Form):
    motivo = forms.CharField(
        label="Motivo",
        max_length=120,
        widget=forms.TextInput(attrs={"list": "motivos", "placeholder": "Ej. nadie en casa"}),
    )
    comentario = forms.CharField(
        label="Comentario", max_length=130, required=False, widget=forms.Textarea(attrs={"rows": 3})
    )


class PosicionForm(forms.Form):
    latitud = forms.FloatField(min_value=-90, max_value=90)
    longitud = forms.FloatField(min_value=-180, max_value=180)


class FiltroReporteForm(forms.Form):
    desde = forms.DateField(label="Desde", required=False, widget=forms.DateInput({"type": "date"}))
    hasta = forms.DateField(label="Hasta", required=False, widget=forms.DateInput({"type": "date"}))
    ciudad = forms.CharField(label="Ciudad", required=False, max_length=100)

    def params(self):
        self.is_valid()
        return {k: str(v) for k, v in getattr(self, "cleaned_data", {}).items() if v}
