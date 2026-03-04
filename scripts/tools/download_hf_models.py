from huggingface_hub import snapshot_download, hf_hub_download
import os
import shutil

repo_id = "lj1995/GPT-SoVITS"
local_dir = "third_party/gpt_sovits_repo/GPT_SoVITS/pretrained_models"

print(f"Downloading models from {repo_id} to {local_dir}...")

# Patterns to download
patterns = [
    "chinese-hubert-base/*",
    "chinese-roberta-wwm-ext-large/*",
    "s1bert25hz-2kh-longer-epoch=68e-step=50232.ckpt",
    "s2G488k.pth"
]

try:
    path = snapshot_download(repo_id, 
                             local_dir=local_dir, 
                             local_dir_use_symlinks=False, # Copy files, don't use symlinks if possible (easier for portable)
                             allow_patterns=patterns)
    print(f"Models downloaded to {path}")
except Exception as e:
    print(f"Error downloading models: {e}")
