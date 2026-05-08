from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from langchain_text_splitters import MarkdownHeaderTextSplitter
import re
import json
from pathlib import Path
import pandas as pd
from io import StringIO
import numpy as np


# 定义分块数据结构
class MarkdownChunk(BaseModel):
    """Markdown 文档分块数据模型"""
    header: str = Field(description="一级标题")
    content: str = Field(description="分块文本内容")
    # content_type: str = Field(description="内容类型：text/image/table/html_table等")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    chunk_id: Optional[str] = Field(default=None, description="分块ID")
    detailed_content: Optional[Dict[str, List[Dict]]] = Field(default=None, description="详细内容提取")


# 内容类型检测函数
def detect_content_type(text: str) -> str:
    """检测内容类型"""
    text = text.strip()

    # 检查是否只包含 header1
    lines = [line.strip() for line in text.split('\n') if line.strip()]

    # 如果只有一行且是 header1，或者所有非空行都是 header1
    if (len(lines) == 1 and re.match(r'^#\s+.*$', lines[0])) or \
            (len(lines) > 0 and all(re.match(r'^#\s+.*$', line) for line in lines)):
        return "empty"

    content_types = []

    if not text:
        return "empty"

    # 优先检测表格（放在文本检测之前）
    # 检测表格
    if re.search(r'\|.*\|', text) and re.search(r'\|[-:\s|]+\|', text):
        content_types.append("table")

    # 检测 html表格
    if re.search(r'<table.*?>.*?</table>', text, re.DOTALL):
        content_types.append("html_table")

    # 检测图片
    if re.search(r'!\[.*?\]\(.*?\)', text):
        content_types.append("image")

    # 只有当没有检测到表格、HTML表格或图片时，才添加text类型
    if not content_types:
        content_types.append("text")

    # 判断最终类型
    if not content_types:
        return "empty"
    else:
        return ','.join(content_types)


# 主要处理函数
def split_markdown_by_header1(markdown_content: str) -> List[MarkdownChunk]:
    """
    根据一级标题（#）分割 Markdown 文档
    """
    # 定义标题分割规则 - 只按一级标题分割
    headers_to_split_on = [
        ("#", "Header 1"),
    ]

    # 创建分割器
    markdown_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=headers_to_split_on,
        strip_headers=True  # 不保留标题文本
    )

    try:
        # 执行分割
        chunks = markdown_splitter.split_text(markdown_content)
    except Exception as e:
        print(f"分割时出错: {e}")
        return []

    # 转换为我们的数据结构
    result_chunks = []

    for i, chunk in enumerate(chunks):
        # 获取标题信息
        chunk_headers = chunk.metadata
        header_text = chunk_headers.get("Header 1", "").strip()

        # 清理标题中的 # 符号
        if header_text.startswith('#'):
            header_text = re.sub(r'^#+\s*', '', header_text)

        content = chunk.page_content.strip()

        if content or header_text:  # 处理有内容或标题的分块
            # 如果没有标题，生成一个默认标题
            if not header_text:
                header_text = f"未命名章节_{i + 1}"

            # 先创建临时对象来提取详细内容
            temp_chunk = MarkdownChunk(
                header=header_text,
                content=content,
                # content_type=detect_content_type(content),
                chunk_id=f"temp_{i:03d}"
            )

            # 提取详细内容
            detailed_content = extract_detailed_content(temp_chunk)

            # 创建完整的分块对象
            markdown_chunk = MarkdownChunk(
                header=header_text,
                content=content,
                # content_type=detect_content_type(content),
                chunk_id=f"header1_chunk_{i:03d}",
                detailed_content=detailed_content
            )

            result_chunks.append(markdown_chunk)

    return result_chunks


def convert_to_serializable(obj):
    """将对象转换为JSON可序列化的类型"""
    try:
        # 首先尝试直接序列化
        json.dumps(obj)
        return obj
    except (TypeError, ValueError):
        pass

    # 处理基本类型
    if obj is None:
        return None
    elif isinstance(obj, (int, float, str, bool)):
        return obj
    elif isinstance(obj, (np.integer, np.int8, np.int16, np.int32, np.int64)):
        return int(obj)
    elif isinstance(obj, (np.floating, np.float16, np.float32, np.float64)):
        return float(obj)
    elif isinstance(obj, np.bool_):
        return bool(obj)
    elif hasattr(obj, 'item'):  # 其他numpy类型
        try:
            return obj.item()
        except:
            return str(obj)
    elif isinstance(obj, (list, tuple)):
        return [convert_to_serializable(item) for item in obj]
    elif isinstance(obj, dict):
        # 确保字典的键都是字符串
        return {str(key): convert_to_serializable(value) for key, value in obj.items()}
    elif hasattr(obj, '__dict__'):  # 处理对象
        return convert_to_serializable(obj.__dict__)
    else:
        try:
            # 尝试安全地检查NaN
            if hasattr(obj, 'dtype') and hasattr(obj, 'shape'):
                # 这是numpy数组，转换为列表
                return obj.tolist() if obj.size == 1 else [convert_to_serializable(x) for x in obj]
            elif pd.isna(obj) if hasattr(pd, 'isna') and callable(pd.isna) else False:
                return None
            else:
                return str(obj)
        except:
            return str(obj)


# 修改 extract_detailed_content 函数中的HTML表格处理部分
def extract_detailed_content(chunk: MarkdownChunk) -> Dict[str, List[Dict]]:
    """
    从分块中提取详细的多类型内容
    """
    content = chunk.content
    result = {
        "texts": [],
        "images": [],
        "tables": [],
        "html_tables": [],
        "headings": [],
        "content_types":[]
    }

    # 先提取表格行，用于后续过滤图片
    lines = content.split('\n')
    table_lines = []

    for line in lines:
        if '|' in line and any(char in line for char in ['-', ':', '|']):
            table_lines.append(line.strip())

    # 提取HTML表格内容，用于后续过滤图片
    html_table_pattern = r'(<table.*?>.*?</table>)'
    html_table_matches = re.findall(html_table_pattern, content, re.DOTALL | re.IGNORECASE)
    html_table_contents = []

    for html_table in html_table_matches:
        html_table_contents.append(html_table)
        # 也提取HTML表格中的文本内容用于图片过滤
        try:
            # 移除HTML标签，只保留文本内容
            clean_html = re.sub(r'<[^>]+>', '', html_table)
            html_table_contents.append(clean_html)
        except Exception as e:
            print(f"处理HTML表格文本时出错: {e}")

    # 提取图片，但过滤掉在表格中的图片
    images = re.findall(r'!\[(.*?)\]\((.*?)\)', content)

    for alt, image_url in images:
        # 检查这个图片URL是否出现在Markdown表格行中
        image_in_markdown_table = any(image_url in table_line for table_line in table_lines)

        # 检查这个图片URL是否出现在HTML表格中
        image_in_html_table = any(image_url in html_content for html_content in html_table_contents)

        # 如果图片既不在Markdown表格中，也不在HTML表格中，才添加到images结果中
        if not image_in_markdown_table and not image_in_html_table:
            result["images"].append({
                "alt_text": alt,
                "image_url": image_url
            })

    # 提取表格
    table_pattern = r'((?:\|.*\|[\r\n]*)+)'
    table_matches = re.findall(table_pattern, content)

    for table_match in table_matches:
        lines = [line.strip() for line in table_match.split('\n') if line.strip() and '|' in line]
        if len(lines) >= 2:
            # 检查是否有分隔线（包含 - 字符的行）
            has_separator = any('-' in line for line in lines[1:])

            if has_separator:
                # 有分隔线的情况：第一行是表头，第二行是分隔线，后面是数据行
                header = lines[0]
                separator = lines[1]
                rows = lines[2:]

                # 检查第一列是否为'序号'
                header_parts = [part.strip() for part in header.split('|') if part.strip()]
                if header_parts and header_parts[0] == '序号':
                    # 移除表头的'序号'列
                    new_header_parts = header_parts[1:]
                    header = '| ' + ' | '.join(new_header_parts) + ' |'

                    # 调整分隔线（移除第一列）
                    separator_parts = [part.strip() for part in separator.split('|') if part.strip()]
                    if separator_parts:
                        new_separator_parts = separator_parts[1:]
                        separator = '| ' + ' | '.join(new_separator_parts) + ' |'

                    # 调整数据行（移除第一列）
                    new_rows = []
                    for row in rows:
                        row_parts = [part.strip() for part in row.split('|') if part.strip()]
                        if row_parts and row_parts[0].isdigit():  # 假设序号列是数字
                            new_row_parts = row_parts[1:]
                            new_rows.append('| ' + ' | '.join(new_row_parts) + ' |')
                        else:
                            new_rows.append(row)
                    rows = new_rows


                result["tables"].append({
                    "header": header,
                    "separator": separator,
                    "rows": rows
                })
            else:
                # 没有分隔线的情况：所有行都是数据行
                # 检查第一行是否包含'序号'
                first_row_parts = [part.strip() for part in lines[0].split('|') if part.strip()]
                if first_row_parts and first_row_parts[0] == '序号':
                    # 移除所有行的第一列
                    new_lines = []
                    for line in lines:
                        row_parts = [part.strip() for part in line.split('|') if part.strip()]
                        if row_parts:
                            new_row_parts = row_parts[1:]
                            new_lines.append('| ' + ' | '.join(new_row_parts) + ' |')
                        else:
                            new_lines.append(line)
                    lines = new_lines

                result["tables"].append({
                    "header": "",
                    "separator": "",
                    "rows": lines
                })

    # 提取 html表格
    html_table_pattern = r'(<table.*?>.*?</table>)'
    html_table_matches = re.findall(html_table_pattern, content, re.DOTALL | re.IGNORECASE)
    for i, html_table in enumerate(html_table_matches):
        try:
            # 使用pandas解析HTML表格
            dfs = pd.read_html(StringIO(html_table))
            if dfs:
                df = dfs[0]
                # 将第一行设置为列名
                new_columns = df.iloc[0].tolist()

                # 处理重复列名
                seen = {}
                unique_columns = []
                for col in new_columns:
                    if col in seen:
                        seen[col] += 1
                        unique_columns.append(f"{col}_{seen[col]}")
                    else:
                        seen[col] = 1
                        unique_columns.append(col)

                df.columns = unique_columns
                # 删除第一行（原来的列名行）
                df = df[1:].reset_index(drop=True)

                # 检查第一列是否为'序号'，如果是则删除
                if len(df.columns) > 0 and df.columns[0] == '序号':
                    df = df.iloc[:, 1:]

                if len(df.columns) > 0 and df.columns[0] == '总成 大类':
                    df.iloc[:, 1] = df.iloc[:, 0] + df.iloc[:, 1]
                    df = df.iloc[:, 1:]

                # 确保DataFrame中的所有数据都是可序列化的
                for col in df.columns:
                    df[col] = df[col].apply(convert_to_serializable)

                # 转换为字典并确保所有值都可序列化
                data_records = []
                for record in df.to_dict('records'):
                    serializable_record = {}
                    for key, value in record.items():
                        serializable_record[key] = convert_to_serializable(value)
                    data_records.append(serializable_record)

                # 保存到结果中
                result["html_tables"].append({
                    "dataframe_info": {
                        "shape": [int(df.shape[0]), int(df.shape[1])],  # 确保shape也是可序列化的
                        "columns": [str(col) for col in df.columns.tolist()],  # 确保列名是字符串
                        "data": data_records
                    },
                    "raw_html": html_table[:500] + "..." if len(html_table) > 500 else html_table
                })

        except Exception as e:
            print(f"处理HTML表格时出错: {e}")

    # 提取子标题
    headings = re.findall(r'^(#{2,6})\s*(.*?)$', content, re.MULTILINE)
    result["headings"] = [{"level": int(len(level)), "texts": str(text.strip())} for level, text in headings]

    # 提取纯文本内容：移除已提取的图片、表格、HTML表格和标题
    text_content = content

    # 移除Markdown表格
    for table in table_matches:
        text_content = text_content.replace(table, '')

    # 移除HTML表格
    for html_table in html_table_matches:
        text_content = text_content.replace(html_table, '')

    # 移除图片
    text_content = re.sub(r'!\[.*?\]\(.*?\)', '', text_content)

    # 移除标题（保留标题文本内容）
    text_content = re.sub(r'^#{1,6}\s+.*$', '', text_content, flags=re.MULTILINE)

    # 清理文本：移除多余的空行和空白字符
    text_content = re.sub(r'\n\s*\n', '\n', text_content)  # 移除多余空行
    text_content = text_content.strip()

    # 如果清理后的文本不为空，则添加到结果中
    if text_content:
        result["texts"].append({
            "content": text_content,
            "char_length": len(text_content),
            "word_count": len(text_content.split())
        })

    type_list =[]
    for type in ["texts", "images", "tables", "html_tables"]:
        if result[type]:
            type_list.append(type)
    result["content_types"].append({"types": ",".join(type_list)})

    return result


# 修改 process_markdown_file 函数
def process_markdown_file(file_path: str, output_json: bool = True, output_file_name: Optional[str] = None):
    """
    处理实际的 Markdown 文件
    """
    try:
        # 读取文件
        with open(file_path, 'r', encoding='utf-8') as f:
            markdown_content = f.read()

        # 分割文档
        chunks = split_markdown_by_header1(markdown_content)

        # print(f"成功处理文件: {file_path}")
        # print(f"找到 {len(chunks)} 个一级标题分块")
        # print(f"分块字符长度超过3000的有：")
        #
        # for chunk in chunks:
        #     if chunk.metadata['char_length'] >= 3000:
        #         # 在打印前确保数据可序列化
        #         try:
        #             chunk_data = chunk.model_dump()
        #             serializable_data = convert_to_serializable(chunk_data)
        #             print(serializable_data)
        #         except Exception as e:
        #             print(f"处理分块数据时出错: {e}")
        #             # 如果转换失败，直接打印原始数据
        #             print(chunk.model_dump())

        # 输出到 JSON 文件
        if output_json:
            if output_file_name:
                output_file = str(Path(".\\json_files") / output_file_name)
            else:
                output_file = ".\\json_files\\" + Path(file_path).stem + "_chunks.json"

            # 创建自定义JSON编码器
            class CustomJSONEncoder(json.JSONEncoder):
                def default(self, obj):
                    return convert_to_serializable(obj)

            # 准备数据
            chunks_data = {
                "source_file": file_path,
                "total_chunks": len(chunks),
                "chunks": [convert_to_serializable(chunk.model_dump()) for chunk in chunks]
            }

            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(chunks_data, f, ensure_ascii=False, indent=2, cls=CustomJSONEncoder)
            print(f"分块结果已保存到: {output_file}")

        return chunks

    except Exception as e:
        print(f"处理文件时出错: {e}")
        import traceback
        traceback.print_exc()
        return []


# 实际使用
if __name__ == "__main__":
    # 方法1: 使用示例内容测试
    # main()

    # 方法2: 处理实际文件（取消注释使用）
    chunks = process_markdown_file(
    r"C:\应用\鱼快实习\知识库\知识库\knowledge_preprocess\md_file\J7\提取自J7保用服务手册-发布日期2025年7月21日修正版2025年12月3日.md",
    output_file_name="提取自J7保用服务手册-发布日期2025年7月21日修正版2025年12月3日_chunks_new.json"
)
