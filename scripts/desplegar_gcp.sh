#!/usr/bin/env bash
# Despliega los cinco servicios en Cloud Run, con Cloud SQL (PostgreSQL) y MongoDB Atlas.
#
#   cp .env.gcp.example .env.gcp      # y llena PROYECTO y MONGO_URI
#   scripts/desplegar_gcp.sh          # prepara el proyecto y despliega todo
#   scripts/desplegar_gcp.sh web      # despliega solo los servicios indicados
#   scripts/desplegar_gcp.sh semilla  # crea los usuarios demo (DEMO_PASSWORD)
#
# Es repetible: lo que ya existe (APIs, secretos, instancia, bases) no se vuelve a crear.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env.gcp ] || { echo "Falta .env.gcp: copia .env.gcp.example y llénalo." >&2; exit 1; }
# Solo cuenta lo que dice .env.gcp: una variable heredada de la terminal no debe subirse.
unset PROYECTO REGION INSTANCIA MONGO_URI DEMO_PASSWORD LLM_PROVIDER GEMINI_API_KEY GEMINI_MODEL
set -a
# shellcheck disable=SC1091
. ./.env.gcp
set +a
: "${PROYECTO:?Define PROYECTO en .env.gcp}" "${MONGO_URI:?Define MONGO_URI en .env.gcp}"
REGION=${REGION:-us-central1}
INSTANCIA=${INSTANCIA:-paqueteria-pg}
LLM_PROVIDER=${LLM_PROVIDER:-mock}
GEMINI_MODEL=${GEMINI_MODEL:-gemini-3.5-flash}
SERVICIOS=(auth pedidos tracking chatbot web)

g() { gcloud --project "$PROYECTO" --quiet "$@"; }
paso() { printf '\n== %s\n' "$*"; }

NUMERO=$(g projects describe "$PROYECTO" --format='value(projectNumber)')
# Cloud Build construye con la cuenta por defecto; los servicios corren con una propia, para
# no dar acceso a Cloud SQL ni a los secretos a otras apps que compartan el proyecto.
CONSTRUCTORA="$NUMERO-compute@developer.gserviceaccount.com"
CUENTA="paqueteria-run@$PROYECTO.iam.gserviceaccount.com"
CONEXION="$PROYECTO:$REGION:$INSTANCIA"
host() { echo "$1-$NUMERO.$REGION.run.app"; }  # URL determinista de Cloud Run

# Crea el secreto si no existe; con valor fijo, agrega versión cuando cambió.
secreto() {
  local nombre=$1 valor=${2:-} generar=${3:-}
  if ! g secrets describe "$nombre" >/dev/null 2>&1; then
    [ -n "$generar" ] && valor=$(openssl rand -hex 32)
    [ -n "$valor" ] || return 0
    printf '%s' "$valor" | g secrets create "$nombre" --replication-policy=automatic --data-file=-
  elif [ -n "$valor" ] && [ "$(g secrets versions access latest --secret="$nombre")" != "$valor" ]; then
    printf '%s' "$valor" | g secrets versions add "$nombre" --data-file=-
  fi
}

preparar() {
  paso "APIs"
  g services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
    sqladmin.googleapis.com secretmanager.googleapis.com iam.googleapis.com

  paso "Cuentas de servicio"
  g iam service-accounts describe "$CUENTA" >/dev/null 2>&1 ||
    g iam service-accounts create paqueteria-run --display-name="paqueteria-ia en Cloud Run"
  rol() {  # una cuenta recién creada tarda unos segundos en poder recibir permisos
    local intento
    for intento in 1 2 3 4 5 6; do
      g projects add-iam-policy-binding "$PROYECTO" --member="serviceAccount:$1" \
        --role="$2" --condition=None >/dev/null && return 0
      echo "Reintentando permiso $2 ($intento/6)..." >&2
      sleep 10
    done
    return 1
  }
  for r in roles/cloudsql.client roles/secretmanager.secretAccessor; do rol "$CUENTA" "$r"; done
  for r in roles/run.builder roles/artifactregistry.writer roles/logging.logWriter \
    roles/storage.objectViewer; do rol "$CONSTRUCTORA" "$r"; done

  paso "Secretos"
  secreto django-secret-key "" generar
  secreto jwt-signing-key "" generar
  secreto postgres-password "" generar
  secreto mongo-uri "$MONGO_URI"
  secreto demo-password "${DEMO_PASSWORD:-}"
  secreto gemini-api-key "${GEMINI_API_KEY:-}"

  paso "Cloud SQL $INSTANCIA (la primera vez tarda unos 10 minutos)"
  if ! g sql instances describe "$INSTANCIA" >/dev/null 2>&1; then
    g sql instances create "$INSTANCIA" --database-version=POSTGRES_17 --edition=ENTERPRISE \
      --tier=db-f1-micro --region="$REGION" --storage-size=10 --storage-auto-increase
  fi
  g sql users set-password postgres --instance="$INSTANCIA" \
    --password="$(g secrets versions access latest --secret=postgres-password)"
  for base in auth pedidos; do
    g sql databases describe "$base" --instance="$INSTANCIA" >/dev/null 2>&1 ||
      g sql databases create "$base" --instance="$INSTANCIA"
  done
}

COMUNES="DJANGO_SECRET_KEY=django-secret-key:latest,JWT_SIGNING_KEY=jwt-signing-key:latest"

desplegar() {
  local s=$1 vars secretos extra=()
  vars="DJANGO_DEBUG=false@DJANGO_ALLOWED_HOSTS=$(host "$s")"
  secretos=$COMUNES
  case $s in
    auth | pedidos)
      vars+="@POSTGRES_DB=$s@POSTGRES_USER=postgres@POSTGRES_HOST=/cloudsql/$CONEXION"
      secretos+=",POSTGRES_PASSWORD=postgres-password:latest"
      extra=(--add-cloudsql-instances="$CONEXION")
      ;;
    tracking)
      vars+="@MONGO_DB_NAME=tracking"
      secretos+=",MONGO_URI=mongo-uri:latest"
      ;;
    chatbot)
      vars+="@MONGO_DB_NAME=chatbot@LLM_PROVIDER=$LLM_PROVIDER@GEMINI_MODEL=$GEMINI_MODEL"
      vars+="@PEDIDOS_URL=https://$(host pedidos)@TRACKING_URL=https://$(host tracking)"
      secretos+=",MONGO_URI=mongo-uri:latest"
      g secrets describe gemini-api-key >/dev/null 2>&1 &&
        secretos+=",GEMINI_API_KEY=gemini-api-key:latest"
      extra=(--timeout=100)
      ;;
    web)
      vars+="@WEB_COOKIE_SECURE=true@WEB_DETRAS_DE_PROXY=true"
      for api in auth pedidos tracking chatbot; do
        vars+="@${api^^}_URL=https://$(host "$api")"
      done
      secretos="DJANGO_SECRET_KEY=django-secret-key:latest"
      extra=(--timeout=100)
      ;;
  esac
  paso "Cloud Run: $s"
  # Las APIs quedan públicas porque web y chatbot las llaman por internet; cada una exige JWT.
  g run deploy "$s" --source "services/$s" --region="$REGION" --allow-unauthenticated \
    --service-account="$CUENTA" --min-instances=0 --max-instances=2 --set-env-vars="^@^$vars" --set-secrets="$secretos" \
    "${extra[@]}"
}

semilla() {
  g secrets describe demo-password >/dev/null 2>&1 ||
    { echo "Define DEMO_PASSWORD en .env.gcp y vuelve a correr el script." >&2; exit 1; }
  paso "Usuarios demo"
  local imagen
  imagen=$(g run services describe auth --region="$REGION" \
    --format='value(spec.template.spec.containers[0].image)')
  g run jobs deploy semilla-demo --image="$imagen" --region="$REGION" --service-account="$CUENTA" \
    --set-cloudsql-instances="$CONEXION" \
    --set-env-vars="POSTGRES_DB=auth,POSTGRES_USER=postgres,POSTGRES_HOST=/cloudsql/$CONEXION" \
    --set-secrets="$COMUNES,POSTGRES_PASSWORD=postgres-password:latest,DEMO_PASSWORD=demo-password:latest" \
    --command=python --args=manage.py,seed_demo
  g run jobs execute semilla-demo --region="$REGION" --wait
}

if [ $# -eq 0 ]; then
  preparar
  for s in "${SERVICIOS[@]}"; do desplegar "$s"; done
else
  for s in "$@"; do
    if [ "$s" = semilla ]; then semilla; else desplegar "$s"; fi
  done
fi
paso "Listo: https://$(host web)"
