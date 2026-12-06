# SGLang Setup Notes

Commands used to install `uv`, create a Python 3.12 environment, install SGLang, check GPU visibility, and install the CUDA toolkit on the Linux GPU node.

## Install `uv`

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

## Create the Python environment and install SGLang

```bash
uv venv --python 3.12 venv-sglang
source venv-sglang/bin/activate

uv pip install --prerelease=allow \
  --index-strategy unsafe-best-match \
  --extra-index-url https://docs.sglang.ai/whl/cu130/ \
  --upgrade sglang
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
