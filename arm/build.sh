#!/usr/bin/env bash
# Local to one unprivileged Oracle helper. No cloud API calls or external uploads.
set -euo pipefail
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME
top=$(cd "$(dirname "$0")" && pwd)
dir="${XDG_CACHE_HOME:-$HOME/.cache}/rolad-arm-v1"
mkdir -p "$dir"
cd "$dir"
export MAMBA_ROOT_PREFIX="$dir/mamba"
exec 9>"$dir/build.lock"
flock -w 1000 9
if [[ ! -e ready ]]; then
  test "$(uname -m)" = aarch64
  test "$(df -Pk . | awk 'END {print $4}')" -gt 5242880
  echo dependencies > stage
  fetch() {
    if [[ ! -f "$2" ]] || ! echo "$3  $2" | sha256sum -c --status; then
      curl --proto '=https' --proto-redir '=https' --max-time 100 --retry 2 -fsSL "$1" -o "$2.part"
      echo "$3  $2.part" | sha256sum -c --status
      mv -f "$2.part" "$2"
    fi
  }
  fetch https://conda.anaconda.org/conda-forge/linux-aarch64/micromamba-2.10.0-1.tar.bz2 micromamba.tbz e36cb66243374ea21d98a635e5ed697f270e0b0d4007972512bab2a10bad2174
  echo extract > stage
  mkdir -p bin
  if command -v python3 >/dev/null 2>&1 && python3 -I -c 'import bz2, tarfile' 2>/dev/null; then
    python3 -I - <<'PYTHON'
import tarfile
from pathlib import Path
with tarfile.open("micromamba.tbz","r:bz2") as tar:
    member=tar.getmember("bin/micromamba")
    assert member.isfile() and 0<member.size<60000000
    Path("bin/micromamba").write_bytes(tar.extractfile(member).read())
PYTHON
    chmod 700 bin/micromamba
  else
    fetch https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-1/micromamba-linux-aarch64 bin/micromamba 5f052d6b83c48b49cadd4a1819600835e8d9d33052879a9b68c9880de90e4b07
    chmod 700 bin/micromamba
  fi
  if [[ ! -e env.done ]]; then
    echo compiler > stage
    bin/micromamba create --no-rc --yes --override-channels -c conda-forge -p "$dir/env" python=3.12 pip 'gxx_linux-aarch64=13' 'cmake<4' make
    touch env.done
  fi
  export PATH="$dir/env/bin:$PATH"
  export CC="$dir/env/bin/aarch64-conda-linux-gnu-gcc"
  export CXX="$dir/env/bin/aarch64-conda-linux-gnu-g++"
  test -x "$CXX"

  echo python > stage
  if [[ ! -e python.done ]]; then
    python -m pip --isolated install --no-cache-dir --disable-pip-version-check --retries 2 pybind11==2.13.6 torch==2.9.1 numpy optree dm-env gym gymnasium msgpack packaging
    touch python.done
  fi
  echo sources > stage
  mkdir -p inc/concurrentqueue rt
  archive() {
    fetch "https://codeload.github.com/$2/tar.gz/$3" "$1.tgz" "$4"
    mkdir -p "$1"
    tar xzf "$1.tgz" --strip-components=1 -C "$1"
  }
  archive fmt fmtlib/fmt e69e5f977d458f2650bb346dadf2ad30c5320281 1723f27eed50e751037f49dcdf73e33b17658f1178ea1c1f829a30bb02335745
  archive SQLiteCpp SRombauts/SQLiteCpp bd5bf7996adaafad736ec5b4a185e9822edbe95c eb03125ad033498ca1455644ac6bae7aad4bbfe2d3aa5baac7a3c6da2c479c78
  archive unordered_dense martinus/unordered_dense 231e48c9426bd21c273669e5fdcd042c146975cf 3eaee81c405178662cc6352b6ac44d8851427a2ba22c03578618fdfe54ead829
  archive concurrentqueue cameron314/concurrentqueue 6dd38b8a1dbaa7863aa907045f32308a56a6ff5d 7d702475761ad37c2e4c288b93514754e5dba2dc8758a5fa29b13808006ea2bc
  archive glog google/glog b33e3bad4c46c8a6345525fd822af355e5ef9446 a4cd355a2cfed97becab504a177839c9067901900434e91bc375e292d92206f7
  archive ygopro-core Fluorohydride/ygopro-core f96929650ff8685b82fd48670126eae406366734 2990e2f0fbd5c80be36d10982e6ef9f5f3a2fd1bfc5f1e63efa1b67545330e52
  archive code whereisrachel/rolad-lab 998230aeb9fa80031ed24967168076c99e09c254 84eedc952815bf3f8322b683527aebab8ca41535c8375f9dd4b8601ddcee5618
  [[ -L inc/concurrentqueue/moodycamel ]] || ln -s ../../concurrentqueue inc/concurrentqueue/moodycamel
  fetch https://www.lua.org/ftp/lua-5.4.7.tar.gz lua.tgz 9fbf5e28ef86c69858f6d3d34eccc32e911c1a28b4120ff3e84aaa70cfbf1e30
  fetch https://raw.githubusercontent.com/whereisrachel/rolad-lab/1e7b3c972e1a34d149d635bc9840a4050e231d87/ygoai-runtime.tar.gz rt.tgz d3401efc6fe81a47484c930b2ca14f1025f72339a7752cebc1708881aa0b99aa
  fetch https://raw.githubusercontent.com/whereisrachel/rolad-lab/b95201988410e3fca0f268938d258e123cc1e644/fixed/best-1764.5M.pt fixed.pt fae03ce16f1d9951d5f44108be286a8c7a0400547fbc6eb56d03911c2b09c756
  tar xzf lua.tgz
  tar xzf rt.tgz -C rt
  sed -i '14i#include <cstring>' ygopro-core/field.h
  sed -i -e '11i extern "C" {' -e '14i }' ygopro-core/interpreter.h
  echo compile > stage
  cmake -S glog -B g -DCMAKE_BUILD_TYPE=Release -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DWITH_GFLAGS=OFF -DWITH_UNWIND=OFF -DBUILD_TESTING=OFF -DBUILD_SHARED_LIBS=OFF
  cmake --build g -j2
  make -C lua-5.4.7/src -j2 liblua.a CC="$CC" AR="$dir/env/bin/aarch64-conda-linux-gnu-ar rcu" RANLIB="$dir/env/bin/aarch64-conda-linux-gnu-ranlib" MYCFLAGS="-O2 -fPIC -DLUA_USE_POSIX"
  E=rt/ygo-agent/ygoenv
  export CFLAGS="-O2 -fsigned-char -fno-strict-aliasing -fwrapv -g1 -fPIC -std=c++17 -DFMT_HEADER_ONLY -I. -Iinc -Ifmt/include -ISQLiteCpp/include -ISQLiteCpp/sqlite3 -Iunordered_dense/include -Ilua-5.4.7/src -Ig -Iglog/src -I$E $(python -m pybind11 --includes)"
  "$CC" -O2 -fPIC -c SQLiteCpp/sqlite3/sqlite3.c -o sqlite3.o
  printf '%s\n' ygopro-core/*.cpp SQLiteCpp/src/*.cpp | xargs -P2 -n1 bash -ec '"$CXX" $CFLAGS -c "$0" -o "$(echo "$0" | tr / _).o"'
  # The old optional draw injection extension has no source in the upstream core.
  # Do not expose its two Python bindings. Natural draws and the replay API remain.
  sed -i '/m.def("set_forced_draws"/d; /m.def("forced_draws_done"/d' "$E/ygoenv/ygopro/ygopro.cpp"
  "$CXX" $CFLAGS -c "$E/ygoenv/ygopro/ygopro.cpp" -o wrapper.o
  "$CXX" -shared -Wl,-rpath,"$dir/env/lib" -o "$E/ygoenv/ygopro/ygopro_ygoenv.so" ./*.o lua-5.4.7/src/liblua.a g/libglog.a -pthread -ldl -lm
  ulimit -c 0
  echo check > stage
  PYTHONPATH="$dir/rt/ygo-agent:$dir/rt/ygo-agent/ygoenv" ROLAD_RUN="$dir/rt/run" python -B code/verified/test_full_train.py
  PYTHONPATH="$dir/rt/ygo-agent:$dir/rt/ygo-agent/ygoenv" ROLAD_RUN="$dir/rt/run" python -X faulthandler -u -B code/verified/checks.py fixed.pt "$dir/evidence-$" --depth 16
  touch ready
  echo ready > stage
fi
flock -u 9
exec 9>&-
export PYTHONPATH="$dir/code/verified:$dir/code/port:$dir/rt/ygo-agent:$dir/rt/ygo-agent/ygoenv"
export ROLAD_RUN="$dir/rt/run"
exec "$dir/env/bin/python" -B "$top/native_games.py" fixed.pt fixed.pt "$1" "$2"
