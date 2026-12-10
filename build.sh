#!/data/data/com.termux/files/usr/bin/bash
# Build the packaged DEX from Repl.java. All diagnostics are printed to stderr.
# Environment overrides: ANDROID_JAR, D8, JAVA, JAVAC.

set -eu

die() {
    echo "build.sh: error: $*" >&2
    exit 1
}

info() {
    echo "build.sh: $*"
}

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SOURCE="$SCRIPT_DIR/Repl.java"
CLASSES_DIR="$SCRIPT_DIR/java-build/classes"
DEX_WORK_DIR="$SCRIPT_DIR/dex-build"
TARGET_DEX="$SCRIPT_DIR/src/termux_android_bridge/runtime/repl.dex"

[ -f "$SOURCE" ] || die "Java source not found: $SOURCE"

# 1. android.jar -----------------------------------------------------------
ANDROID_JAR="${ANDROID_JAR:-}"
if [ -z "$ANDROID_JAR" ] && [ -n "${PREFIX:-}" ] && [ -f "$PREFIX/share/java/android.jar" ]; then
    ANDROID_JAR="$PREFIX/share/java/android.jar"
fi
if [ -z "$ANDROID_JAR" ]; then
    for base in "${ANDROID_HOME:-}" "${ANDROID_SDK_ROOT:-}" /opt/android-sdk /usr/lib/android-sdk; do
        if [ -n "$base" ]; then
            candidate="$(ls -1d "$base"/platforms/android-*/android.jar 2>/dev/null | sort -V | tail -n 1 || true)"
            if [ -n "$candidate" ] && [ -f "$candidate" ]; then
                ANDROID_JAR="$candidate"
                break
            fi
        fi
    done
fi
[ -n "$ANDROID_JAR" ] || die "android.jar not found. Set ANDROID_JAR=/path/to/android.jar"
[ -f "$ANDROID_JAR" ] || die "ANDROID_JAR does not exist: $ANDROID_JAR"

# 2. javac -----------------------------------------------------------------
JAVAC_BIN="${JAVAC:-}"
if [ -z "$JAVAC_BIN" ]; then
    JAVAC_BIN="$(command -v javac || true)"
fi
[ -n "$JAVAC_BIN" ] || die "javac not found. Install OpenJDK (pkg install openjdk-21) or set JAVAC"
[ -x "$JAVAC_BIN" ] || die "javac is not executable: $JAVAC_BIN"

JAVA_BIN="${JAVA:-}"
if [ -z "$JAVA_BIN" ]; then
    JAVA_BIN="$(command -v java || true)"
fi

# 3. D8 --------------------------------------------------------------------
D8_BIN="${D8:-}"
if [ -z "$D8_BIN" ]; then
    D8_BIN="$(command -v d8 || true)"
fi
if [ -z "$D8_BIN" ] && [ -n "${PREFIX:-}" ] && [ -f "$PREFIX/share/java/d8.jar" ]; then
    D8_BIN="$PREFIX/share/java/d8.jar"
fi
if [ -z "$D8_BIN" ]; then
    for base in "${ANDROID_HOME:-}" "${ANDROID_SDK_ROOT:-}" /opt/android-sdk; do
        if [ -n "$base" ]; then
            candidate="$(ls -1d "$base"/build-tools/*/d8 2>/dev/null | sort -V | tail -n 1 || true)"
            if [ -n "$candidate" ] && [ -x "$candidate" ]; then
                D8_BIN="$candidate"
                break
            fi
        fi
    done
fi
[ -n "$D8_BIN" ] || die "D8 not found. Install D8 (pkg install d8) or set D8=/path/to/d8"

case "$D8_BIN" in
    *.jar)
        [ -n "$JAVA_BIN" ] && [ -x "$JAVA_BIN" ] || \
            die "JAVA is required to run a D8 jar. Set JAVA=/path/to/java"
        D8_CMD=("$JAVA_BIN" -cp "$D8_BIN" com.android.tools.r8.D8)
        ;;
    *)
        if command -v "$D8_BIN" >/dev/null 2>&1; then
            D8_CMD=("$D8_BIN")
        elif [ -x "$D8_BIN" ]; then
            D8_CMD=("$D8_BIN")
        else
            die "D8 is not executable: $D8_BIN"
        fi
        ;;
esac

info "android.jar: $ANDROID_JAR"
info "javac:       $JAVAC_BIN"
info "D8:          ${D8_CMD[*]}"

# 4. Compile with Java 8-compatible bytecode -------------------------------
rm -rf "$SCRIPT_DIR/java-build" "$DEX_WORK_DIR"
mkdir -p "$CLASSES_DIR" "$DEX_WORK_DIR" "$(dirname "$TARGET_DEX")"

info "compiling $SOURCE"
if ! "$JAVAC_BIN" --release 8 -classpath "$ANDROID_JAR" -d "$CLASSES_DIR" "$SOURCE"; then
    die "javac failed"
fi

CLASS_LIST=()
while IFS= read -r class_file; do
    [ -n "$class_file" ] && CLASS_LIST+=("$class_file")
done < <(find "$CLASSES_DIR" -type f -name '*.class' -print)
[ "${#CLASS_LIST[@]}" -gt 0 ] || die "javac produced no .class files"

# 5. Convert classes to DEX ------------------------------------------------
info "converting ${#CLASS_LIST[@]} class file(s) to DEX"
if ! "${D8_CMD[@]}" --lib "$ANDROID_JAR" --min-api 26 \
        --output "$DEX_WORK_DIR" "${CLASS_LIST[@]}"; then
    die "D8 failed"
fi

COMPILED_DEX="$DEX_WORK_DIR/classes.dex"
[ -f "$COMPILED_DEX" ] || die "D8 did not produce classes.dex"
cp "$COMPILED_DEX" "$TARGET_DEX"

# 7. Validate the result ---------------------------------------------------
[ -f "$TARGET_DEX" ] || die "missing DEX: $TARGET_DEX"
[ -s "$TARGET_DEX" ] || die "empty DEX: $TARGET_DEX"
DEX_MAGIC="$(head -c 3 "$TARGET_DEX" || true)"
[ "$DEX_MAGIC" = "dex" ] || die "$TARGET_DEX does not look like a DEX file (bad magic)"

info "built $TARGET_DEX ($(wc -c < "$TARGET_DEX") bytes)"
