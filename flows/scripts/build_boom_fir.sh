#!/usr/bin/env bash
# BOOM design source -> FIRRTL 3.3.0 for the pinned revision.
#
#   designs/boom/riscv-boom (upstream sources) + designs/boom/scala (BOOM tile config)
#     --rocket-chip assembly + scalac + diplomacy.Main-->  TestHarness.fir
#     --designs/boom/scripts/strip_fir.py-------------->  TestHarness.fir (stripped)
#
# The design is the upstream rocket-chip TestHarness with a BOOM tile in the
# place of the Rocket core, the same system perimeter the Rocket baseline uses.
#
# The sources are compiled through paths relative to the repository root, so the source
# locations in the FIRRTL text and its digest do not depend on the checkout location.
# The result is checked against designs/boom/spec.json.
#
# Usage: build_boom_fir.sh [--out-dir DIR]
# Env: ROCKET_CHIP_DIR   rocket-chip checkout to use (default: clone into OUT/rocket-chip)
#      COURSIER_CACHE    coursier cache with the Scala and chisel-plugin jars
#                        (default: ~/.cache/coursier; filled by the mill assembly)
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

say() { echo "[boom-fir] $*" >&2; }

out=""
if [[ $# -eq 2 && "$1" == --out-dir ]]; then
  out="$2"
elif [[ $# -ne 0 ]]; then
  echo "usage: build_boom_fir.sh [--out-dir DIR]" >&2
  exit 2
fi
out="${out:-$(pyc_out_root)/boom}"
mkdir -p "${out}"
out="$(cd -- "${out}" && pwd)"

spec="${PYC_ROOT_DIR}/designs/boom/spec.json"
eval "$(python3 - "${spec}" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
src = s["source"]
print(f"BOOM_SHA={src['upstream'].split('@')[1]}")
print(f"RC_SHA={src['rocketChip']['upstream'].split('@')[1]}")
print(f"RC_REPO={src['rocketChip']['repo']}")
print(f"SCALA={src['toolchain']['scala']}")
print(f"CHISEL={src['toolchain']['chisel']}")
print(f"TOP={s['source']['upstreamTop']}")
print(f"CONFIG={s['source']['upstreamConfig']}")
print(f"FIR_SHA={s['expected']['firSha256']}")
PY
)"

# 1. rocket-chip checkout at the pinned revision and its assembly jar
rc="${ROCKET_CHIP_DIR:-${out}/rocket-chip}"
if [[ ! -d "${rc}/.git" ]]; then
  say "clone rocket-chip -> ${rc}"
  git clone --quiet "${RC_REPO}" "${rc}"
fi
git -C "${rc}" fetch --quiet origin "${RC_SHA}" || true
git -C "${rc}" checkout --quiet "${RC_SHA}"
git -C "${rc}" submodule update --init --recursive --quiet
# mill takes its version from .mill-version in the working directory
cp -f "${PYC_ROOT_DIR}/designs/rocket/rocketchip/.mill-version" "${rc}/.mill-version"
command -v java >/dev/null || pyc_die "java not found (JDK 17 required)"
export PATH="${HOME}/.local/bin:${PATH}"
command -v mill >/dev/null || pyc_die "mill not found (wrapper: ~/.local/bin/mill)"
jar="${out}/rocketchip-assembly.jar"
say "mill rocket-chip[${CHISEL}].assembly"
(cd "${rc}" && mill -i "rocketchip[${CHISEL}].assembly") > "${out}/assembly.log" 2>&1 \
  || { tail -n 30 "${out}/assembly.log" >&2; pyc_die "rocket-chip assembly failed (see ${out}/assembly.log)"; }
cp -f "${rc}/out/rocketchip/${CHISEL}/assembly.dest/out.jar" "${jar}"

# 2. compiler and chisel plugin from the coursier cache
m2="${COURSIER_CACHE:-${XDG_CACHE_HOME:-${HOME}/.cache}/coursier/v1}/https/repo1.maven.org/maven2"
scalac="${m2}/org/scala-lang/scala-compiler/${SCALA}/scala-compiler-${SCALA}.jar"
scalalib="${m2}/org/scala-lang/scala-library/${SCALA}/scala-library-${SCALA}.jar"
scalareflect="${m2}/org/scala-lang/scala-reflect/${SCALA}/scala-reflect-${SCALA}.jar"
plugin="${m2}/org/chipsalliance/chisel-plugin_2.13.12/${CHISEL}/chisel-plugin_2.13.12-${CHISEL}.jar"
[[ -f "${scalac}" && -f "${plugin}" ]] \
  || pyc_die "scala ${SCALA} / chisel-plugin ${CHISEL} jars not found under ${m2} (set COURSIER_CACHE)"

# 3. compile the upstream sources and the tile config
classes="${out}/scala-classes"
rm -rf "${classes}"
mkdir -p "${classes}"
(
  cd "${PYC_ROOT_DIR}"
  find designs/boom/riscv-boom/src/main/scala/v4 -name '*.scala' | sort
  ls designs/boom/scala/*.scala
) > "${out}/scala-sources.txt"
say "scalac $(wc -l < "${out}/scala-sources.txt") sources"
(
  cd "${PYC_ROOT_DIR}"
  java -Xss8m -Xmx16g -cp "${scalac}:${scalalib}:${scalareflect}" scala.tools.nsc.Main \
    -usejavacp -d "${classes}" -Xplugin:"${plugin}" -Ymacro-annotations \
    -classpath "${jar}" @"${out}/scala-sources.txt"
) > "${out}/scalac.log" 2>&1 \
  || { tail -n 30 "${out}/scalac.log" >&2; pyc_die "scalac failed (see ${out}/scalac.log)"; }

# 4. elaborate and strip
rm -rf "${out}/fir" "${out}/fir-raw"
mkdir -p "${out}/fir" "${out}/fir-raw"
# The BootROM reads ./bootrom/bootrom.img relative to the working directory, so the
# design is elaborated from the rocket-chip checkout.
say "elaborate ${TOP} with ${CONFIG}"
(
  cd "${rc}" && java -Xss64m -Xmx16g -cp "${classes}:${jar}:${rc}/src/main/resources" \
    freechips.rocketchip.diplomacy.Main --dir "${out}/fir-raw" --top "${TOP}" --config "${CONFIG}"
) > "${out}/elaborate.log" 2>&1 \
  || { tail -n 30 "${out}/elaborate.log" >&2; pyc_die "elaboration failed (see ${out}/elaborate.log)"; }
fir="${out}/fir/TestHarness.fir"
python3 "${PYC_ROOT_DIR}/designs/boom/scripts/strip_fir.py" "${out}/fir-raw/TestHarness.fir" "${fir}"
actual="$(sha256sum "${fir}" | cut -d' ' -f1)"
[[ "${actual}" == "${FIR_SHA}" ]] \
  || pyc_die "FIRRTL digest ${actual} != spec.json ${FIR_SHA}: the sources or the toolchain changed"

echo "BOOM_FIR ${fir} sha256=${actual}" >&2
