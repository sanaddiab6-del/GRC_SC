#!/bin/bash
# Multi-tenancy Phase 5, P5-T10 (docs/multi_tenant_phase5_design.md, Q-P5-7): a throw-away,
# isolated stack for the Playwright scenario and for reviewing the administration screens.
# Own bridge network, tmpfs postgres (a fresh database), the backend image with this checkout's
# backend code mounted read-only, port published on 127.0.0.1 only. No live container, network
# or volume is used. See README.md in this folder.
# usage: stack.sh up | fix | seed | demo | workspaces | snapshot | reset | down
set -u
export MSYS_NO_PATHCONV=1
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../../.." && pwd)"
# docker on Windows (Git Bash) needs the Windows form of the path
B="$(cd "$REPO" && (pwd -W 2>/dev/null || pwd))/backend"
NET=mt-p5-e2e-net; PG=mt-p5-e2e-pg; BE=mt-p5-e2e-backend
IMAGE="${E2E_BACKEND_IMAGE:-sanadcom-backend:local}"
PW="${E2E_PASSWORD:-E2e-Pass-2026!x}"   # throw-away test accounts only
# E2E_LOW_MEMORY=1: one gunicorn worker and a small PostgreSQL (for a machine short of memory)
if [ "${E2E_LOW_MEMORY:-}" = "1" ]; then WORKERS=1; PGARGS="-c shared_buffers=32MB -c max_connections=20 -c work_mem=2MB"; else WORKERS=2; PGARGS=""; fi
MOUNTS=""; for d in ai_onboarding cal ciso_assistant core crq data_wizard ebios_rm global_settings iam integrations library metrology notifications pmbok privacy resilience serdes tenancy tprm webhooks; do MOUNTS="$MOUNTS -v $B/$d:/code/$d:ro"; done
MOUNTS="$MOUNTS -v $B/startup.sh:/code/startup.sh:ro"
ENVS="-e POSTGRES_NAME=e2e -e POSTGRES_USER=e2euser -e POSTGRES_PASSWORD=tmp -e DB_HOST=$PG -e DB_PORT=5432
 -e ALLOWED_HOSTS=localhost,127.0.0.1 -e CISO_ASSISTANT_URL=http://localhost:5180 -e DJANGO_DEBUG=False
 -e DJANGO_SECRET_KEY=e2e-throwaway-secret-key-not-used-elsewhere -e GUNICORN_WORKERS=$WORKERS"

case "${1:-}" in
up)  # network, tmpfs postgres, backend (startup.sh migrates; it stops at core 0152, see `fix`)
  docker network create $NET >/dev/null
  docker run -d --name $PG --network $NET --tmpfs /var/lib/postgresql/data:rw,size=2g \
    -e POSTGRES_PASSWORD=tmp -e POSTGRES_USER=e2euser -e POSTGRES_DB=e2e postgres:16-alpine $PGARGS >/dev/null
  for i in $(seq 1 60); do docker exec $PG pg_isready -U e2euser -d e2e >/dev/null 2>&1 && break; sleep 1; done; sleep 2
  docker run -d --name $BE --network $NET -p 127.0.0.1:18000:8000 $MOUNTS $ENVS \
    -e DJANGO_SUPERUSER_EMAIL=admin@e2e.test -e DJANGO_SUPERUSER_PASSWORD="$PW" \
    "$IMAGE" >/dev/null
  echo "started; wait until http://127.0.0.1:18000/api/build/ answers (about 4 minutes), then run: fix"
  ;;
fix)  # Known pre-existing issue (design doc): an empty database cannot pass core 0152, which alters
      # columns no migration creates (0149 is missing). On THIS throw-away database only, record 0152
      # as applied (the live database has it recorded without those columns), then finish migrating
      # and create the platform administrator. Prints the number of unapplied migrations (expect 0).
  docker exec -e DJANGO_SUPERUSER_EMAIL=admin@e2e.test -e "DJANGO_SUPERUSER_PASSWORD=$PW" $BE sh -c 'cd /code &&
    .venv/bin/python manage.py migrate core 0152 --fake 2>&1 | tail -1 &&
    .venv/bin/python manage.py migrate --noinput 2>&1 | grep -E "Error|No migrations" ;
    .venv/bin/python manage.py createsuperuser --noinput 2>&1 | tail -1;
    .venv/bin/python manage.py showmigrations 2>&1 | grep -c "\[ \]"'
  ;;
seed)  # the three other test accounts (no tenant data)
  docker exec -i $BE sh -c "cd /code && .venv/bin/python manage.py shell" <<EOF
from iam.models import User
for e in ["ncsc-admin@e2e.test", "bank-admin@e2e.test", "mof-user@e2e.test"]:
    if not User.objects.filter(email=e).exists():
        User.objects.create_user(email=e, password="$PW")
User.objects.update(first_login=False)
for u in User.objects.order_by("email"):
    print(u.email, u.is_superuser, list(u.user_groups.values_list("name", flat=True)), u.first_login)
EOF
  ;;
demo)  # demo tenant data for a manual review (demo.py, through the tenancy services)
  docker exec -i $BE sh -c "cd /code && .venv/bin/python manage.py shell" < "$HERE/demo.py"
  ;;
workspaces)  # Phase 6 (P6-T15): workspace-scenario data on top of `demo` (workspaces.py)
  docker exec -i -e "E2E_PASSWORD=$PW" $BE sh -c "cd /code && .venv/bin/python manage.py shell" < "$HERE/workspaces.py"
  ;;
snapshot)  # keep the current database as a template (after fix + seed: a clean start for P5-T10)
  docker stop $BE >/dev/null
  docker exec $PG psql -U e2euser -d postgres -c "CREATE DATABASE e2e_clean TEMPLATE e2e"
  docker start $BE >/dev/null; echo "snapshot taken"
  ;;
reset)  # back to the snapshot (also restarts the backend, which reloads the mounted code)
  docker stop $BE >/dev/null
  docker exec $PG psql -U e2euser -d postgres -c "DROP DATABASE e2e" -c "CREATE DATABASE e2e TEMPLATE e2e_clean"
  docker start $BE >/dev/null; echo "reset"
  ;;
down)  # remove everything this script created
  docker rm -f $BE $PG >/dev/null 2>&1; docker network rm $NET >/dev/null 2>&1; echo "removed"
  ;;
*)
  echo "usage: $0 up | fix | seed | demo | workspaces | snapshot | reset | down" >&2; exit 2
  ;;
esac
