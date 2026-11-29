"""准备本地识别模型。

SenseVoiceSmall 约 900MB，从 ModelScope 下载（GitHub / HuggingFace 在部分网络下不可达）。
必须落在纯 ASCII 路径：Windows 上 sentencepiece 读不了中文路径。

    python tools/setup_models.py
"""

import os
import shutil
import sys

TARGET = os.path.join(os.path.expanduser("~"), "yishi-models", "sensevoice")
CACHE = os.path.join(os.path.expanduser("~"), "yishi-models", "cache")
REPO = "iic/SenseVoiceSmall"
NEED = ["model.pt", "config.yaml", "tokens.json", "am.mvn",
        "chn_jpn_yue_eng_ko_spectok.bpe.model"]


def main():
    if all(os.path.exists(os.path.join(TARGET, f)) for f in NEED):
        print("模型已就绪:", TARGET)
        return
    try:
        from modelscope import snapshot_download
    except Exception:
        print("缺 modelscope，先跑： pip install -i https://pypi.tuna.tsinghua.edu.cn/simple modelscope funasr")
        sys.exit(1)

    os.makedirs(TARGET, exist_ok=True)
    print("下载", REPO, "->", CACHE, "（约 900MB）")
    d = snapshot_download(REPO, cache_dir=CACHE)
    print("snapshot:", d)
    for f in NEED:
        src = os.path.join(d, f)
        if not os.path.exists(src):
            raise SystemExit(f"缺文件: {src}")
        shutil.copy2(src, os.path.join(TARGET, f))
    print("就绪:", TARGET)
    print("如果路径不同，启动前设置环境变量 YISHI_ASR_MODEL")


if __name__ == "__main__":
    main()
