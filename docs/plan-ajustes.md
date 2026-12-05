# Plan de ajustes (aplicado en la primera versión)

> Estado: 1, 2 y 4 aplicados. En 3, pedidos limita la **lectura** del repartidor a lo asignado (decisión D1), lo que hace innecesario el cambio en chatbot. El 5 (CORS) no hace falta: `services/web` llama a las APIs desde el servidor.

Base: `docs/contexto-diseno.md` y el código en el commit `27fb1`.

## Comprobado sobre una copia del repo

| Comprobación | Resultado |
|---|---|
| Pruebas actuales | Pasan: auth 16, pedidos 15, tracking 11, chatbot 15 |
| `refresh` tras cambiar el rol | El token nuevo conserva el rol anterior |
| `refresh` de un usuario borrado | Responde 500 |
| PATCH de repartidor con otro `repartidor_id` en tracking | Se acepta y reasigna el registro |
| `scripts/export_openapi.sh` sin cambios de código | `docs/api/` sale idéntico |

## Orden recomendado

| # | Cambio | Motivo del orden |
|---|---|---|
| 1 | Refresh con rol actual | Pequeño, aislado en auth, corrige un fallo de permisos |
| 2 | Listar repartidores | Gestión lo necesita para asignar antes de que la asignación sea obligatoria |
| 3 | Permisos del repartidor (pedidos, tracking, chatbot) | Depende de que haya pedidos asignados |
| 4 | Vincular registro y ficha Cliente | Requiere decidir sobre los datos duplicados |
| 5 | CORS | Independiente; puede adelantarse si el frontend empieza antes |

Una rama y un PR por cambio, cada uno con sus pruebas, Postman y `docs/api/`.

## 1. Refresh usa el rol actual

**Código (auth)**

- `serializers.py`: una subclase de `RefreshToken` que, al leer un token, reemplace `role` y `email` con los del usuario en la base. Así cambian el access y el refresh rotado.
- `serializers.py`: un serializer que herede de `TokenRefreshSerializer`, use esa clase en `token_class` y convierta `User.DoesNotExist` en 401.
- `views.py`: asignarlo en `RefreshView`.

**Pruebas** (`auth/tests/test_api.py`)

- Cambiar el rol y refrescar: access y refresh traen el rol nuevo.
- Refrescar dos veces seguidas mantiene el rol nuevo.
- Usuario borrado: 401. Usuario desactivado: 401.

**Postman:** en la carpeta de auth, con el usuario temporal: login, cambio de rol por admin, refresh y `GET /me`. Antes de desactivarlo y borrarlo.

**docs/api:** `auth.yaml` puede cambiar el nombre del esquema de refresh.

**Límite:** un access ya emitido sigue con el rol anterior hasta 30 minutos.

## 2. Listar repartidores

**Endpoint:** `GET auth /api/users/repartidores/`

- Roles: operador, gerente, admin_sistema.
- Salida paginada: `id, email, first_name, last_name, telefono`.
- Solo `rol=repartidor` y `is_active=true`. `search` por nombre y correo.

**Código (auth):** permiso `EsGestion` en `permissions.py`, `RepartidorSerializer` y una `@action` en `UsuarioViewSet` con su propio permiso, serializer y queryset.

**Pruebas:** operador, gerente y admin reciben 200; cliente y repartidor 403; sin token 401; no salen inactivos ni otros roles; `/api/users/` sigue siendo solo de admin.

**Postman:** operador lista (200), cliente (403).

**docs/api:** `auth.yaml`.

**No incluye:** validar en pedidos que `repartidor_id` sea un repartidor existente.

## 3. Permisos del repartidor

### pedidos

- `permissions.py`: agregar `has_object_permission` a `PuedeCambiarEstado`: un repartidor solo si `pedido.repartidor_id == user.id`; si no, 403. Gestión sin cambios.

### tracking (`views.py`)

| Operación del repartidor | Cambio |
|---|---|
| Listar y `ultima` | En `_filtro`, forzar `repartidor_id` propio; si pide otro, 403 |
| Detalle | Aplicar `_verificar_propiedad` en `retrieve` (403) |
| PATCH | Descartar `repartidor_id` del cuerpo |
| POST, PUT, DELETE | Ya están restringidos |
| `ultimas` | Ya es solo de gestión |

`EventoViewSet` hereda todo. El rol `servicio` y gestión no cambian.

### chatbot

El flujo actual sigue funcionando: `ubicacion_pedido` consulta tracking con el rol `servicio`, que no cambia.

Pero eso deja un rodeo: un repartidor puede leer cualquier pedido y, a través del chat, la ubicación registrada por **otro** repartidor. Cambio: en `services.ubicacion_pedido`, si el rol del token es `repartidor` y el pedido no está asignado a él, devolver el error de permiso sin llamar a tracking.

**Pruebas**

- pedidos: asignado 200; no asignado y sin asignar 403; operador 200. Ajustar `test_repartidor_puede_cambiar_estado_pero_no_crear`, que hoy usa un pedido sin asignar.
- tracking: lista solo lo propio; `repartidor_id` ajeno 403; detalle ajeno 403; `ultima` por `pedido_id` no devuelve registros de otro; PATCH no cambia `repartidor_id`; repetir lo esencial en eventos.
- chatbot: repartidor asignado obtiene ubicación; no asignado no genera llamada a tracking; cliente igual que hoy. Agregar `repartidor_id` al `PEDIDO` de `conftest.py`.

**Postman**

- "Login repartidor": guardar `repartidor_user_id`.
- "Pedidos: crear": enviar `repartidor_id`. Sin esto fallan las dos peticiones de cambio de estado del repartidor.
- Nuevas: cambio de estado en pedido no asignado (403) y lectura de tracking con `repartidor_id` ajeno (403).

**docs/api:** sin cambios de rutas ni campos. Describir la restricción en los docstrings si se quiere que aparezca; entonces cambian `pedidos.yaml` y `tracking.yaml`.

**Límites**

- Tracking no conoce las asignaciones: un repartidor aún puede **crear** registros con el `pedido_id` de otro, y el cliente podría ver esa ubicación. Cerrarlo requiere que tracking consulte a pedidos.
- Los eventos creados por gestión sin `repartidor_id` dejan de ser visibles para repartidores.
- Tras reasignar un pedido, el nuevo repartidor no ve el historial de tracking del anterior.

## 4. Vincular registro con ficha Cliente

**Propuesta:** el propio cliente crea su ficha en pedidos después de registrarse. auth no llama a pedidos: no hay acoplamiento ni registros a medias, y sirve también para cuentas ya existentes.

Flujo del frontend: `register` → `login` → `POST pedidos /api/clientes/me/`.

| Método | Roles | Entrada | Respuesta |
|---|---|---|---|
| GET `/api/clientes/me/` | cliente | | 200 ficha; 404 si no tiene |
| POST `/api/clientes/me/` | cliente | nombre*, telefono* | 201 nueva; 200 la existente, sin modificarla |

- `usuario_id` y `email` salen del token; lo que venga en el cuerpo se ignora.
- No se vinculan fichas antiguas por coincidencia de correo: el correo no se verifica y permitiría apropiarse de pedidos ajenos.

**Código (pedidos):** `@action` en `ClienteViewSet`, un serializer de entrada, un permiso `EsCliente`, `UniqueConstraint` sobre `usuario_id` (varios nulos siguen permitidos) y su migración.

**Datos existentes:** la colección Postman crea una ficha con el mismo `usuario_id` en cada corrida, así que una base local usada ya tiene duplicados y la migración fallará ahí. No hay que borrar nada automáticamente: revisar qué ficha conserva el vínculo y poner `usuario_id` nulo en las demás (o recrear el volumen local si esos datos no importan). En CI la base nace vacía.

**Pruebas:** crea y vincula; segundo POST devuelve la misma; ignora `usuario_id` ajeno; otros roles 403; gestión no puede duplicar un `usuario_id` (400).

**Postman**

- El cliente demo llama `POST /api/clientes/me/` (acepta 200 o 201) y guarda `cliente_id`.
- "Clientes: crear (ligado al usuario cliente)" deja de enviar `usuario_id`, o se sustituye por la petición anterior. Las direcciones y pedidos deben seguir usando la ficha del cliente demo.
- La colección debe pasar dos veces seguidas sobre la misma base.

**docs/api:** `pedidos.yaml`.

**No incluye:** que el cliente edite su ficha o cree direcciones y pedidos.

## 5. CORS por variable de entorno

- Dependencia `django-cors-headers` en los 4 `requirements.txt`.
- En cada `settings.py`: `corsheaders` en `INSTALLED_APPS`, `CorsMiddleware` antes de `CommonMiddleware` y `CORS_ALLOWED_ORIGINS` leído de la variable `CORS_ALLOWED_ORIGINS` (separada por comas).
- Vacía por defecto: ningún origen permitido. Cada origen lleva esquema, por ejemplo `http://localhost:5173`.
- Sin comodín y sin credenciales por cookie: la API usa el encabezado `Authorization`.
- Agregar la variable a `docker-compose.yml` (`env-comun`), `.env.example` raíz y los de cada servicio.

**Pruebas:** en cada servicio, un preflight desde un origen permitido recibe `Access-Control-Allow-Origin`; desde otro origen, no.

**Postman:** una petición `OPTIONS` por servicio solo si se define un origen en CI; basta con las pruebas unitarias.

**docs/api:** sin cambios.

## Cierre de cada cambio

1. `pytest`, `ruff check .`, `black --check .`, `isort --check .` en los servicios tocados.
2. `PYTHON=python scripts/export_openapi.sh` y revisar el diff.
3. `docker compose up --build -d --wait`, `seed_demo` y newman.
4. Actualizar `docs/contexto-diseno.md` y, si aplica, `CLAUDE.md` y `README.md`.

## Decisiones pendientes

| # | Pregunta | Recomendación |
|---|---|---|
| D1 | ¿El repartidor debe leer solo sus pedidos (y clientes y direcciones) en pedidos? | No se pidió. Haría innecesario el cambio del chatbot y reduciría datos expuestos; conviene si la app de repartidor solo muestra lo asignado |
| D2 | ¿Aceptan la restricción única en `usuario_id` y limpiar duplicados locales? | Sí |
| D3 | ¿El listado de repartidores debe incluir correo y teléfono? | Sí, gestión necesita contactarlos |
