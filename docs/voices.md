# Experimental Vietnamese speech

The [VieNeu 3.9.0 SDK](https://pypi.org/project/vieneu/3.9.0/) documents ONNX CPU inference and automatic CUDA inference. The [v3 Turbo model card](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo) lists 23 presets and Apache 2.0 licensing. The SDK lists an Apache license. Review the [weights and NOTICE](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo/tree/main) before redistribution.

## Prepare while connected

In the app's Python 3.11 environment, from the repository root, run

```sh
python -m pip install vieneu==3.9.0
DUB_DEVICE=cpu python -m backend.adapters.vieneu
```

For optional CUDA support follow the SDK's GPU instructions and also warm the GPU cache.

```sh
python -m pip install torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128
python -m pip install transformers==4.57.6
python -m backend.adapters.vieneu
```

Preparation synthesizes a short phrase, records the cached Hugging Face main revision and saves installed preset IDs in ~/.cache/auto-dub/voices.json. Set DUB_VOICES to override that file for both setup and runtime. Keep the same Hugging Face cache and repeat preparation after changing weights. Restart the app after preparation.

## Verify with networking disconnected

```sh
DUB_DEVICE=cpu python tests/voice_check.py
python tests/voice_check.py
```

The check validates WAV frames and prints duration and a path. Listen for “Chuyến phà cuối cùng sắp rời bến.” Check pronunciation, missing syllables and clipping. The second command requests automatic selection with a provisional 4000 MiB free CUDA memory threshold. Confirm actual GPU use and peak memory with nvidia-smi during a longer render. After two CUDA memory errors restart the service with DUB_DEVICE=cpu.

Runtime sets Hugging Face and Transformers offline flags. These flags do not isolate the process from the network. SDK compatibility, cache layout, disconnected operation, listening quality and RTX 3070 performance still require real hardware and weights. Only mock checks have run so far.
