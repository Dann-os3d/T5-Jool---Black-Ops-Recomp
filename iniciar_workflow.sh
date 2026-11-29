#!/usr/bin/env bash
# iniciar_workflow.sh  -  poner en la CARPETA RAIZ del proyecto (junto a CMakeLists.txt)
#
# Inicia el workflow de GitHub Actions que compila T5Jool a un APK (arm64) y baja el resultado a
#   out/github-actions/
#
# Que hace, en orden:
#   1. Crea .github/workflows/build-apk.yml (GitHub solo ejecuta workflows desde esa carpeta; por
#      eso este script lo genera en vez de ser el workflow en si).
#   2. Hace commit de ese archivo y de los 3 .java del selector de DXVK (si cambiaron) y los sube.
#   3. Dispara el workflow con la CLI de GitHub ("gh"), espera a que termine y descarga el APK.
#
# Requisitos: git y gh (https://cli.github.com), con sesion iniciada:  gh auth login
#   Termux:  pkg install git gh      Ubuntu/Debian: sudo apt install git gh
#   Windows: usar Git Bash o WSL.
# Sin "gh" el script igual deja todo subido y te dice como lanzarlo a mano desde la web.
#
# Uso:
#   ./iniciar_workflow.sh                 compila (CPU ARMv8.2, la de tu Tecno Pova 4 / Helio G99)
#   ./iniciar_workflow.sh --generic       APK arm64 generico (para CPUs sin ARMv8.2)
#   ./iniciar_workflow.sh --no-esperar    dispara el workflow y sale sin esperar
#   ./iniciar_workflow.sh --forzar        reescribe el workflow aunque ya exista
#
# Firma estable (opcional): en GitHub > Settings > Secrets and variables > Actions crea
#   T5_KEYSTORE_B64 (tu .jks en base64) y T5_KEYSTORE_PASSWORD. Sin ellos el APK sale firmado con una
#   clave de depuracion NUEVA en cada ejecucion: para instalarlo sobre otra version firmada distinto
#   hay que desinstalar la anterior primero (se pierden ajustes y drivers importados).
set -euo pipefail
cd "$(dirname "$0")"

WF_FILE=".github/workflows/build-apk.yml"
WF_NAME="build-apk.yml"
ARTIFACT="T5Jool-APK"
OUT_DIR="out/github-actions"

GENERIC=false; WAIT=true; FORCE=false
for a in "$@"; do
    case "$a" in
        --generic)    GENERIC=true ;;
        --no-esperar) WAIT=false ;;
        --forzar)     FORCE=true ;;
        -h|--help)    sed -n '2,32p' "$0"; exit 0 ;;
        *) echo "Opcion desconocida: $a  (usa --help)"; exit 2 ;;
    esac
done

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[ -f CMakeLists.txt ] && [ -d android ] || die "ejecuta este script desde la carpeta raiz del proyecto (donde estan CMakeLists.txt y android/)."
command -v git >/dev/null || die "falta git."
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "esta carpeta no es un repositorio git (clona tu fork de GitHub o haz 'git init' y agrega el remoto)."
git remote get-url origin >/dev/null 2>&1 || die "el repositorio no tiene remoto 'origin'."
BRANCH=$(git rev-parse --abbrev-ref HEAD)
[ "$BRANCH" != "HEAD" ] || die "estas en 'detached HEAD': cambia a una rama (git switch main)."

# ------------------------------------------------------------------------------ 1. el workflow
if [ -f "$WF_FILE" ] && [ "$FORCE" != true ]; then
    say "Ya existe $WF_FILE (uso --forzar para reescribirlo)"
else
    say "Creando $WF_FILE"
    mkdir -p "$(dirname "$WF_FILE")"
    cat > "$WF_FILE" <<'YAML'
name: Build APK

on:
  workflow_dispatch:
    inputs:
      generic_cpu:
        description: "APK arm64 generico (sin optimizar para ARMv8.2)"
        type: boolean
        default: false

permissions:
  contents: read

concurrency:
  group: build-apk-${{ github.ref }}
  cancel-in-progress: true

jobs:
  apk:
    runs-on: ubuntu-24.04
    timeout-minutes: 350
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4

      # el setup descarga su propio SDK/NDK: se borran los preinstalados para tener disco de sobra
      - name: Liberar espacio en disco
        run: |
          sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc /opt/hostedtoolcache/CodeQL
          df -h /

      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: "17"

      - name: Herramientas del sistema
        run: |
          sudo apt-get update
          sudo apt-get install -y --no-install-recommends git curl unzip meson ninja-build pkg-config python3 make glslang-tools

      # SDK, NDK, SDL2, DXVK, libadrenotools, FFmpeg y lsfg-vk (~40 min la primera vez, despues sale de la cache)
      - name: Cache de dependencias
        id: deps-cache
        uses: actions/cache/restore@v4
        with:
          path: |
            ~/t5jool-android/sdk
            ~/t5jool-android/prefix
            ~/t5jool-android/prefix-t5
            ~/t5jool-android/src
          key: t5jool-deps-v1-${{ hashFiles('tools/android/setup.sh', 'tools/t5/build_android.sh', 'android/patches/dxvk-android.patch') }}
          restore-keys: |
            t5jool-deps-v1-

      - name: Preparar dependencias
        run: |
          chmod +x tools/android/*.sh tools/t5/*.sh
          tools/android/setup.sh

      # se guarda ya, para que un fallo posterior del motor no obligue a repetir el setup
      - name: Guardar cache de dependencias
        if: steps.deps-cache.outputs.cache-hit != 'true'
        uses: actions/cache/save@v4
        with:
          path: |
            ~/t5jool-android/sdk
            ~/t5jool-android/prefix
            ~/t5jool-android/prefix-t5
            ~/t5jool-android/src
          key: ${{ steps.deps-cache.outputs.cache-primary-key }}

      # firma estable opcional (secretos T5_KEYSTORE_B64 y T5_KEYSTORE_PASSWORD); sin ellos, clave de depuracion
      - name: Clave de firma (opcional)
        env:
          KS_B64: ${{ secrets.T5_KEYSTORE_B64 }}
          KS_PASS: ${{ secrets.T5_KEYSTORE_PASSWORD }}
        run: |
          if [ -n "$KS_B64" ] && [ -n "$KS_PASS" ]; then
            mkdir -p ~/.t5jool
            echo "$KS_B64" | base64 -d > ~/.t5jool/t5jool-release.jks
            echo "T5_KEYSTORE_PASSWORD=$KS_PASS" >> "$GITHUB_ENV"
            echo "Firmando con la clave de release de los secretos."
          else
            echo "Sin secretos de firma: el APK se firma con la clave de depuracion."
          fi

      - name: Compilar el APK
        env:
          GENERIC_CPU: ${{ inputs.generic_cpu }}
        run: |
          if [ "$GENERIC_CPU" = "true" ]; then export T5_ARMV80=1; fi
          tools/t5/build_android.sh
          ls -la out/

      - name: Subir el APK
        uses: actions/upload-artifact@v4
        with:
          name: T5Jool-APK
          path: out/*.apk
          if-no-files-found: error
          retention-days: 14
YAML
fi

# ------------------------------------------------------------------------ 2. commit y push
say "Subiendo cambios a GitHub (rama: $BRANCH)"
FILES=("$WF_FILE")
J=android/app/src/main/java/com/joolace/t5jool
for f in "$J/T5Settings.java" "$J/GameActivity.java" "$J/LauncherActivity.java"; do
    [ -f "$f" ] && FILES+=("$f")
done
git add -- "${FILES[@]}"
if git diff --cached --quiet; then
    echo "Nada nuevo que subir."
else
    git commit -q -m "Selector de DXVK importable y workflow de compilacion del APK" -- "${FILES[@]}"
fi
HAVE_GH=true
command -v gh >/dev/null 2>&1 || HAVE_GH=false
[ "$HAVE_GH" = true ] && gh auth setup-git >/dev/null 2>&1 || true
git push -u origin "$BRANCH"

# ----------------------------------------------------------------- 3. lanzar, esperar, bajar
manual() {
    cat <<EOF

Para lanzarlo a mano: abre tu repositorio en GitHub > pestana "Actions" > "Build APK" > "Run workflow".
Cuando termine, el APK esta al final de la ejecucion, en "Artifacts" (T5Jool-APK).
EOF
}

if [ "$HAVE_GH" != true ]; then
    echo "Falta la CLI 'gh': el workflow quedo subido pero no puedo dispararlo desde aqui."
    manual
    exit 0
fi
gh auth status >/dev/null 2>&1 || { echo "gh no tiene sesion iniciada (gh auth login)."; manual; exit 0; }

DEFAULT_BRANCH=$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name 2>/dev/null || echo "")
if [ -n "$DEFAULT_BRANCH" ] && [ "$DEFAULT_BRANCH" != "$BRANCH" ]; then
    echo "Aviso: GitHub solo deja disparar un workflow cuando ya existe en la rama por defecto ($DEFAULT_BRANCH)."
    echo "       Si falla, haz merge de '$BRANCH' en '$DEFAULT_BRANCH' o cambia a esa rama."
fi

PREV_ID=$(gh run list --workflow "$WF_NAME" --limit 1 --json databaseId -q '.[0].databaseId' 2>/dev/null || echo "")
say "Disparando el workflow (CPU generica: $GENERIC)"
# un workflow recien subido tarda unos segundos en quedar registrado: se reintenta
DISPATCHED=false
for _ in 1 2 3 4 5 6; do
    if gh workflow run "$WF_NAME" --ref "$BRANCH" -f generic_cpu="$GENERIC"; then DISPATCHED=true; break; fi
    echo "GitHub aun no registra el workflow, reintento en 8 s..."
    sleep 8
done
[ "$DISPATCHED" = true ] || { echo "No se pudo disparar el workflow."; manual; exit 1; }

RUN_ID=""
for _ in $(seq 1 30); do
    sleep 4
    RUN_ID=$(gh run list --workflow "$WF_NAME" --branch "$BRANCH" --limit 1 --json databaseId -q '.[0].databaseId' 2>/dev/null || echo "")
    [ -n "$RUN_ID" ] && [ "$RUN_ID" != "$PREV_ID" ] && break
    RUN_ID=""
done
[ -n "$RUN_ID" ] || { echo "No vi aparecer la ejecucion; revisa la pestana Actions en GitHub."; exit 1; }
echo "Ejecucion: $(gh run view "$RUN_ID" --json url -q .url)"

if [ "$WAIT" != true ]; then
    echo "Sin esperar (--no-esperar). Cuando termine:  gh run download $RUN_ID -n $ARTIFACT -D $OUT_DIR"
    exit 0
fi

say "Compilando en GitHub (la primera vez tarda 1-2 h; con la cache, bastante menos)"
if ! gh run watch "$RUN_ID" --interval 30 --exit-status; then
    echo; echo "El workflow fallo. Ultimas lineas del error:"
    gh run view "$RUN_ID" --log-failed 2>/dev/null | tail -60 || true
    exit 1
fi

say "Descargando el APK"
mkdir -p "$OUT_DIR"
gh run download "$RUN_ID" -n "$ARTIFACT" -D "$OUT_DIR"
echo
ls -la "$OUT_DIR"
echo
echo "Listo. Pasa el .apk al telefono e instalalo."
