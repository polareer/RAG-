# -*- coding=utf-8 -*-
# @Time: 2025/11/24 16:08
# @Author: 邱楠
# @File: knowledge_file_generate_excel_国六柴油产品故障.py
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


# 星火大模型调用类
class SparkQuestionGenerator:
    def __init__(self, APPID, APIKey, APISecret):
        self.APPID = APPID
        self.APIKey = APIKey
        self.APISecret = APISecret
        self.Spark_url = "wss://spark-api.xf-yun.com/v1.1/chat"
        self.domain = "lite"
        self.message_history = []

    class Ws_Param(object):
        def __init__(self, APPID, APIKey, APISecret, gpt_url):
            self.APPID = APPID
            self.APIKey = APIKey
            self.APISecret = APISecret
            self.host = urlparse(gpt_url).netloc
            self.path = urlparse(gpt_url).path
            self.gpt_url = gpt_url

        def create_url(self):
            # 生成RFC1123格式的时间戳
            now = datetime.now()
            date = format_date_time(mktime(now.timetuple()))

            # 拼接字符串
            signature_origin = "host: " + self.host + "\n"
            signature_origin += "date: " + date + "\n"
            signature_origin += "GET " + self.path + " HTTP/1.1"

            # 进行hmac-sha256进行加密
            signature_sha = hmac.new(self.APISecret.encode('utf-8'), signature_origin.encode('utf-8'),
                                     digestmod=hashlib.sha256).digest()

            signature_sha_base64 = base64.b64encode(signature_sha).decode(encoding='utf-8')

            authorization_origin = f'api_key="{self.APIKey}", ' \
                                   f'algorithm="hmac-sha256", ' \
                                   f'headers="host date request-line", ' \
                                   f'signature="{signature_sha_base64}"'

            authorization = base64.b64encode(authorization_origin.encode('utf-8')).decode(encoding='utf-8')

            # 将请求的鉴权参数组合为字典
            v = {
                "authorization": authorization,
                "date": date,
                "host": self.host
            }
            # 拼接鉴权参数，生成url
            url = self.gpt_url + '?' + urlencode(v)
            return url

    def generate_table_questions(self, question_object, question_columns, row_data):
        """
        生成问答对 - 直接在代码层面生成，确保答案使用原始数据
        """
        qa_pairs = []

        for col in question_columns:
            # 获取保养项目的原始数据值
            if col in row_data and not pd.isna(row_data[col]) and str(row_data[col]).strip():
                field_value = str(row_data[col]).strip()
            else:
                field_value = "暂无数据"

            # 生成标准问题
            standard_question = f"【{question_object}】的{col}要求是什么？"

            # 生成问答对
            qa_pair = {
                "保养项目": col,
                "standard_question": standard_question,
                "standard_answer": field_value
            }
            qa_pairs.append(qa_pair)

        return {
            "qa_pairs": qa_pairs
        }


    def _send_request(self, prompt):
        """发送请求到星火API并获取响应"""
        response_content = []
        wsParam = self.Ws_Param(self.APPID, self.APIKey, self.APISecret, self.Spark_url)

        def on_message(ws, message):
            data = json.loads(message)
            if data['header']['code'] != 0:
                print(f'请求错误: {data}')
                ws.close()
            else:
                content = data["payload"]["choices"]["text"][0]["content"]
                response_content.append(content)
                if data["payload"]["choices"]["status"] == 2:
                    ws.close()

        def on_error(ws, error):
            print("### error:", error)

        def on_close(ws, close_status_code, close_msg):
            print(f"### closed ### 状态码: {close_status_code}, 消息: {close_msg}")

        def on_open(ws):
            data = json.dumps({
                "header": {"app_id": self.APPID},
                "parameter": {
                    "chat": {
                        "domain": self.domain,
                        "temperature": 0.7,
                        "max_tokens": 2048
                    }
                },
                "payload": {
                    "message": {
                        "text": [{"role": "user", "content": prompt}]
                    }
                }
            })
            ws.send(data)

        ws = websocket.WebSocketApp(
            wsParam.create_url(),
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
            on_open=on_open
        )
        ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE})
        return ''.join(response_content)


def create_question_object(row_data, split_column, columns):
    """
    创建问题对象：将split_column前面所有的列合并为一个描述性字符串

    Args:
        row_data: 行数据字典
        split_column: 分割列名（是否长换油）
        columns: 所有列名列表
    """
    try:
        # 清理所有列名中的换行符
        columns = [col.replace('\n', ' ').strip() for col in columns]
        # 找到分割列的索引
        if split_column not in columns:
            print(f"警告：未找到列 '{split_column}'，使用所有列")
            split_index = 0
        else:
            split_index = columns.index(split_column)

        # 获取分割列前面的所有列
        front_columns = columns[:split_index+1]

        # 构建问题对象描述
        object_parts = []
        for col in front_columns:
            if col in row_data and not pd.isna(row_data[col]) and str(row_data[col]).strip():
                value = str(row_data[col]).strip()
                object_parts.append(f"{col}:{value}")

        if object_parts:
            return " | ".join(object_parts)
        else:
            return "未知对象"

    except Exception as e:
        print(f"创建问题对象时出错: {e}")
        return "未知对象"


def get_question_columns(columns, split_column):
    """
    获取需要提问的列（从split_column开始的所有列），并去除列名中的换行符

    Args:
        columns: 所有列名列表
        split_column: 分割列名
    """
    try:
        # 先清理split_column中的换行符
        clean_split_column = split_column.replace('\n', ' ').strip()

        # 清理所有列名中的换行符
        clean_columns = [col.replace('\n', '').strip() for col in columns]

        if clean_split_column not in clean_columns:
            print(f"警告：未找到列 '{clean_split_column}'，使用所有列")
            return clean_columns

        split_index = clean_columns.index(clean_split_column)
        return clean_columns[split_index+1:]

    except Exception as e:
        print(f"获取提问列时出错: {e}")
        # 出错时也返回清理后的列名
        return [col.replace('\n', '').strip() for col in columns]


# 主处理函数
def process_excel_sheets(file_name, excel_file_path, output_excel_path, spark_appid, spark_apikey, spark_apisecret):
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
    generator = SparkQuestionGenerator(spark_appid, spark_apikey, spark_apisecret)

    # 存储结果
    results = []
    processed_rows = 0

    for sheet_name in sheet_names[7:]:
        print(f"\n处理sheet: {sheet_name}")

        # 读取sheet数据
        df = pd.read_excel(excel_file_path, sheet_name=sheet_name)
        print(f"  sheet '{sheet_name}' 共有 {len(df)} 行数据")

        # 获取列名
        columns = df.columns.tolist()
        print(f"  列名: {columns}")

        # 定义分割列
        split_column = "参与车系"

        # 获取需要提问的列
        question_columns = get_question_columns(columns, split_column)
        print(f"  需要提问的列: {question_columns}")

        # 处理每一行数据
        for index, row in df.iterrows():
            print(f"  处理第{index + 1}行数据...")

            # 将行数据转换为字典格式
            row_data = row.to_dict()
            row_data = {key.replace('\n', ''): value for key, value in row_data.items()}

            # 创建问题对象
            question_object = create_question_object(row_data, split_column, columns)
            print(f"    问题对象: {question_object}")

            # 生成问答对
            qa_result = generator.generate_table_questions(
                question_object, question_columns, row_data
            )

            if qa_result and isinstance(qa_result, dict) and 'qa_pairs' in qa_result:
                for qa_pair in qa_result['qa_pairs']:
                    maintenance_item = qa_pair.get('保养项目', '')
                    standard_question = qa_pair.get('standard_question', '')
                    standard_answer = qa_pair.get('standard_answer', '')

                    result_row = {
                        'file_name': file_name,
                        'sheet_name': sheet_name,
                        'row_index': index + 1,
                        '问题对象': question_object,
                        '保养项目': maintenance_item,
                        'row_data': str(row_data),
                        '标准问题': standard_question,
                        '标准答案': standard_answer
                    }
                    results.append(result_row)

                    # 如果没有扩展问题，至少保留标准问题
                    if not standard_question:
                        result_row = {
                            'file_name': file_name,
                            'sheet_name': sheet_name,
                            'row_index': index + 1,
                            '问题对象': question_object,
                            '保养项目': maintenance_item,
                            'row_data': str(row_data),
                            '标准问题': '',
                            '标准答案': ''
                        }
                        results.append(result_row)
                    print(result_row)
                    processed_rows += 1
                print(f"    成功生成问答对")

            # 添加延迟避免频繁请求
            # time.sleep(2)

        # 保存结果到 Excel
    if results:
        output_df = pd.DataFrame(results)

        # 设置列顺序
        columns_order = [
            'sheet_name', 'row_index', '问题对象', '保养项目', 'row_data',
            '标准问题', '标准答案'
        ]
        output_df = output_df[columns_order]

        # 保存到Excel
        output_df.to_excel(output_excel_path, index=False, engine='openpyxl')
        print(f"\n处理完成！")
        print(f"总处理sheet: {len(sheet_names)}")
        print(f"总处理行数: {processed_rows}")
        print(f"生成问答对总数: {len(results)}")
        print(f"结果已保存到: {output_excel_path}")
    else:
        print("没有生成任何问答对")


# 使用示例
if __name__ == "__main__":
    # 配置参数
    INPUT_EXCEL = "./file/保养-6.22.xlsx"
    FILE_NAME = "保养-6.22.xlsx"
    OUTPUT_EXCEL = "保养_7_问答对生成结果.xlsx"

    SPARK_APPID = "17fd554e"
    SPARK_APIKEY = "f6e09b7ea35d556c60c16bc8b06822ae"
    SPARK_APISECRET = "YzQwOWQ4M2U3NzM2ODYzYzE3ODI0M2M0"

    # 执行处理（可以先测试少量数据）
    print("开始处理Excel并生成问答对...")

    process_excel_sheets(FILE_NAME, INPUT_EXCEL, OUTPUT_EXCEL, SPARK_APPID, SPARK_APIKEY, SPARK_APISECRET)