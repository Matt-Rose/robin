"""Fetches the files of the models that he hears and speaks with, once. After that he
needs no network for them. About 1.3 GB, into ~/.cache/robin.

    pixi run interface-fetch
    pixi run interface-fetch --trial  # 1.3 GB more, for trying voices: trials/voices.py
    pixi run interface-fetch --faces  # 260 MB, to know a face

Each is one version from its usual home, and is refused unless its SHA-256 is the one
written here. What each is, and its licence: interface/README.md, "Hearing" and "His
voice".
"""

import argparse
import hashlib
import sys
import urllib.request
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from robin.interface.faces_models import FOLDER as FACES
from robin.interface.hearing import MODELS
from robin.interface.voice import VOICE

HUGGING = "https://huggingface.co"
PARAKEET = (
    f"{HUGGING}/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
    "/resolve/c71fb9dd741f3f98f5149db796c59affd29341f3"
)
SMOL = (
    f"{HUGGING}/HuggingFaceTB/SmolLM2-135M-Instruct"
    "/resolve/12fd25f77366fa6b3b4b768ec3050bf629380bac"
)
SPEAKERS = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download"
    "/speaker-recongition-models"  # it's spelt so
)
SILERO = "https://raw.githubusercontent.com/snakers4/silero-vad/v6.3/src/silero_vad"


@dataclass(frozen=True)
class File:
    name: str
    url: str
    sha256: str


FILES = (
    File(
        "encoder.int8.onnx",
        f"{PARAKEET}/encoder.int8.onnx",
        "928beda4b0aeebed5f577a60d7047a798228073fc3d32782ed3e7526f5760353",
    ),
    File(
        "decoder.int8.onnx",
        f"{PARAKEET}/decoder.int8.onnx",
        "4d097bae3bac5c96018d5293ba39f1b657296102b142affda40378f38b020f41",
    ),
    File(
        "joiner.int8.onnx",
        f"{PARAKEET}/joiner.int8.onnx",
        "77a29f3e5ac7d37074e0af465391b80f314015d5b97f0f90c6c7767f1d56f428",
    ),
    File(
        "tokens.txt",
        f"{PARAKEET}/tokens.txt",
        "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d",
    ),
    File(
        "bpe.vocab",
        f"{PARAKEET}/bpe.vocab",
        "23286427234a08393da0a6511bbccaf8edab3dc77378279d8b129137a235dbbb",
    ),
    File(
        "silero_vad.onnx",
        f"{SILERO}/data/silero_vad.onnx",
        "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31",
    ),
    File(
        "smollm2-int8.onnx",
        f"{SMOL}/onnx/model_int8.onnx",
        "a7c33f9ef85d06734cc9d1f943f7e2ba57c77e769df727f4d3e217d9f672b0cc",
    ),
    File(
        "smollm2-tokenizer.json",
        f"{SMOL}/tokenizer.json",
        "9ca9acddb6525a194ec8ac7a87f24fbba7232a9a15ffa1af0c1224fcd888e47c",
    ),
    File(
        "resnet293.onnx",
        f"{SPEAKERS}/wespeaker_en_voxceleb_resnet293_LM.onnx",
        "2aabeca5e19cc249b2cffe709953ca7302e7eb6477b9e2ce81ab919be7e9ddcd",
    ),
)


# ---- his voice: voice_models.py ----

KOKORO = (
    f"{HUGGING}/hexgrad/Kokoro-82M/resolve/f3ff3571791e39611d31c381e3a41a3af07b4987"
)
MISAKI = (
    "https://raw.githubusercontent.com/hexgrad/misaki"
    "/e820629b96334db28227df37f280e4836d46fadb/misaki/data"
)
SPEAKING = (
    File(
        "config.json",
        f"{KOKORO}/config.json",
        "5abb01e2403b072bf03d04fde160443e209d7a0dad49a423be15196b9b43c17f",
    ),
    File(
        "kokoro-v1_0.pth",
        f"{KOKORO}/kokoro-v1_0.pth",
        "496dba118d1a58f5f3db2efc88dbdc216e0483fc89fe6e47ee1f2c53f18ad1e4",
    ),
    File(
        "bf_alice.pt",
        f"{KOKORO}/voices/bf_alice.pt",
        "d292651b6af6c0d81705c2580dcb4463fccc0ff7b8d618a471dbb4e45655b3f3",
    ),
    File(
        "bf_emma.pt",
        f"{KOKORO}/voices/bf_emma.pt",
        "d0a423deabf4a52b4f49318c51742c54e21bb89bbbe9a12141e7758ddb5da701",
    ),
    File(
        "bf_isabella.pt",
        f"{KOKORO}/voices/bf_isabella.pt",
        "cdd4c37003805104d1d08fb1e05855c8fb2c68de24ca6e71f264a30aaa59eefd",
    ),
    File(
        "bf_lily.pt",
        f"{KOKORO}/voices/bf_lily.pt",
        "6e09c2e481e2d53004d7e5ae7d3a325369e130a6f45c35a6002de75084be9285",
    ),
    File(
        "bm_daniel.pt",
        f"{KOKORO}/voices/bm_daniel.pt",
        "fc3fce4e9c12ed4dbc8fa9680cfe51ee190a96444ce7c3ad647549a30823fc5d",
    ),
    File(
        "bm_fable.pt",
        f"{KOKORO}/voices/bm_fable.pt",
        "d44935f3135257a9064df99f007fc1342ff1aa767552b4a4fa4c3b2e6e59079c",
    ),
    File(
        "bm_george.pt",
        f"{KOKORO}/voices/bm_george.pt",
        "f1bc812213dc59774769e5c80004b13eeb79bd78130b11b2d7f934542dab811b",
    ),
    File(
        "bm_lewis.pt",
        f"{KOKORO}/voices/bm_lewis.pt",
        "b5204750dcba01029d2ac9cec17aec3b20a6d64073c579d694a23cb40effbd0e",
    ),
    File(
        "gb_gold.json",
        f"{MISAKI}/gb_gold.json",
        "29e62f4b60261c88f7f3c2c7811ca3825978948090b72d2b27d565b729282f71",
    ),
    File(
        "gb_silver.json",
        f"{MISAKI}/gb_silver.json",
        "48131e2d92ccc41655f4543e87e0f938e71463eb5a54be7f0693bb712ebb6bce",
    ),
)

# ---- to try voices with: trials/phones.py ----

TRIAL = Path("~/.cache/robin/trial")
PHONES = (
    f"{HUGGING}/facebook/wav2vec2-lv-60-espeak-cv-ft"
    "/resolve/ae45363bf3413b374fecd9dc8bc1df0e24c3b7f4"
)
LISTENING = (
    File(
        "phones.bin",
        f"{PHONES}/pytorch_model.bin",
        "3173bde9e9ce490fa0f989e413c42f25bc1820c020adc1e6b9b87025b3cfcc5e",
    ),
    File(
        "phones.json",
        f"{PHONES}/vocab.json",
        "d732ab2456c0c017930001dc9af0b41b3b93d25b2eb9740bf9d925508d7d87d0",
    ),
)


# ---- faces: interface/README.md, "Faces" ----

ZOO = (
    "https://media.githubusercontent.com/media/opencv/opencv_zoo"
    "/48b10fa505aeb51fbd127fc60a5c660040e823b7/models"
)
AURA = f"{HUGGING}/fal/AuraFace-v1/resolve/af6d057c9b0ec4071d4c49c80e3539258798b609"
KNOWING = (
    File(
        "yunet.onnx",
        f"{ZOO}/face_detection_yunet/face_detection_yunet_2026may.onnx",
        "ebafce4e3c118d6554634be5c27ab333b4c047a9a8c3faf1d7cf93101c22f0f0",
    ),
    File(
        "auraface.onnx",
        f"{AURA}/glintr100.onnx",
        "a7933ea5330113b01c9b60351d8f4c33003f145d8470ac5f0e52ee2effe25c60",
    ),
)


class Wrong(Exception):
    """What came isn't the file that was tried here."""


def _sum(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _open(url: str) -> IO[bytes]:
    answer: Any = urllib.request.urlopen(url, timeout=60)
    return answer


def fetch(
    folder: Path,
    files: Sequence[File] = FILES,
    open_url: Callable[[str], IO[bytes]] = _open,
    say: Callable[[str], None] = print,
) -> None:
    """All of them, there and right. One that's there already is checked again. One that
    isn't right never gets its name, so nothing can load it."""
    folder.mkdir(parents=True, exist_ok=True)
    for file in files:
        path = folder / file.name
        if path.exists() and _sum(path) == file.sha256:
            say(f"{file.name}: here already")
            continue
        path.unlink(missing_ok=True)
        part = folder / f"{file.name}.part"
        try:
            with closing(open_url(file.url)) as come, part.open("wb") as f:
                while data := come.read(1 << 20):
                    f.write(data)
            if _sum(part) != file.sha256:
                raise Wrong(f"{file.name} isn't the file that it should be")
            part.replace(path)
        finally:
            part.unlink(missing_ok=True)
        say(f"{file.name}: fetched")


def main() -> None:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    p.add_argument("--trial", action="store_true")
    p.add_argument("--faces", action="store_true", help="only these")
    args = p.parse_args()
    trial: bool = args.trial
    try:
        if args.faces:
            fetch(FACES.expanduser(), KNOWING)
            return
        fetch(MODELS.expanduser())
        fetch(VOICE.expanduser(), SPEAKING)
        fetch(FACES.expanduser(), KNOWING[:1])  # to see that somebody is there
        if trial:
            fetch(TRIAL.expanduser(), LISTENING)
    except (OSError, Wrong) as e:
        sys.exit(f"Not all of them came: {e}. Run it again.")


if __name__ == "__main__":
    main()
