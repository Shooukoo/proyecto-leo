# Contexto para diseño de pantallas: estado real del proyecto

> **Documento histórico:** describe el estado previo a la primera versión. Desde entonces existen `services/web`, el alcance del repartidor, `clientes/me`, avisos, métricas, respuesta y cierre de chats y evidencia en imagen. Ver `README.md` y `docs/api/`.

Sacado del código fuente en el commit `27fb1`. La sección 6 compara contra el `README.md`. No se ejecutaron los servicios para elaborar este documento.

Existen 4 servicios (solo API REST): `auth`, `pedidos`, `tracking` y `chatbot`.

## Avisos que afectan al diseño

- **Frontend (panel, app de repartidor, portal de cliente):** No existe.
- **CORS:** No existe configuración. Una web servida desde otro origen no podrá llamar a las APIs desde el navegador sin agregarla (o sin un proxy).
- **API Gateway:** No existe. Cada servicio tiene su propia URL.
- **Un cliente que se registra no queda vinculado a pedidos.** El registro crea solo el usuario en `auth`. El registro `Cliente` de `pedidos` lo debe crear personal de gestión, poniendo a mano `usuario_id`.
- **Solo `admin_sistema` puede listar usuarios.** Operador y gerente no tienen endpoint para obtener la lista de repartidores ni los `usuario_id` de clientes.
- **Las respuestas de pedidos devuelven IDs** (`cliente`, `direccion_origen`, `direccion_destino`, `repartidor_id`), no nombres anidados.
- **Hay dos formatos de paginación** (ver sección 3).

## 1. Modelos y campos

"Obligatorio" significa que hay que enviarlo al crear.

### 1.1 pedidos (PostgreSQL)

#### Cliente

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| id | entero | auto | |
| nombre | texto (120) | Sí | |
| telefono | texto (20) | Sí | Sin validación de formato |
| email | email | No | |
| usuario_id | entero positivo, nulo | No | ID de usuario en `auth`. No se verifica que exista ni es único |
| creado | fecha-hora | auto | Solo lectura |

#### Direccion

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| id | entero | auto | |
| cliente | FK a Cliente | Sí | Al borrar el cliente se borran sus direcciones |
| calle | texto (150) | Sí | |
| numero | texto (20) | Sí | |
| colonia | texto (100) | Sí | |
| ciudad | texto (100) | Sí | |
| estado | texto (100) | No | Entidad federativa. Por defecto `Michoacán` |
| codigo_postal | texto (5) | Sí | Exactamente 5 dígitos |
| referencias | texto largo | No | |
| latitud, longitud | decimal (9,6), nulo | No | Se envían juntas; rango -90..90 y -180..180 |

#### Pedido

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| id | entero | auto | |
| folio | UUID | auto | Único, solo lectura |
| cliente | FK a Cliente | Sí | Protegido contra borrado |
| direccion_origen | FK a Direccion | Sí | Debe pertenecer al cliente. Protegida contra borrado |
| direccion_destino | FK a Direccion | Sí | Distinta del origen. Puede ser de otro cliente. Protegida contra borrado |
| descripcion | texto (255) | No | |
| peso_kg | decimal (7,2) | Sí | Mínimo 0.01 |
| prioridad | opción | No | `baja`, `normal` (defecto), `alta`, `urgente` |
| estado | opción | auto | `creado` (defecto), `en_ruta`, `entregado`, `incidencia`, `devuelto`. Solo cambia con `cambiar-estado` |
| es_cod | booleano | No | Pago contra entrega. Defecto `false` |
| monto_cod | decimal (10,2), nulo | Condicional | Obligatorio y mayor a 0 si `es_cod`; prohibido si no |
| repartidor_id | entero positivo, nulo | No | ID de usuario en `auth`. No se valida que exista ni que sea repartidor |
| creado, actualizado | fecha-hora | auto | Solo lectura |

#### HistorialEstado

| Campo | Tipo | Notas |
|---|---|---|
| id | entero | |
| pedido | FK a Pedido | Se borra junto con el pedido |
| estado_anterior, estado_nuevo | opción | Mismos valores que `Pedido.estado` |
| usuario_id | entero, nulo | Quién hizo el cambio |
| comentario | texto (255) | Opcional |
| fecha | fecha-hora | auto |

Se crea un registro por cada cambio de estado. Crear un pedido no genera historial.

Otros modelos en `pedidos` (rutas, vehículos, evidencias, pagos): No existe.

### 1.2 auth (PostgreSQL)

#### User

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| id | entero | auto | |
| email | email | Sí | Único; es el identificador de inicio de sesión |
| password | texto | Sí | Solo escritura |
| rol | opción | No | Defecto `cliente` |
| first_name, last_name | texto (150) | No | |
| telefono | texto (20) | No | |
| is_active | booleano | No | Defecto `true` |
| is_staff, is_superuser, groups, user_permissions | de Django | No | No salen en la API |
| date_joined, last_login | fecha-hora | auto | No salen en la API |

No hay `username`. Foto de perfil: No existe.

#### Roles

| Valor | Etiqueta |
|---|---|
| `cliente` | Cliente |
| `repartidor` | Repartidor |
| `operador` | Operador / Despachador |
| `gerente` | Gerente |
| `admin_sistema` | Administrador del sistema |

Existe además el rol técnico `servicio`: no es un usuario; lo usa el chatbot en un token de 60 s para consultar la ubicación en `tracking`.

### 1.3 tracking (MongoDB)

Los campos opcionales que no se envían no se guardan en el documento. `pedido_id` y `repartidor_id` no se validan contra otros servicios.

#### Colección `ubicaciones`

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| id | texto | auto | |
| repartidor_id | entero ≥ 1 | Condicional | Si escribe un repartidor se asigna el suyo al crear o reemplazar; para staff es obligatorio |
| pedido_id | entero ≥ 1, nulo | No | |
| latitud | número -90..90 | Sí | |
| longitud | número -180..180 | Sí | |
| velocidad_kmh | número 0..300 | No | |
| precision_m | número ≥ 0 | No | |
| bateria_pct | entero 0..100 | No | |
| timestamp | fecha-hora | No | Defecto: ahora. Máximo 5 minutos en el futuro |
| extra | objeto libre | No | |

#### Colección `eventos_reparto`

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| id | texto | auto | |
| tipo | opción | Sí | `inicio_ruta`, `parada`, `entrega`, `incidencia`, `foto`, `firma`, `nota` |
| pedido_id | entero ≥ 1 | Sí | |
| repartidor_id | entero ≥ 1 | No | Si escribe un repartidor se asigna el suyo al crear o reemplazar |
| timestamp | fecha-hora | No | Defecto: ahora |
| datos | objeto libre | Condicional | Si `tipo=incidencia` requiere `datos.motivo`. Lo demás no tiene esquema |

### 1.4 chatbot (MongoDB)

#### Colección `conversaciones`

| Campo | Tipo | Notas |
|---|---|---|
| id | texto | |
| usuario_id | entero | Dueño de la conversación |
| estado | texto | `abierta` o `escalada` |
| mensajes | lista | Ver abajo |
| creado, actualizado | fecha-hora | |

Cada mensaje: `rol` (`usuario` o `asistente`), `texto`, `timestamp` y, solo en los del asistente, `herramientas` (lista de nombres).

Motivo del escalamiento, agente asignado, fecha de cierre, canal y calificación: No existe (el motivo se pasa a la herramienta pero no se guarda).

## 2. Cambios de estado del pedido

`Pedido.TRANSICIONES`:

| Desde | Hacia | operador | gerente | admin_sistema | repartidor | cliente |
|---|---|---|---|---|---|---|
| creado | en_ruta | Sí | Sí | Sí | Sí | No |
| en_ruta | entregado | Sí | Sí | Sí | Sí | No |
| en_ruta | incidencia | Sí | Sí | Sí | Sí | No |
| incidencia | en_ruta | Sí | Sí | Sí | Sí | No |
| incidencia | devuelto | Sí | Sí | Sí | Sí | No |
| entregado | (ninguno) | | | | | |
| devuelto | (ninguno) | | | | | |

- El permiso es el mismo para todas las transiciones: no hay reglas por transición.
- Un repartidor puede cambiar el estado de **cualquier** pedido, aunque no esté asignado a él.
- No se exige repartidor asignado para pasar a `en_ruta`, ni evidencia para `entregado`, ni comentario para `incidencia`.
- Una transición inválida responde 400.

## 3. Endpoints

Salvo los marcados como públicos, todos requieren `Authorization: Bearer <access>`.

Abreviaturas: **gestión** = operador, gerente, admin_sistema. **autenticado** = cualquier rol.

Paginación:

- `auth` y `pedidos`: `?page`, `?page_size` (20; máx. 100). Respuesta `{count, next, previous, results}`.
- `tracking` y `chatbot`: mismos parámetros. Respuesta `{count, page, page_size, results}`.

Los 4 servicios tienen además, públicos: `GET /health/` (`{status, service}`), `GET /api/schema/` y `GET /api/docs/`. `auth` y `pedidos` exponen `/admin/` (Django admin).

### 3.1 auth (puerto 8001)

**Usuario** = `id, email, first_name, last_name, telefono, rol, is_active`.

| Método y ruta | Roles | Entrada | Salida |
|---|---|---|---|
| POST `/api/auth/register/` | Público | email*, password*, first_name, last_name, telefono | 201 Usuario (rol `cliente`) |
| POST `/api/auth/login/` | Público | email*, password* | access, refresh, user (Usuario) |
| POST `/api/auth/refresh/` | Público | refresh* | access, refresh nuevo (el anterior queda invalidado) |
| POST `/api/auth/logout/` | autenticado | refresh* | 204 |
| GET `/api/auth/me/` | autenticado | | id, email, first_name, last_name, telefono, rol |
| PUT, PATCH `/api/auth/me/` | autenticado | first_name, last_name, telefono | Igual que GET |
| POST `/api/auth/change-password/` | autenticado | password_actual*, password_nueva* | 204 |
| GET `/api/users/` | admin_sistema | Filtros: `rol`, `is_active`. `search`: email, first_name, last_name. `ordering`: email, date_joined | Lista de Usuario |
| POST `/api/users/` | admin_sistema | email*, password*, first_name, last_name, telefono, rol, is_active | 201 Usuario sin password |
| GET `/api/users/{id}/` | admin_sistema | | Usuario |
| PUT, PATCH `/api/users/{id}/` | admin_sistema | Los del alta; password opcional | Usuario |
| DELETE `/api/users/{id}/` | admin_sistema | | 204 |

- Duración de tokens: access 30 min, refresh 1 día.
- Límite en register, login y refresh: 30 por minuto por defecto.
- Contraseñas: validadores de Django (longitud mínima, no común, no solo numérica; en el registro también que no se parezca a los datos del usuario).
- Recuperación de contraseña olvidada y verificación de correo: No existe.

### 3.2 pedidos (puerto 8002)

Lectura: autenticado; el rol `cliente` solo ve lo vinculado a su `usuario_id`. **El repartidor ve todos** los clientes, direcciones y pedidos. Escritura: gestión.

**Cliente** = `id, nombre, telefono, email, usuario_id, creado, direcciones[]`.
**Direccion** y **Pedido** = todos los campos de la sección 1.1.

| Método y ruta | Roles | Entrada / filtros | Salida |
|---|---|---|---|
| GET `/api/clientes/` | autenticado | `search`: nombre, telefono, email. `ordering`: nombre, creado | Lista de Cliente |
| POST `/api/clientes/` | gestión | nombre*, telefono*, email, usuario_id | Cliente |
| GET `/api/clientes/{id}/` | autenticado | | Cliente |
| PUT, PATCH, DELETE `/api/clientes/{id}/` | gestión | Como el alta | Cliente / 204 |
| GET `/api/direcciones/` | autenticado | Filtros: `cliente`, `ciudad`, `estado`, `codigo_postal`. `search`: calle, colonia, ciudad. `ordering`: ciudad, colonia | Lista de Direccion |
| POST `/api/direcciones/` | gestión | cliente*, calle*, numero*, colonia*, ciudad*, codigo_postal*, estado, referencias, latitud, longitud | Direccion |
| GET `/api/direcciones/{id}/` | autenticado | | Direccion |
| PUT, PATCH, DELETE `/api/direcciones/{id}/` | gestión | Como el alta | Direccion / 204 |
| GET `/api/pedidos/` | autenticado | Filtros: `folio`, `estado`, `prioridad`, `cliente`, `es_cod`, `repartidor_id`, `creado_desde`, `creado_hasta`, `peso_min`, `peso_max`. `search`: descripcion, nombre del cliente, colonia de destino. `ordering`: creado, prioridad, peso_kg, estado | Lista de Pedido |
| POST `/api/pedidos/` | gestión | cliente*, direccion_origen*, direccion_destino*, peso_kg*, descripcion, prioridad, es_cod, monto_cod, repartidor_id | Pedido |
| GET `/api/pedidos/{id}/` | autenticado | | Pedido |
| PUT, PATCH, DELETE `/api/pedidos/{id}/` | gestión | Como el alta (sin estado). Permitido en cualquier estado | Pedido / 204 |
| POST `/api/pedidos/{id}/cambiar-estado/` | gestión y repartidor | estado*, comentario | Pedido |
| GET `/api/pedidos/{id}/historial/` | autenticado | Sin paginación | Lista de HistorialEstado |

- `ordering=prioridad` y `ordering=estado` ordenan por el texto guardado, no por urgencia ni por avance.
- Borrar un cliente o una dirección usados en pedidos está protegido en la base, y el código no maneja ese error (se espera un 500; no se probó).

### 3.3 tracking (puerto 8003)

El rol `cliente` no tiene acceso a ningún endpoint.

| Método y ruta | Roles | Entrada / filtros | Salida |
|---|---|---|---|
| GET `/api/ubicaciones/` | gestión y repartidor | `repartidor_id`, `pedido_id`, `desde`, `hasta`. `ordering`: timestamp (defecto `-timestamp`), repartidor_id, velocidad_kmh | Lista paginada |
| POST `/api/ubicaciones/` | gestión y repartidor | Campos de 1.3 | Ubicación |
| GET `/api/ubicaciones/{id}/` | gestión y repartidor | | Ubicación |
| PUT, PATCH, DELETE `/api/ubicaciones/{id}/` | gestión; repartidor solo los suyos | Campos de 1.3 | Ubicación / 204 |
| GET `/api/ubicaciones/ultima/` | gestión, repartidor, servicio | `repartidor_id` o `pedido_id` (al menos uno) | Una ubicación; 404 si no hay |
| GET `/api/ubicaciones/ultimas/` | gestión | | Arreglo sin paginar: última de cada repartidor |
| GET `/api/eventos/` | gestión y repartidor | `pedido_id`, `repartidor_id`, `tipo`, `desde`, `hasta`. `ordering`: timestamp (defecto `-timestamp`), tipo, pedido_id | Lista paginada |
| POST `/api/eventos/` | gestión y repartidor | Campos de 1.3 | Evento |
| GET `/api/eventos/{id}/` | gestión y repartidor | | Evento |
| PUT, PATCH, DELETE `/api/eventos/{id}/` | gestión; repartidor solo los suyos | Campos de 1.3 | Evento / 204 |

- Un repartidor puede **leer** las ubicaciones y eventos de otros repartidores.
- En PATCH no se fuerza `repartidor_id`: según el código, un repartidor podría reasignar un registro suyo a otro ID.
- Tiempo real (WebSocket, SSE, push): No existe; solo consulta por petición.

### 3.4 chatbot (puerto 8004)

"Staff" = operador, gerente, admin_sistema.

| Método y ruta | Roles | Entrada / filtros | Salida |
|---|---|---|---|
| POST `/api/chat/` | autenticado | mensaje* (máx. 1000), conversation_id (sin él se crea una nueva) | conversation_id, respuesta, herramientas_usadas[], escalado |
| GET `/api/conversaciones/` | autenticado; no staff solo ve las suyas | `estado` (`abierta`, `escalada`). Orden fijo: última actualización primero. Sin búsqueda | Lista paginada de conversaciones completas, con mensajes |
| GET `/api/conversaciones/{conversation_id}/` | dueño o staff | | Conversación |

## 4. Funciones consultadas

| Función | ¿Existe? | Dónde / detalle |
|---|---|---|
| Registro de clientes | **Sí, en dos pasos separados** | Cuenta: `POST auth /api/auth/register/` (público). Ficha: `POST pedidos /api/clientes/` (solo gestión). No se vinculan automáticamente |
| Alta de usuarios | **Sí** | `POST auth /api/users/` (admin_sistema) |
| Edición de usuarios | **Sí** | `PUT/PATCH auth /api/users/{id}/` (admin_sistema); datos propios en `/api/auth/me/` |
| Cambio de rol | **Sí** | `PATCH auth /api/users/{id}/` con `rol` (admin_sistema). `pedidos`, `tracking` y `chatbot` leen el rol del token: el cambio no les llega hasta que el usuario vuelva a iniciar sesión (según el código, `refresh` copia el rol anterior) |
| Crear un pedido siendo cliente | **No existe** | `POST /api/pedidos/` está limitado a gestión. El cliente tampoco puede crear direcciones ni su ficha |
| Asignar repartidor a un pedido | **Sí, sin endpoint dedicado** | `repartidor_id` en `POST` o `PATCH pedidos /api/pedidos/{id}/` (gestión). Sin validación del ID y sin registro en historial |
| Operador lista conversaciones escaladas | **Sí** | `GET chatbot /api/conversaciones/?estado=escalada` |
| Operador responde una conversación | **No existe** | `POST /api/chat/` guarda todo mensaje como `usuario`; en una escalada devuelve un aviso automático |
| Operador cierra una conversación | **No existe** | No hay estado cerrado ni forma de volver a `abierta` |
| Evidencia: foto | **Parcial** | Evento `tipo=foto` o `entrega` en `POST tracking /api/eventos/`, con contenido libre en `datos`. Subida y almacenamiento de archivos: No existe |
| Evidencia: firma | **Parcial** | Evento `tipo=firma`, igual que la foto |
| Evidencia: ubicación | **Parcial** | `POST tracking /api/ubicaciones/` con `pedido_id`. Los eventos no tienen campo de ubicación propio (solo dentro de `datos`, sin validar) |
| Incidencias | **Parcial** | Evento `tipo=incidencia` (requiere `datos.motivo`) y, por separado, `cambiar-estado` a `incidencia`. Ninguno dispara al otro. Catálogo de motivos y seguimiento de la incidencia: No existe |

## 5. Chatbot

### Herramientas

| Nombre | En `HERRAMIENTAS` | Parámetros | Devuelve |
|---|---|---|---|
| `consultar_pedido` | Sí | pedido* (ID o folio) | id, folio, estado, prioridad, descripcion, es_cod, monto_cod, actualizado |
| `ubicacion_pedido` | Sí | pedido* (ID o folio) | pedido_id, estado, ubicacion {latitud, longitud, timestamp}. Si no está `en_ruta`, ubicacion nula y una nota |
| `listar_mis_pedidos` | Sí | estado (opcional) | total y máximo 10 pedidos. Para roles que no son `cliente`, incluye pedidos de todos |
| `escalar_a_humano` | No (declarada en `DECLARACIONES`; la resuelve `Ejecutor`) | motivo* | Marca la conversación como escalada |

Las consultas a pedidos usan el token del propio usuario. Crear, modificar, reagendar o reportar incidencias desde el chat: No existe.

### Estados de la conversación

| Estado | Significado | Pasa a |
|---|---|---|
| `abierta` | Responde el proveedor de IA | `escalada` |
| `escalada` | Ya no se llama a la IA; cada mensaje recibe un aviso fijo | (ninguno) |

Se escala cuando se usa `escalar_a_humano` o cuando falla el proveedor de IA.

Proveedores: `mock` (reglas locales, por defecto) y `gemini`. El `mock` reconoce: pedir un humano, estado o ubicación de un número o folio, y "mis pedidos / envíos / paquetes".

Canales WhatsApp / Telegram: No existe.

## 6. Planeado en el README y no implementado

### Por rol

| Rol | Necesidad (README) | Estado real |
|---|---|---|
| Cliente | Consultar estado sin llamar | Parcial: API y chatbot, solo si su ficha tiene `usuario_id`. Sin pantalla ni canal de mensajería |
| Cliente | Reagendar | No existe |
| Cliente | Reportar incidencias | No existe |
| Cliente | Recibir evidencia | No existe (sin acceso a tracking) |
| Cliente | Hablar con un humano | Parcial: solo marca la conversación como escalada |
| Repartidor | Ruta del día optimizada | No existe. Solo puede filtrar pedidos por `repartidor_id` |
| Repartidor | Registrar evidencia de forma simple | Parcial: eventos sin archivos |
| Repartidor | Reportar incidencias | Parcial: ver sección 4 |
| Operador | Ver flota y pedidos en tiempo real | Parcial: `ultimas` y lista de pedidos, por consulta |
| Operador | Reasignar | Parcial: `PATCH` de `repartidor_id`, sin lista de repartidores |
| Operador | Recibir alertas | No existe |
| Operador | Atender conversaciones escaladas | Parcial: solo listar y leer |
| Administrador / Gerente | Métricas y reportes | No existe |
| Administrador del sistema | Usuarios y roles | Existe (API) |
| Administrador del sistema | Integraciones | No existe |
| Administrador del sistema | Salud de servicios y colas | Parcial: `/health/` por servicio. Colas: No existe |

### Módulos y objetivos del MVP

No existe: ruteo y optimización (OR-Tools), servicio de reparto, notificaciones (WhatsApp, SMS, push), reportes y panel administrativo, eventos por Redis pub/sub, API Gateway, y los indicadores de éxito medidos desde el panel.

### Roadmap fuera del MVP

No existe: logística inversa, modo offline para repartidores, conciliación de COD, multi-tenant, micro-hubs, huella de carbono, integración con marketplaces, portal de autoservicio, validación de evidencia con IA, clasificación automática de incidencias y ETAs con ML.
