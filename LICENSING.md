# Licences

Copyright (C) 2026 The Robin authors. Anybody may use, study, change and share all of this. Whoever passes on
a changed version, or a robot made from it, has to pass on its source under the same terms.

| What | Files | Licence |
|---|---|---|
| **The program:** code, tests, settings, and the words that his mind is given | Everything that isn't below, `agent/prompts/` included | GNU General Public License, version 3 or any later version (GPL-3.0-or-later) |
| **The hardware design:** wiring, 3D models and circuit boards | `HARDWARE.md` and `hardware/` | CERN Open Hardware Licence version 2, strongly reciprocal (CERN-OHL-S-2.0) |
| **Everything else that's written:** plans, reasons, instructions, work orders | Every other `.md` file | Creative Commons Attribution-ShareAlike 4.0 (CC-BY-SA-4.0) |

The licences are in `LICENSES/`. `REUSE.toml` says the same as this table for programs to read, and wins if they
differ. **There is no warranty,** as each of them says. This is a robot that moves among people, and nothing in
it has been built or tested yet.

**A robot or a board made from the hardware design** has to come with that design, or say where to find it:
this repository.

## Whose work is in here besides ours

These follow somebody else's program closely enough that their licence still counts. All but KiCad's shapes were written anew, so none
of those is a copy, and any mistake in them is ours.

| File | Follows | Licence |
|---|---|---|
| `src/robin/interface/kokoro.py` | [Kokoro](https://github.com/hexgrad/kokoro), by hexgrad | Apache 2.0 |
| `src/robin/interface/trials/phones.py` | wav2vec 2.0, by Facebook AI Research, as in Hugging Face's [Transformers](https://github.com/huggingface/transformers) | Apache 2.0 |
| `interface/way/patient.xml` | Nav2's own [behaviour trees](https://github.com/ros-navigation/navigation2) | Apache 2.0 |
| `hardware/boards/`, the shapes of the parts | [KiCad's footprint library](https://gitlab.com/kicad/libraries/kicad-footprints): these are copied, not written anew | CC BY-SA 4.0, with an exception that lets any board use them |
| `safety-controller/firmware/lights.pio` | `ws2812.pio` in Raspberry Pi's [pico-examples](https://github.com/raspberrypi/pico-examples) | BSD-3-Clause |

**What's fetched, and never copied into here,** keeps its own licence: the libraries in `pyproject.toml`, the Pico
SDK and ST's sensor drivers (both BSD-3-Clause), and the models in `interface/README.md` and `agent/README.md`.
Two of those models are under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): Parakeet, by NVIDIA, as converted by the makers of `sherpa-onnx`, and ResNet293, by WeSpeaker, which takes that licence from VoxCeleb, the recordings it was trained on.
A card or a firmware file that's built from this has some of them inside, so whoever hands one on has to
pass on their notices too.

## Adding something

- By sending a change you agree that it's under the licence that the table gives for its file.
- Something of somebody else's may come in only if its licence allows it under ours, and then it gets a line above.
  MIT, BSD and Apache 2.0 do. "Non-commercial", "GPL version 2 only" and no licence at all don't.
