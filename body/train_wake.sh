#!/bin/sh
# Trains the wake word "Hello Robin", on a Mac with Apple's own chip. About an
# hour and a half, and 12 GB of disk.
#
# It makes speech with LiveKit's service, which costs about $1.60 of the account's credit
# the first time. Speech that's already made is kept, and costs nothing again. Only the
# phrases below are sent. Everything stays outside this repository.
#
# First put LIVEKIT_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET in ~/.config/robin/livekit.env
set -eu
WORK="$HOME/.cache/robin/train"
OUT="$HOME/.config/robin"
mkdir -p "$WORK" "$OUT"
cd "$WORK"
if [ ! -f pixi.toml ]; then
    cat > pixi.toml <<'END'
[workspace]
name = "train-wake"
channels = ["conda-forge"]
platforms = ["osx-arm64"]
[system-requirements]
macos = "14.0"
[dependencies]
python = "3.13.*"
[pypi-dependencies]
livekit-wakeword = { version = "==2.2.0", extras = ["train"] }
END
fi
pixi install
set -a
. "$OUT/livekit.env"
set +a
# Names and greetings that are close to his, and must not wake him.
pixi run livekit-wakeword setup --wakeword "hello robin" \
    --hard-negative "hello robert" --hard-negative "hello robbie" \
    --hard-negative "hello rob" --hard-negative "hello robot" \
    --hard-negative "hello ruben" --hard-negative "hello rowan" \
    --hard-negative "yellow robin" --hard-negative "hello roger" \
    --hard-negative "robin" --hard-negative "hello"
pixi run livekit-wakeword train --wakeword "hello robin" --type standard --out "$OUT"
shasum -a 256 "$OUT/hello_robin.onnx"
