"""Download ONLY compact INT8 quantized ONNX model files (minimal disk & RAM).

Models (explicitly owner-approved):
  - Xenova/bge-small-en-v1.5  (MIT License, ~33 MB INT8 ONNX, 384-dim embeddings)
  - Xenova/nli-deberta-v3-small (Apache-2.0, ~140-175 MB INT8 ONNX, 3-class NLI)
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from huggingface_hub import hf_hub_download, list_repo_files

MODELS_DIR = Path("data/models")

TARGETS = [
    {
        "repo_id": "Xenova/bge-small-en-v1.5",
        "dest": MODELS_DIR / "bge-small-en-v1.5-int8",
        "license": "MIT",
    },
    {
        "repo_id": "Xenova/nli-deberta-v3-small",
        "dest": MODELS_DIR / "nli-deberta-v3-small-int8",
        "license": "Apache-2.0",
    },
]


def _pick_quantized_onnx(files: list[str]) -> str:
    for cand in (
        "onnx/model_quantized.onnx",
        "onnx/model_int8.onnx",
        "onnx/model_q8.onnx",
        "model_quantized.onnx",
        "model_int8.onnx",
        "onnx/model.onnx",
    ):
        if cand in files:
            return cand
    raise FileNotFoundError(f"No quantized ONNX file found in repo. Sample files: {files[:20]}")


def download_all() -> dict:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    summary = {}
    for t in TARGETS:
        repo = t["repo_id"]
        dest: Path = t["dest"]
        dest.mkdir(parents=True, exist_ok=True)
        files = list_repo_files(repo)
        onnx_rel = _pick_quantized_onnx(files)
        wanted = [onnx_rel, "tokenizer.json", "config.json"]
        downloaded = {}
        for rel in wanted:
            if rel not in files:
                continue
            cached = Path(hf_hub_download(repo_id=repo, filename=rel))
            out_file = dest / Path(rel).name
            shutil.copy2(cached, out_file)
            downloaded[out_file.name] = round(out_file.stat().st_size / (1024 * 1024), 2)
        summary[repo] = {
            "license": t["license"],
            "dest": str(dest),
            "onnx_source": onnx_rel,
            "files_mb": downloaded,
            "total_mb": round(sum(downloaded.values()), 2),
        }
        print(f"[OK] {repo} -> {dest} | total={summary[repo]['total_mb']} MB | files={downloaded}", flush=True)
    return summary


if __name__ == "__main__":
    print(json.dumps(download_all(), indent=2))
