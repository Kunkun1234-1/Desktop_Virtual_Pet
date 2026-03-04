from modelscope.hub.snapshot_download import snapshot_download
import os
import shutil

repo_id = "XXXXRT/GPT-SoVITS-Pretrained"
local_dir = "third_party/gpt_sovits_repo/GPT_SoVITS/pretrained_models"

print(f"Downloading models from {repo_id}...")

# Download specific files if possible, or snapshot with ignore patterns
# modelscope snapshot_download supports allow_patterns/ignore_patterns

try:
    # Download chinese-hubert-base
    print("Downloading chinese-hubert-base...")
    snapshot_download(repo_id, 
                      cache_dir="temp_model_cache", 
                      allow_patterns=['chinese-hubert-base/*'])
    
    # Download chinese-roberta-wwm-ext-large
    print("Downloading chinese-roberta-wwm-ext-large...")
    snapshot_download(repo_id, 
                      cache_dir="temp_model_cache", 
                      allow_patterns=['chinese-roberta-wwm-ext-large/*'])

    # Download s1 and s2 base models
    print("Downloading s1 and s2 base models...")
    snapshot_download(repo_id, 
                      cache_dir="temp_model_cache", 
                      allow_patterns=['s1bert25hz-2kh-longer-epoch=68e-step=50232.ckpt', 's2G488k.pth'])

    # Move files to correct location
    # The cache dir structure is temp_model_cache/XXXXRT/GPT-SoVITS-Pretrained/...
    source_root = os.path.join("temp_model_cache", "XXXXRT", "GPT-SoVITS-Pretrained")
    
    for item in os.listdir(source_root):
        s = os.path.join(source_root, item)
        d = os.path.join(local_dir, item)
        if os.path.exists(d):
            if os.path.isdir(d):
                shutil.rmtree(d)
            else:
                os.remove(d)
        
        print(f"Moving {item} to {local_dir}")
        shutil.move(s, d)

    print("Model download complete.")

except Exception as e:
    print(f"Error downloading models: {e}")
