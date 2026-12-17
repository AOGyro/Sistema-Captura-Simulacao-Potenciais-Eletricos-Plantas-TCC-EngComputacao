#!/bin/sh
# roda_estresse.sh — compila o firmware em MODO_ESTRESSE com a aceleração pedida e roda no emulador.
# Uso: sh roda_estresse.sh <aceleracao> <segundos_reais>     (ex.: sh roda_estresse.sh 50 150)
# Precisa de ARDUINO_CLI e QEMU apontando para os executáveis (ver LEIA-ME.md).
ACEL=$1; SEG=${2:-150}
ARDUINO_CLI=${ARDUINO_CLI:-/c/Users/conne/ferramentas_pmi/arduino-cli.exe}
QEMU=${QEMU:-/c/Users/conne/ferramentas_pmi/qemu/bin/qemu-system-riscv32.exe}
F="-DMODO_SIMULADO=1 -DMODO_ESTRESSE=1 -DUSAR_WIFI=0 -DUSAR_LORA=0 -DACELERACAO=$ACEL"
cd "$(dirname "$0")/../pmi_no" || exit 1
"$ARDUINO_CLI" compile --fqbn esp32:esp32:esp32c3:FlashMode=dio \
  --build-property "compiler.cpp.extra_flags=$F" --build-property "compiler.c.extra_flags=$F" \
  --output-dir "$TEMP/pmi_estresse" . | grep -E "error|Sketch uses"
cd "$TEMP/pmi_estresse" || exit 1
timeout "$SEG" "$QEMU" -nographic -machine esp32c3 -drive file=pmi_no.ino.merged.bin,if=mtd,format=raw -icount shift=3 \
  2>&1 | tr -d '\r' > "$OLDPWD/../resultados/estresse_x$ACEL.txt"
R="$OLDPWD/../resultados/estresse_x$ACEL.txt"
# guarda só as 30 primeiras linhas CSV e as linhas de estado (o arquivo inteiro passa de 10 MB)
{ head -30 "$R" | grep -v "^#"; grep -E "^#|task_wdt|Guru|rst:" "$R"; } > "$R.tmp" && mv "$R.tmp" "$R"
grep "^#" "$R" | tail -4
