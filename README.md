# RED, a local AI wingman for Galaxy Unwritten

**[Website with a demo](https://iladin.github.io/galaxy-unwritten-ai-pilot/)**

An AI companion that leads your ships when you tell it to in plain words. It runs only on the processor, works offline and
leaves the graphics memory to the game.

![RED on the game's AI companions page](docs/in-game.png)

## Install

You need Windows, the Steam version of the game (made with 1.0.8) and [Python 3.9 or newer](https://www.python.org/downloads/).

1. In PowerShell: `winget install ggml.llamacpp`, then close the window. If you have Unsloth Studio, RED finds its copy instead.
2. [Download RED](https://github.com/iladin/galaxy-unwritten-ai-pilot/archive/refs/heads/main.zip) and unzip it.
3. Download [Qwen3.5-2B-Q4_K_M.gguf](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf) (1.3 GB)
   into the `models` folder.

## Fly with it

1. Load your game, press P, open **AI companions**, type `RED` as the name and press **Take on board**.
2. Tick the ships it may lead and press **Entrust to RED**. It can never fly your own ship.
3. If it may pay for repairs and missiles, drag **What they may spend** up from zero.
4. Double-click `start-pilot.bat` and leave its window open. Closing the window, or Ctrl+C, stops it cleanly.
5. Talk to it on the AI companions page, or in flight with the game's talk key (`.`, `/` or mouse button 4).

Examples: "form up with me", "Lancer, cover me and Kestrel dock at the outpost", "kill the Reaper", "how are the ships doing?"

Another name: `start-pilot.bat --name BLUE`. The telemetry tool needs a companion of its own.

## What does the thinking

- **Plain code** (`pilot.py`), every two seconds: a ship retreats when it is taking too much fire and comes back when it is safe;
  idle or following ships cover you when you are shot at. A ship you told to hold stays put. The limits are at the top of the file.
- **The model** (`brain.py`) only picks which of 14 orders you mean, or answers a question.
- **Plain code** (`orders.py`) works out which ship, which enemy and which station. An attack only ever goes to a hostile ship.

## Swap the model

`start-pilot.bat --model models\Another.gguf` takes any chat model in GGUF form. Compare models with:

    python bench.py "models\*.gguf" --show

Results on a Ryzen 9 9900X, 6 threads, with the kit's test game open, on 40 phrases never used for tuning:

| Model | Right | Usual time | 
|---|---|---|
| Qwen3.5 2B Q4_K_M (default) | 36 of 40 | 0.19 s |
| LFM2.5 2.6B Q4_K_M | 35 of 40 | 1.86 s |
| Qwen3 0.6B Q8_0 | 30 of 40 | 0.13 s |
| LFM2.5 1.2B Q4_K_M | 24 of 40 | 0.82 s |

Improve it without training: add sentences it gets wrong to `SHOTS` in `brain.py`. Then the bench phrases need fresh ones too.

## Recordings

Everything you say, what the model made of it, each order and the game's reply go to `recordings\*.jsonl` on this PC only.
The model's mistakes, corrected, are the training data for a smaller or better model later.

## Not tested yet

Voice, the effect on frame rate, and llama.cpp from winget (tested with Unsloth's build). If the game stutters, use `--threads 3`.

## For developers

No packages to install. `python test_pilot.py` checks the reflexes without the game. `test-rig\PilotRig` is the mod used for test
fights with `gu_modder play`. The website is in `docs/`; its answers in `docs/lines.js` were recorded from the default model.

A fan project, not affiliated with the makers of Galaxy Unwritten.

## Releasing

Describe the new version at the top of [CHANGELOG.md](CHANGELOG.md), raise the number in `VERSION` and push to `main`.
[The release workflow](.github/workflows/release.yml) then adds the tag, the notes and the ZIP. A push without a new number releases nothing.

## License

[MIT](LICENSE). Galaxy Unwritten, llama.cpp and the AI models belong to their makers and have their own terms.
