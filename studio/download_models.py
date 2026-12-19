"""Fetch pinned weights into ./models, verifying lengths and SHA-256 before use."""
import hashlib
import os
from pathlib import Path
from urllib.request import urlopen

MODELS = Path(os.environ.get("STUDIO_MODELS", Path(__file__).parent / "models"))
QWEN = "https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/23749fefcc72300e3a2ad315e1317431b06b590a/"
BGE = "https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781/"
FILES = {
    "tokenizer.json": (BGE+"tokenizer.json", 439125, "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26"),
    "bge.onnx": (BGE+"onnx/model_quantized.onnx", 24010842, "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc"),
    "qwen.gguf": (QWEN+"Qwen3-0.6B-Q8_0.gguf", 639446688, "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"),
}


def matches(file, size, digest):
    if not file.is_file() or file.stat().st_size != size:
        return False
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def main():
    MODELS.mkdir(parents=True, exist_ok=True)
    for name, (url, size, digest) in FILES.items():
        file = MODELS / name
        if not matches(file, size, digest):
            tmp = file.with_suffix(".part")
            print(f"Downloading {name} ({size / 1e6:.1f} MB)…", flush=True)
            with urlopen(url, timeout=120) as response, tmp.open("wb") as out:
                while chunk := response.read(1024 * 1024):
                    out.write(chunk)
                    if out.tell() > size:
                        raise ValueError(f"Unexpected length for {name}")
            if not matches(tmp, size, digest):
                raise ValueError(f"Checksum mismatch for {name}")
            tmp.replace(file)
        print(f"Verified {name}")


if __name__ == "__main__":
    main()
