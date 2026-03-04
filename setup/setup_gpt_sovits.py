import os
import sys
import zipfile
import tarfile
import subprocess

def download_file(url, filename):
    print(f"Downloading {url} to {filename} using curl...")
    # Use curl with resume (-C -) and follow redirects (-L)
    # -C - automatically resumes from where it left off
    result = subprocess.run(["curl", "-L", "-C", "-", "-o", filename, url])
    if result.returncode != 0:
        print(f"Download failed for {filename}")
        sys.exit(1)
    print("Download complete.")

def extract_zip(filename, extract_to):
    print(f"Extracting {filename} to {extract_to}...")
    with zipfile.ZipFile(filename, 'r') as zip_ref:
        zip_ref.extractall(extract_to)
    print("Extraction complete.")

def extract_tar(filename, extract_to):
    print(f"Extracting {filename} to {extract_to}...")
    with tarfile.open(filename, 'r:gz') as tar_ref:
        tar_ref.extractall(extract_to)
    print("Extraction complete.")

base_url = "https://www.modelscope.cn/models/XXXXRT/GPT-SoVITS-Pretrained/resolve/master"
repo_root = "third_party/gpt_sovits_repo"

# 1. Pretrained Models
# URL: .../pretrained_models.zip
# Target: gpt_sovits_repo/GPT_SoVITS/
# Zip contains: pretrained_models/s1... s2...
s1_path = f"{repo_root}/GPT_SoVITS/pretrained_models/s1bert25hz-2kh-longer-epoch=68e-step=50232.ckpt"
if not os.path.exists(s1_path):
    download_file(f"{base_url}/pretrained_models.zip", "pretrained_models.zip")
    extract_zip("pretrained_models.zip", f"{repo_root}/GPT_SoVITS")
    os.remove("pretrained_models.zip")
else:
    print("Pretrained models already exist.")

# 2. G2PWModel
# URL: .../G2PWModel.zip
# Target: gpt_sovits_repo/GPT_SoVITS/text/
if not os.path.exists(f"{repo_root}/GPT_SoVITS/text/G2PWModel"):
    download_file(f"{base_url}/G2PWModel.zip", "G2PWModel.zip")
    extract_zip("G2PWModel.zip", f"{repo_root}/GPT_SoVITS/text")
    os.remove("G2PWModel.zip")
else:
    print("G2PWModel already exists.")

# 3. NLTK Data
# URL: .../nltk_data.zip
# Target: sys.prefix
if not os.path.exists(os.path.join(sys.prefix, "nltk_data")):
    download_file(f"{base_url}/nltk_data.zip", "nltk_data.zip")
    extract_zip("nltk_data.zip", sys.prefix)
    os.remove("nltk_data.zip")
else:
    print("NLTK data already exists.")

# 4. Open JTalk Dict
# URL: .../open_jtalk_dic_utf_8-1.11.tar.gz
# Target: pyopenjtalk.__file__ dir
pyopenjtalk_dir = os.path.dirname(pyopenjtalk.__file__)
if not os.path.exists(os.path.join(pyopenjtalk_dir, "open_jtalk_dic_utf_8-1.11")):
    download_file(f"{base_url}/open_jtalk_dic_utf_8-1.11.tar.gz", "open_jtalk.tar.gz")
    extract_tar("open_jtalk.tar.gz", pyopenjtalk_dir)
    os.remove("open_jtalk.tar.gz")
else:
    print("Open JTalk dict already exists.")

print("All resources setup complete.")
