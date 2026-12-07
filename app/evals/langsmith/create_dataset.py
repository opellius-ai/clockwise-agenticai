# create_dataset.py
# Uploads locally generated golden datasets to LangSmith.
# The dataset name in LangSmith is prefixed with the RAG mode so each mode
# has its own dataset: simple-<base>, hyde-<base>, multi_query-<base>.
#
# Usage:
#   python -m app.evals.langsmith.create_dataset           # all 3 modes
#   python -m app.evals.langsmith.create_dataset --modes simple hyde
#   python -m app.evals.langsmith.create_dataset --modes multi_query
#
# Run after generate_golden_dataset.py has produced the .md files.

from __future__ import annotations

import argparse
import ast
import os
from pathlib import Path

from dotenv import load_dotenv
from langsmith import Client

load_dotenv()

_BASE_DATASET_NAME   = os.getenv("LANGSMITH_DATASET_NAME", "clockwise-golden-dataset")
_GOLDEN_DATASET_BASE = os.getenv("EVAL_GOLDEN_DATASET_PATH", "data/input/clockwise_golden_dataset.md")

ALL_RAG_MODES = ["simple", "hyde", "multi_query"]


def _mode_dataset_path(base: str, mode: str) -> str:
    """Mirror the path convention used by the generator."""
    p = Path(base)
    return str(p.with_stem(f"{p.stem}_{mode}"))


def _dataset_name(mode: str) -> str:
    return f"{mode}-{_BASE_DATASET_NAME}"


def _load_examples(path: str) -> list[dict]:
    text = open(path, encoding="utf-8").read()
    records = ast.literal_eval(text)
    return [
        {
            "inputs":   r["inputs"],
            "outputs":  r["outputs"],
            "metadata": r.get("metadata", {}),
        }
        for r in records
    ]


def create_dataset(mode: str) -> None:
    local_path   = _mode_dataset_path(_GOLDEN_DATASET_BASE, mode)
    dataset_name = _dataset_name(mode)

    if not Path(local_path).exists():
        print(f"[{mode}] Local file not found: {local_path} — skipping.")
        print(f"         Run generate_golden_dataset.py --modes {mode} first.")
        return

    examples = _load_examples(local_path)
    print(f"[{mode}] Loaded {len(examples)} examples from {local_path}")

    client = Client()

    if client.has_dataset(dataset_name=dataset_name):
        print(f"[{mode}] Dataset already exists in LangSmith: {dataset_name}")
        return

    dataset = client.create_dataset(dataset_name=dataset_name)
    client.create_examples(dataset_id=dataset.id, examples=examples)
    print(f"[{mode}] Created dataset in LangSmith: {dataset_name}  ({len(examples)} examples)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Upload golden datasets to LangSmith for one or more RAG modes."
    )
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=ALL_RAG_MODES,
        default=ALL_RAG_MODES,
        help="RAG modes to upload (default: all three).",
    )
    args = parser.parse_args()

    print(f"Base dataset name: {_BASE_DATASET_NAME}")
    print(f"Modes: {args.modes}\n")

    for mode in args.modes:
        create_dataset(mode)
