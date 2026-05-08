from pathlib import Path
import importlib.util

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
SOURCE_SCRIPT = BASE_DIR / "knowledge_file_generate_md_v2.0.py"

# Adjust these three values for a different manual.
JSON_FILE = BASE_DIR / "json_files" / "提取自J7保用服务手册-发布日期2025年7月21日修正版2025年12月3日_chunks_new.json"
OUTPUT_EXCEL = BASE_DIR / "temp_excel_files" / "J7新说明书_保用_问答对.xlsx"
FILE_SOURCE = "J7保用服务手册"
LABEL = "保用"
MAX_CHUNKS = 5

REQUIRED_COLUMNS = [
    "chunk_id",
    "header",
    "content",
    "标准问题",
    "发散问题",
    "客服答案",
    "图片",
    "文件来源",
    "label",
]


def load_module(script_path: Path):
    spec = importlib.util.spec_from_file_location("knowledge_file_generate_md_v2_0", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载脚本: {script_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def normalize_output_excel(output_excel: Path, file_source: str, label: str):
    df = pd.read_excel(output_excel)

    if "文件来源" not in df.columns:
        df["文件来源"] = file_source
    else:
        df["文件来源"] = df["文件来源"].fillna("").replace("", file_source)

    if "label" not in df.columns:
        df["label"] = label
    else:
        df["label"] = df["label"].fillna("").replace("", label)

    for column in REQUIRED_COLUMNS:
        if column not in df.columns:
            df[column] = ""

    df = df[REQUIRED_COLUMNS]
    df.to_excel(output_excel, index=False, engine="openpyxl")


def main():
    if not JSON_FILE.exists():
        raise FileNotFoundError(f"未找到输入 JSON: {JSON_FILE}")

    OUTPUT_EXCEL.parent.mkdir(parents=True, exist_ok=True)

    module = load_module(SOURCE_SCRIPT)
    print(f"输入 JSON: {JSON_FILE}")
    print(f"输出 Excel: {OUTPUT_EXCEL}")
    print(f"测试分块数: {MAX_CHUNKS}")

    module.process_with_content_limit(
        str(JSON_FILE),
        str(OUTPUT_EXCEL),
        "17fd554e",
        "f6e09b7ea35d556c60c16bc8b06822ae",
        "YzQwOWQ4M2U3NzM2ODYzYzE3ODI0M2M0",
        max_chunks=MAX_CHUNKS,
    )

    normalize_output_excel(OUTPUT_EXCEL, FILE_SOURCE, LABEL)
    print(f"已补齐列: 文件来源={FILE_SOURCE}, label={LABEL}")


if __name__ == "__main__":
    main()
