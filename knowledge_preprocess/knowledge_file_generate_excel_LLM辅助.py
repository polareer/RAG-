# -*- coding=utf-8 -*-
# @Time: 2025/10/11 15:14
# @Author: 邱楠
# @File: knowledge_file_generate_excel_保养.py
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
import uuid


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

    def generate_qa_pairs(self, index, header_info, info_detail, info_description, reason, repair_advice, img):
        """
        使用星火大模型生成问答对
        
        Args:
            index: 行索引
            header_info: 故障码名称和编号
            info_detail: 故障归档
            info_description: 故障描述
            reason: 故障原因
            repair_advice: 维修指导意见
            img: 图片链接

        Returns:
            list: 包含问答对的列表，每个元素是一个字典
        """
        qa_results = []
        prompt = f'''
        请根据以下汽车故障码数据生成客服问答对：

        按照下面的格式请生成：
        1. 一个标准问题：{header_info}的的故障原因是什么？维修指导意见是什么？
        2. 3个发散问题：用户可能问到的相关问题
        3. 客服答案：{header_info}即{info_description},{info_detail}。其故障原因是:{reason}。维修指导意见是{repair_advice}(如果没有，请补充“暂无”)
        4. 图片链接：如果有相关图片，{img}；如果没有，请留空

        以JSON格式返回，结构如下：
        {{
            "standard_question": "标准问题",
            "extended_questions": ["发散问题1", "发散问题2", "发散问题3"],
            "customer_service_answer": "客服答案",
            "img_link": "图片链接（如果有的话）"
        }}
        示例输出：
        {{
            "standard_question": "车速无信号（P050011）的故障原因是什么？维修指导意见是什么？",
            "extended_questions": [
                "车速无信号（P050011）会影响车辆的哪些功能？",
                "如何自行排查车速无信号（P050011）的问题？",
                "如何修复车速无信号（P050011）？"
            ],
            "customer_service_answer": "车速无信号（P050011）即车速信号丢失，在方便时处理。其故障原因是:1、车速传感器被移除或损坏；2、连接线束异常；3、ABS轮速传感器信号异常。维修指导意见是：观察仪表是否有车速显示，若仪表没有车速信号，请检查仪表、车速控制器及其相关线路；若仪表有车速显示，请检查ECU 与仪表之间CAN 线。维修指导意见是：观察仪表是否有车速显示，若仪表没有车速信号，请检查仪表、车速控制器及其相关线路；若仪表有车速显示，请检查ECU 与仪表之间CAN 线。",
            "img_link": "https://img.remit.ee/api/file/BQACAgUAAyEGAASHRsPbAAEHHoVpFToLhaTF1vNi4Mm8gakDEhwWcwACC2wAAuMZqVSDnfm7JDrmtjYE.png"（如果数据中此列为“——”，则img_link为空白）
        }}
        重要提示：
        1. 所有文本内容请使用纯文本，不要包含任何JSON特殊字符（如未转义的引号、换行符等）
        2. 确保JSON格式完全正确，包括所有的逗号和引号
        3. 如果没有相关信息，使用"暂无"或空字符串
        4. 请确保输出是有效的JSON格式
        '''
        
        try:
            response = self._send_request(prompt)
            
            # 解析大模型返回的JSON
            if response:
                try:
                    # 提取JSON部分
                    json_match = re.search(r'\{.*\}', response, re.DOTALL)
                    if json_match:
                        qa_data = json.loads(json_match.group())
                        
                        qa_pair = {
                            'standard_question': qa_data.get('standard_question', ''),
                            'extended_questions': qa_data.get('extended_questions', []),
                            'customer_service_answer': qa_data.get('customer_service_answer', ''),
                            'img_link': qa_data.get('img_link', '')
                        }
                        qa_results.append(qa_pair)
                    else:
                        # 如果没有找到JSON，将整个响应作为客服答案
                        qa_pair = {
                            'standard_question': f"关于{header_info}的问题",
                            'extended_questions': [],
                            'customer_service_answer': response[:500],  # 限制长度
                            'img_link': ''
                        }
                        qa_results.append(qa_pair)
                except json.JSONDecodeError as e:
                    print(f"JSON解析错误: {e}")
                    # 创建默认问答对
                    qa_pair = {
                        'standard_question': f"请解释{header_info}的相关信息",
                        'extended_questions': [],
                        'customer_service_answer': '待客服补充答案',
                        'img_link': ''
                    }
                    qa_results.append(qa_pair)
        except Exception as e:
            print(f"生成问答对时出错: {e}")
            # 创建默认问答对
            qa_pair = {
                'standard_question': f"关于{header_info}的问题",
                'extended_questions': [],
                'customer_service_answer': '待客服补充答案',
                'img_link': ''
            }
            qa_results.append(qa_pair)
        
        return qa_results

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


def create_content_from_row(row_data):
    """
    从行数据创建内容字段
    
    Args:
        row_data: 行数据字典
        
    Returns:
        dict: 包含所有非空字段的字典
    """
    content_dict = {}
    for key, value in row_data.items():
        if not pd.isna(value) and str(value).strip():
            # 清理键名和值
            clean_key = str(key).strip()
            clean_value = str(value).strip()
            content_dict[clean_key] = clean_value
    
    return content_dict


# 主处理函数
def process_excel_sheets(file_name, excel_file_path, output_excel_path, spark_appid, spark_apikey, spark_apisecret):
    """
    处理Excel表格的多个sheet，为每一行数据生成问答对
    
    Args:
        file_name: 文件名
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
    
    # 确定要处理的sheet范围
    start_sheet_index = 0  # 索引从0开始
    sheets_to_process = sheet_names[start_sheet_index:] if start_sheet_index < len(sheet_names) else []
    
    print(f"将从第{start_sheet_index+1}个sheet开始处理: {sheets_to_process}")
    
    for sheet_index, sheet_name in enumerate(sheets_to_process):
        print(f"\n处理sheet [{start_sheet_index + sheet_index + 1}/{len(sheet_names)}]: {sheet_name}")
        
        # 读取sheet数据
        df = pd.read_excel(excel_file_path, sheet_name=sheet_name)
        print(f"  sheet '{sheet_name}' 共有 {len(df)} 行数据")

        # 保存上一行的故障原因和维修指导意见
        last_reason = ""
        last_repair_advice = ""
        
        # 处理每一行数据
        for index, row in df.iterrows():
            if index < 700:
                print(f"  处理第{index + 1}/{len(df)}行数据...")
                
                # 将行数据转换为字典格式
                row_data = row.to_dict()
                
                # 清理键名中的换行符
                row_data = {str(key).replace('\n', '').strip(): value for key, value in row_data.items()}
                
                # 创建故障码信息
                header_info = row["故障名称"]+'('+row["维修故障码"]+')'
                info_detail = row["故障归档"]
                info_description = row["故障描述"]
                img = row["图片链接"]

                # 处理故障原因（处理合并单元格）
                reason = row["故障原因"]
                if pd.isna(reason) or str(reason).strip() == "":
                    # 使用上一行的值
                    reason = last_reason
                    if reason:
                        print(f"    🔄 故障原因使用上一行的值")
                else:
                    # 更新上一行的值
                    last_reason = str(reason).strip()
                    reason = last_reason
                
                # 处理维修指导意见（处理合并单元格）
                repair_advice = row["维修指导意见"]
                if pd.isna(repair_advice) or str(repair_advice).strip() == "":
                    # 使用上一行的值
                    repair_advice = last_repair_advice
                    if repair_advice:
                        print(f"    🔄 维修指导意见使用上一行的值")
                else:
                    # 更新上一行的值
                    last_repair_advice = str(repair_advice).strip()
                    repair_advice = last_repair_advice

                
                # 创建内容字段
                content = create_content_from_row(row_data)
                
                # 使用大模型生成问答对
                qa_pairs = generator.generate_qa_pairs(index, header_info, info_detail, info_description, reason, repair_advice, img)
                
                for qa_pair in qa_pairs:
                    for i in range(len(qa_pair.get('extended_questions', []))):
                        qa_pair['extended_questions'][i] = qa_pair['extended_questions'][i].strip()

                        # 创建结果行
                        result_row = {
                            'chunk_id': '',
                            'header': sheet_name,
                            'content': content,
                            '标准问题': qa_pair.get('standard_question', ''),
                            '发散问题': qa_pair['extended_questions'][i],
                            '客服答案': qa_pair.get('customer_service_answer', ''),
                            '图片': qa_pair.get('img_link', ''),
                            '文件来源': file_name,
                            'label': "故障码"  
                        }
                    
                        results.append(result_row)
                        processed_rows += 1

                    # print(f"    故障原因: {reason}")
                    # print(f"    维修指导意见: {repair_advice}")
                    # print(f"    生成问答对: {processed_rows}")
                
                # 添加延迟避免频繁请求（根据API限制调整）
                # time.sleep(1)
            else:
                print(f"  已达到本次处理的行数限制，跳出当前sheet处理。")
                break
    
    # 保存结果到Excel
    if results:
        output_df = pd.DataFrame(results)
        
        # 按照要求的列顺序排序
        columns_order = [
            'chunk_id', 'header', 'content', '标准问题', '发散问题',
            '客服答案', '图片', '文件来源', 'label'
        ]
        
        # 确保所有列都存在
        for col in columns_order:
            if col not in output_df.columns:
                output_df[col] = ''
        
        output_df = output_df[columns_order]
        
        # 保存到Excel
        output_df.to_excel(output_excel_path, index=False, engine='openpyxl')
        print(f"\n处理完成！")
        print(f"总处理sheet: {len(sheets_to_process)}")
        print(f"总处理行数: {processed_rows}")
        print(f"生成问答对总数: {len(results)}")
        print(f"结果已保存到: {output_excel_path}")
        
        # 显示结果示例
        print("\n结果示例:")
        print(output_df.head(3).to_string())
    else:
        print("没有生成任何问答对")


# 使用示例
if __name__ == "__main__":
    # 配置参数
    INPUT_EXCEL = "./raw_files/J7_DL_EMS_故障码表.xlsx"
    FILE_NAME = "J7_DL_EMS_故障码表.xlsx"
    OUTPUT_EXCEL = "J7_DL_EMS_故障码_J7_问答对生成结果.xlsx"
    
    SPARK_APPID = "17fd554e"
    SPARK_APIKEY = "f6e09b7ea35d556c60c16bc8b06822ae"
    SPARK_APISECRET = "YzQwOWQ4M2U3NzM2ODYzYzE3ODI0M2M0"
    
    # 执行处理
    print("开始处理Excel并生成问答对...")
    print("=" * 50)
    # print("注意：请在代码中的prompt编写区域自定义您的问题生成逻辑")
    # print("=" * 50)
    
    process_excel_sheets(FILE_NAME, INPUT_EXCEL, OUTPUT_EXCEL, SPARK_APPID, SPARK_APIKEY, SPARK_APISECRET)