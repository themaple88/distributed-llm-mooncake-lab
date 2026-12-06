# SGLang Setup Notes

Commands used to install `uv`, create a Python 3.12 environment, install SGLang, check GPU visibility, and install the CUDA toolkit on the Linux GPU node.

## Install `uv`

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

## Create the Python environment and install SGLang

On `gpu-node`, use the same Linux account for installation, launch, and shutdown. All four launchers and the shutdown helper use the virtual environment under that account's home directory.

```bash
uv venv --python 3.12 "$HOME/venv-sglang"
source "$HOME/venv-sglang/bin/activate"

uv pip install --prerelease=allow \
  --index-strategy unsafe-best-match \
  --extra-index-url https://docs.sglang.ai/whl/cu130/ \
  --upgrade sglang
```

## Prepare the model on the GPU node

The launchers and the LooGLE tokenizer load the Hugging Face checkpoint for `openai/gpt-oss-20b` from the same directory. The lab default is `/mnt/nvme1/models/hf-models/openai/gpt-oss-20b`. Use a mounted filesystem with room for the weights and write access for your lab account. To use another location, export `SGLANG_MODEL_DIR` with an absolute path in each shell used for setup, launching, or workload preparation. [Model files](https://huggingface.co/openai/gpt-oss-20b/tree/main)

With the SGLang environment active, download the checkpoint once. If you already have a complete local copy, set `SGLANG_MODEL_DIR` to that directory and run the checks below.

```bash
export SGLANG_MODEL_DIR="${SGLANG_MODEL_DIR:-/mnt/nvme1/models/hf-models/openai/gpt-oss-20b}"
python - <<'PY'
import os
from huggingface_hub import snapshot_download

snapshot_download("openai/gpt-oss-20b", local_dir=os.environ["SGLANG_MODEL_DIR"],
                  ignore_patterns=["metal/*", "original/*"])
PY
```

Check that the tokenizer loads locally and every weight shard named in the index is present before starting SGLang.

```bash
python - <<'PY'
import json
import os
from pathlib import Path
from transformers import AutoTokenizer

model = Path(os.environ["SGLANG_MODEL_DIR"])
index = json.loads((model / "model.safetensors.index.json").read_text())
missing = [name for name in set(index["weight_map"].values()) if not (model / name).is_file()]
if missing:
    raise SystemExit(f"Missing weight shards: {', '.join(sorted(missing))}")
AutoTokenizer.from_pretrained(model, local_files_only=True)
print(f"Verified tokenizer and weight shard files in {model}")
PY
```

## Check PyTorch CUDA and GPU visibility

```bash
python -c 'import torch; print("PyTorch CUDA:", torch.version.cuda); print("GPUs:", [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())])'
```

## Install and verify the CUDA toolkit

```bash
wget https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2604/x86_64/cuda-keyring_1.1-1_all.deb
sudo dpkg -i cuda-keyring_1.1-1_all.deb
sudo apt update
apt-cache policy cuda-toolkit-13-3
sudo apt install cuda-toolkit-13-3

export CUDA_HOME=/usr/local/cuda-13.3
export PATH="$CUDA_HOME/bin:$PATH"
hash -r

which nvcc
nvcc --version
```

## Install the OpenSSL development package

```bash
sudo apt-get install libssl-dev
```
