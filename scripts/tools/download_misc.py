import os
import sys
import subprocess
import zipfile
import tarfile
import pyopenjtalk

def download_file(url, filename):
    print(f"Downloading {url} to {filename}...")
    result = subprocess.run(["curl", "-L", "-C", "-", "-o", filename, url])
    if result.returncode != 0:
        print(f"Download failed for {filename}")
        return False
    print("Download complete.")
    return True

def extract_zip(filename, extract_to):
    print(f"Extracting {filename} to {extract_to}...")
    try:
        with zipfile.ZipFile(filename, 'r') as zip_ref:
            zip_ref.extractall(extract_to)
        print("Extraction complete.")
        return True
    except Exception as e:
        print(f"Extraction failed: {e}")
        return False

def extract_tar(filename, extract_to):
    print(f"Extracting {filename} to {extract_to}...")
    try:
        with tarfile.open(filename, 'r:gz') as tar_ref:
            tar_ref.extractall(extract_to)
        print("Extraction complete.")
        return True
    except Exception as e:
        print(f"Extraction failed: {e}")
        return False

base_url = "https://www.modelscope.cn/models/XXXXRT/GPT-SoVITS-Pretrained/resolve/master"
repo_root = "third_party/gpt_sovits_repo"

# 1. G2PWModel
if not os.path.exists(f"{repo_root}/GPT_SoVITS/text/G2PWModel"):
    if download_file(f"{base_url}/G2PWModel.zip", "G2PWModel.zip"):
        extract_zip("G2PWModel.zip", f"{repo_root}/GPT_SoVITS/text")
        os.remove("G2PWModel.zip")
else:
    print("G2PWModel already exists.")

# 2. NLTK Data
# Target: sys.prefix/nltk_data
nltk_root = os.path.join(sys.prefix, "nltk_data")
if not os.path.exists(nltk_root):
    if download_file(f"{base_url}/nltk_data.zip", "nltk_data.zip"):
        extract_zip("nltk_data.zip", sys.prefix)
        os.remove("nltk_data.zip")
else:
    print("NLTK data already exists.")

# 3. Open JTalk Dict
pyopenjtalk_dir = os.path.dirname(pyopenjtalk.__file__)
if not os.path.exists(os.path.join(pyopenjtalk_dir, "open_jtalk_dic_utf_8-1.11")):
    if download_file(f"{base_url}/open_jtalk_dic_utf_8-1.11.tar.gz", "open_jtalk.tar.gz"):
        extract_tar("open_jtalk.tar.gz", pyopenjtalk_dir)
        os.remove("open_jtalk.tar.gz")
else:
    print("Open JTalk dict already exists.")

print("Misc resources setup complete.")
