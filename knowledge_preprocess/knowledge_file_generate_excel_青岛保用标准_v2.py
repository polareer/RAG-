# -*- coding=utf-8 -*-
# @Time: 2025/10/11 10:40
# @Author: 邱楠
# @File: knowledge_file_generate_excel_青岛保用标准.py
# @Software: PyCharm

import json
import pandas as pd
import websocket
import json as json_module
import base64
import ssl
import hashlib
import hmac
from urllib.parse import urlencode, urlparse
from datetime import datetime
from time import mktime
from wsgiref.handlers import format_date_time
import time
import re


def generate_table_questions(item):
    """
    基于车辆保用标准表格数据生成问答对

    Args:
        sheet_name (str): 表格名称
        item (dict): 当前行数据

    Returns:
        dict: 包含问答对的字典
    """
    # 数据预处理
    filtered_data = {}
    object_name = None

    for key, value in item.items():
        # 忽略原始行号字段
        if key == "原始行号":
            continue

        # 获取对象名称
        if key == "对象名称":
            object_name = str(value) if not pd.isna(value) else ""
            continue

        # 处理其他字段
        if pd.isna(value) or value in [None, "nan", "NaN", ""]:
            # 空值也要处理，用空字符串表示
            filtered_data[key] = ""
        else:
            filtered_data[key] = str(value).strip()

    # 生成问题和答案数组
    standard_questions = []
    standard_answers = []

    for field_name, field_value in filtered_data.items():
        # 生成字段含义（从字段名中提取核心含义）
        field_meaning = extract_field_meaning(field_name)

        # 生成问题
        question = f"【{object_name}】{field_meaning}的保用标准是什么？"

        # 生成答案
        if field_value:
            answer = f"【{object_name}】{field_meaning}的保用标准为{field_value}。"
        else:
            answer = f"【{object_name}】{field_meaning}的保用标准暂无具体规定。"

        standard_questions.append(question)
        standard_answers.append(answer)

    # 构建结果
    results = {
        "qa_pairs": [{
            "standard_question": standard_questions,
            "standard_answer": standard_answers
        }]
    }

    return results


def generate_exp_questions(sheet_name, exp_data):
    """
    基于车辆保用标准表格数据生成问答对

    Args:
        sheet_name (str): 表格名称
        exp_data (dict): 当前行数据

    Returns:
        dict: 包含问答对的字典
    """

    # 数据预处理：过滤空值
    filtered_data = {}
    for key, value in exp_data.items():
        if pd.isna(value) or value in [None, "nan", "NaN", ""]:
            continue
        filtered_data[key] = value

    target = ''
    for key, value in filtered_data.items():
        value_str = str(value)
        # 获取字段值
        target_value = value_str

        # 第一优先级：不保修说明
        if "不保修说明" in value_str:
            target = "不保修说明"
        # 第二优先级：特别提醒
        elif "特别提醒" in value_str:
            target = "特别提醒"

    # 如果没有找到目标字段，返回空结果
    if target == '':
        return {
            "qa_pairs": [{
                "standard_question": [""],
                "standard_answer": [""]
            }]
        }
    # 生成问题
    elif target == "不保修说明":
        question = f"【{sheet_name}】的不保修说明是什么？"
    else:  # 特别提醒
        question = f"【{sheet_name}】的特别提醒是什么？"

    # 构建结果
    results = {
        "qa_pairs": [{
            "standard_question": [question],
            "standard_answer": [target_value]
        }]
    }
    return results


def extract_field_meaning(field_name):
    """
    从字段名中提取核心含义

    Args:
        field_name (str): 原始字段名

    Returns:
        str: 提取后的字段含义
    """
    # 常见的字段含义映射
    if '月/不限里程' or '保用期（月）' in field_name:
        clean_name = '【'+field_name.replace('\n', ' ').strip()+'】'
        return clean_name

    # 如果没有匹配的，使用字段名本身（去除特殊字符）
    clean_name = field_name.replace('\n', ' ').strip()
    return clean_name


def qa_process(file_name,row_rank, sheet_name, row_data, qa_result, results):
    if qa_result and isinstance(qa_result, dict) and 'qa_pairs' in qa_result:
        for qa_pair in qa_result['qa_pairs']:
            standard_questions = qa_pair.get('standard_question', [])
            standard_answer = qa_pair.get('standard_answer', '')

            # 为每个扩展问题创建记录
            for index in range(len(standard_questions)):
                result_row = {
                    'file_name':file_name,
                    'sheet_name': sheet_name,
                    'item': str(row_data),
                    'index': row_rank,
                    '标准问题': standard_questions[index],
                    '标准答案': standard_answer[index]
                }
                results.append(result_row)

            # 如果standard_questions为空
            if not standard_questions:
                result_row = {
                    'file_name':file_name,
                    'sheet_name': sheet_name,
                    'row_data': str(row_data),
                    'index': row_rank,
                    '标准问题': '',
                    '标准答案': ''
                }
                results.append(result_row)

        print(f"    成功生成问答对")

    # 添加延迟避免频繁请求
    # time.sleep(2)


# 主处理函数
def process_excel_sheets(excel_file_path, file_name, output_excel_path):
    """
    处理Excel表格的多个sheet，为每一行数据生成问答对

    Args:
        excel_file_path: 输入的Excel文件路径
        output_excel_path: 输出的Excel文件路径
        spark_appid: 星火大模型APPID
        spark_apikey: 星火大模型APIKey
        spark_apisecret: 星火大模型APISecret
    """

    # 读取Excel文件的所有sheet
    excel_file = pd.ExcelFile(excel_file_path)
    sheet_names = excel_file.sheet_names
    print(f"总共读取到 {len(sheet_names)} 个sheet: {sheet_names}")

    # 初始化大模型生成器
    # generator = SparkQuestionGenerator(spark_appid, spark_apikey, spark_apisecret)

    # 存储结果
    results = []

    for sheet_name in sheet_names[:]:
        processed_rows = []
        # 获取sheet信息
        print(f"\n处理sheet: {sheet_name}")
        df = pd.read_excel(excel_file_path, sheet_name=sheet_name)

        # 提取‘不保修说明’和‘特别提醒’
        exp_num = 0
        for index, row in df[-2:].iterrows():
            if df.iloc[index, 0] == '不保修说明':
                exp_num += 1
            elif df.iloc[index, 0] == '特别提醒':
                exp_num += 1
        if exp_num == 0:
            exp = df[-1:]
        else:
            exp = df[-exp_num:]
        for index, row in exp.iterrows():
            exp_data = row.to_dict()
            # 生成问答对
            exp_result = generate_exp_questions(sheet_name, exp_data)
            # 生成 results
            qa_process(file_name, index+1, sheet_name, exp_data, exp_result, results)
        # 更新 df
        df = df[:len(df) - exp_num]
        print(f"除去‘不保修说明’和‘特别提醒’，sheet '{sheet_name}' 共有 {len(df)} 行数据")

        # 获取列名
        columns = df.columns.tolist()
        print(f"  列名: {columns}")

        # 定义关键列
        key_columns = ['分类','类别', '零部件名称', '总成大类', '子类', '零件名称', '所属系统']

        def split_parts(text):
            """拆分零件名称"""
            if pd.isna(text) or text == '':
                return []
            text = str(text).strip()
            # 使用多种分隔符进行拆分
            split_parts = re.split(r'[、，,\s]+', text)
            return [part.strip() for part in split_parts if part.strip()]

        # 得到每张表的processed_rows
        for index, row in df.iterrows():
            # print(f"  处理第{index + 1}行数据...")
            row_data = row.to_dict()

            # 获取关键列数据
            key_data = {col: row_data.get(col, '') for col in key_columns if col in row_data}

            # 检查需要拆分的列
            parts_to_split = []
            split_sources = []

            for col in ['零部件名称', '零件名称']:
                if col in key_data:
                    parts = split_parts(key_data[col])
                    if parts:
                        parts_to_split.extend(parts)
                        split_sources.append(col)

            # 如果没有需要拆分的零件
            if not parts_to_split:
                new_row = {**key_data, **{k: v for k, v in row_data.items() if k not in key_columns}}
                new_row['原始行号'] = index + 1
                processed_rows.append(new_row)
            else:
                # 对每个拆分的零件创建新行
                for part_name in parts_to_split:
                    new_key_data = key_data.copy()

                    # 更新被拆分的列
                    for source_col in split_sources:
                        # 获取同一行中所有关键列的值
                        all_key_values = []
                        key_columns_combine = ['类别', '总成大类', '子类', '所属系统', '分类']
                        for key_col in key_columns_combine:
                            if key_col in key_data and key_data[key_col] and str(key_data[key_col]).strip():
                                all_key_values.append(str(key_data[key_col]).strip())

                        # 将所有关键列的值与零件名称组合
                        combined_value = ' '.join(all_key_values) + ' ' + part_name
                        new_key_data[source_col] = combined_value.strip()

                    # 合并其他列数据
                    other_columns = {k: v for k, v in row_data.items() if k not in key_columns}
                    source_cols_data = {'对象名称': new_key_data[source_col] for source_col in split_sources}

                    new_row = {**source_cols_data, **other_columns}
                    new_row['原始行号'] = index + 1
                    # new_row['拆分标识'] = f"从第{index + 1}行拆分"
                    processed_rows.append(new_row)

        row_rank = 0
        for item in processed_rows:
            row_rank += 1
            print(f"  处理第{row_rank}行数据...")
            # 生成问答对
            qa_result = generate_table_questions(item)
            print(qa_result)
            # 生成 results列表
            qa_process(file_name, row_rank, sheet_name, item, qa_result, results)

    # 保存结果到 Excel
    if results:
        print(results)
        output_df = pd.DataFrame(results)

        # 设置列顺序
        columns_order = [
            'file_name', 'sheet_name', 'item', 'index',
            '标准问题', '标准答案'
        ]
        output_df = output_df[columns_order]

        # 保存到Excel
        output_df.to_excel(output_excel_path, index=False, engine='openpyxl')
        print(f"\n处理完成！")
        print(f"总处理sheet: {len(sheet_names)}")
        print(f"生成问答对总数: {len(results)}")
        print(f"结果已保存到: {output_excel_path}")
    else:
        print("没有生成任何问答对")


# 使用示例
if __name__ == "__main__":
    # 配置参数
    INPUT_EXCEL = "./raw_files/【20251117】青岛鹰途24-25年保用标准-7.24_区分柴油车和燃气车.xlsx"
    FILE_NAME = "【20251117】青岛鹰途24-25年保用标准-7.24_区分柴油车和燃气车.xlsx"
    OUTPUT_EXCEL = "青岛鹰途24-25年保用标准_问答对生成结果.xlsx"

    # 执行处理（可以先测试少量数据）
    print("开始处理Excel并生成问答对...")

    process_excel_sheets(INPUT_EXCEL, FILE_NAME, OUTPUT_EXCEL)
