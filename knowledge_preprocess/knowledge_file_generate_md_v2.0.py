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

    def generate_text_questions(self, text_content, header, max_retries=8):
        """生成问答对"""
        prompt = f"""# 任务说明
        您需要将下面的卡车使用说明书内容作为基础答案，生成多个标准问题，每个标准问题对应一组扩展问题和一个客服答案。

        ## 输入内容
        **标题**: {header}
        **内容**: {text_content}

        ## 生成要求

        ### 1. 标准问题生成
        - **数量**: 尽可能多生成，尽可能覆盖所有的核心信息（5~8个）
        - **特点**: 直接、明确、覆盖核心信息
        - **角度示例**: 
          • 功能用途类（这是什么功能？）
          • 操作方法类（如何使用？）
          • 注意事项类（需要注意什么？）
          • 技术参数类（具体规格是什么？）
          • 适用场景类（在什么情况下使用？）

        ### 2. 扩展问题生成  
        - **每个标准问题对应8-12个扩展问题**
        - **特点**: 同义改写、表达多样化
        - **改写方式**:
          • 变换提问角度
          • 使用近义词替换
          • 调整句式结构
          • 改变问题焦点

        ### 3. 客服答案生成
        - **开头**: 尊敬的客户您好！
        - **结构**:
          1. 确认理解：关于您咨询的[问题关键词]
          2. 专业解答：清晰说明核心信息
          3. 温暖结尾：我们随时为您提供进一步帮助
        - **语言**: 亲切专业，避免术语，使用"我们"

        ## 输出格式
        ```json
        {{
            "qa_pairs": [
                {{
                    "standard_question": "标准问题1",
                    "extended_question": ["扩展问题1", "扩展问题2", "扩展问题3", "扩展问题4", "扩展问题5", "扩展问题6", "扩展问题7", "扩展问题8"],
                    "service_answer": "针对标准问题1的客服答案"
                }},
                {{
                    "standard_question": "标准问题2",
                    "extended_question": ["扩展问题1", "扩展问题2", "扩展问题3", "扩展问题4", "扩展问题5", "扩展问题6", "扩展问题7", "扩展问题8"],
                    "service_answer": "针对标准问题2的客服答案"
                }},
                {{
                    "standard_question": "标准问题3", 
                    "extended_question": ["扩展问题1", "扩展问题2", "扩展问题3", "扩展问题4", "扩展问题5", "扩展问题6", "扩展问题7", "扩展问题8"],
                    "service_answer": "针对标准问题3的客服答案"
                }}
            ]
        }}
        请确保:
        每个标准问题简洁明了，不超过25字
        每个标准问题对应8-12个扩展问题
        每个客服答案控制在150字以内
        标准问题之间要有明显差异，覆盖内容的不同方面
        """
        for attempt in range(max_retries):
            try:
                result = self._send_request(prompt)
                if result:
                    # 尝试解析JSON
                    try:
                        qa_pairs = json_module.loads(result)
                        # 验证结构
                        if all(key in qa_pairs for key in
                               ['standard_question', 'extended_question', 'service_answer']):
                            return qa_pairs
                    except json_module.JSONDecodeError:
                        # 如果JSON解析失败，尝试提取JSON部分
                        json_match = re.search(r'\{.*\}', result, re.DOTALL)
                        if json_match:
                            qa_pairs = json_module.loads(json_match.group())
                            return qa_pairs

                time.sleep(2)  # 重试前等待

            except Exception as e:
                print(f"第{attempt + 1}次尝试失败: {e}")
                time.sleep(2)

            # 如果所有尝试都失败，返回默认值
        return {
            "qa_pairs":[{
                "standard_question": "生成失败",
                "extended_question": ["生成失败"],
                "service_answer": "生成失败"
                }]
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

        def on_close(ws, close_status_code, close_msg):  # 修改这里接受3个参数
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


def generate_html_tables_questions(chunk_id, header, html_tables):
    html_tables_results = []
    for html_table in html_tables:
        dataframe_info = html_table.get('dataframe_info', {})
        columns = dataframe_info.get('columns', [])
        data = dataframe_info.get('data', [])

        if len(columns) == 1:
            question_object = columns[0]
            standard_question = f"{question_object}有什么？"
            cell_values = []
            for row_index, row in enumerate(data):
                cell_value = row.get(question_object, '')
                cell_values.append(cell_value)
            clean_cell_value = ','.join(cell_values)

            result_row = {
                'chunk_id': chunk_id,
                'header': header,
                'content_type': 'html_table',
                'content': data,
                '标准问题': standard_question,
                '发散问题': '',
                '客服答案': clean_cell_value,
                '图片': ''
            }
            html_tables_results.append(result_row)
        else:
            for row_index, row in enumerate(data):
                # 判断第一列是否为图片
                first_column_value = row.get(columns[0], '') if columns else ''
                # 安全地检查第一列是否为图片
                is_first_column_image = False
                if isinstance(first_column_value, str):
                    is_first_column_image = first_column_value.startswith('![](') and 'http' in first_column_value
                elif first_column_value is not None:
                    # 对于非字符串类型，转换为字符串再检查
                    first_column_str = str(first_column_value)
                    is_first_column_image = first_column_str.startswith('![](') and 'http' in first_column_str

                # 确定问题对象
                if is_first_column_image and len(columns) > 1:
                    question_object = row.get(columns[1], '')
                else:
                    question_object = first_column_value

                # 清理问题对象中的图片标记
                if isinstance(question_object, str):
                    question_object = re.sub(r'!\[.*?\]\(.*?\)', '', question_object).strip()
                elif question_object is not None:
                    question_object = str(question_object)
                else:
                    question_object = ""

                # 提取当前行的图片 URL
                current_row_images = []
                for col_name in columns:
                    cell_value = row.get(col_name, '')
                    # 安全地检查是否为图片
                    if isinstance(cell_value, str):
                        if cell_value.startswith('![](') and 'http' in cell_value:
                            # 提取图片URL
                            match = re.search(r'!\[.*?\]\((.*?)\)', cell_value)
                            if match:
                                current_row_images.append(match.group(1))
                    elif cell_value is not None:
                        # 对于非字符串类型，转换为字符串再检查
                        cell_str = str(cell_value)
                        if cell_str.startswith('![](') and 'http' in cell_str:
                            match = re.search(r'!\[.*?\]\((.*?)\)', cell_str)
                            if match:
                                current_row_images.append(match.group(1))

                current_row_images = ','.join(current_row_images)

                # 为每一列生成问题
                start_col = 2 if is_first_column_image else 1  # 从第三列或第二列开始

                for col_index in range(start_col, len(columns)):
                    if col_index >= len(columns):
                        continue

                    col_key = columns[col_index]
                    cell_value = row.get(col_key, '')

                    # 清理列名和单元格值
                    clean_column_name = str(col_key)
                    if isinstance(cell_value, str):
                        clean_cell_value = re.sub(r'!\[.*?\]\(.*?\)', '', cell_value).strip()
                    elif cell_value is not None:
                        clean_cell_value = str(cell_value)
                    else:
                        clean_cell_value = ""

                    # 生成标准问题
                    if question_object:
                        standard_question = f"{question_object}的{clean_column_name}是什么？"
                    else:
                        standard_question = f"{clean_column_name}是什么？"

                    result_row = {
                        'chunk_id': chunk_id,
                        'header': header,
                        'content_type': 'html_table',
                        'content': str(row),
                        '标准问题': standard_question,
                        '发散问题': '',
                        '客服答案': clean_cell_value,
                        '图片': current_row_images  # 当前行的图片URL
                    }
                    html_tables_results.append(result_row)
    return html_tables_results


def generate_tables_questions(chunk_id, header, tables):
    tables_results = []

    for table in tables:
        header_line = table.get('header', '')
        separator_line = table.get('separator', '')
        rows = table.get('rows', [])

        # 解析表头获取列名
        if header_line:
            columns = [col.strip() for col in header_line.split('|') if col.strip()]
        else:
            continue

        # 确保有足够的列
        if len(columns) < 2:  # 至少需要2列才能生成有意义的问题
            continue

        # 处理每一行数据
        for row_line in rows:
            # 解析行数据
            row_data = [cell.strip() for cell in row_line.split('|') if cell.strip()]

            # 确保行数据不为空
            if not row_data:
                continue

            # 提取当前行的图片URL
            current_row_images = []
            for cell in row_data:
                # 安全地提取图片URL
                if cell and isinstance(cell, str):
                    matches = re.findall(r'!\[.*?\]\((.*?)\)', cell)
                    current_row_images.extend(matches)

            current_row_images = ','.join(current_row_images)

            # 判断第一列是否为图片
            first_column_value = row_data[0] if row_data else ''
            is_first_column_image = False
            if first_column_value and isinstance(first_column_value, str):
                is_first_column_image = bool(re.search(r'!\[.*?\]\(.*?\)', first_column_value))

            # 确定问题对象
            question_object = ""
            if is_first_column_image and len(row_data) > 1:
                question_object = row_data[1]  # 第二列为问题对象
            else:
                question_object = first_column_value

            # 清理问题对象中的图片标记
            if question_object and isinstance(question_object, str):
                question_object = re.sub(r'!\[.*?\]\(.*?\)', '', question_object).strip()
            elif question_object is not None:
                question_object = str(question_object).strip()
            else:
                question_object = ""

            # 为后面的每一列生成问题
            start_col = 2 if is_first_column_image else 1  # 从第三列或第二列开始

            # 确保start_col不超过数据范围
            if start_col >= len(row_data):
                continue

            for col_index in range(start_col, len(row_data)):
                if col_index >= len(columns):
                    continue

                column_name = columns[col_index]
                cell_value = row_data[col_index] if col_index < len(row_data) else ''

                # 清理列名和单元格值中的图片标记
                clean_column_name = ""
                if column_name and isinstance(column_name, str):
                    clean_column_name = re.sub(r'!\[.*?\]\(.*?\)', '', column_name).strip()
                elif column_name is not None:
                    clean_column_name = str(column_name).strip()
                else:
                    clean_column_name = ""

                clean_cell_value = ""
                if cell_value and isinstance(cell_value, str):
                    clean_cell_value = re.sub(r'!\[.*?\]\(.*?\)', '', cell_value).strip()
                elif cell_value is not None:
                    clean_cell_value = str(cell_value).strip()
                else:
                    clean_cell_value = ""

                # 跳过空的列名
                if not clean_column_name:
                    continue

                # 生成标准问题
                if question_object:
                    standard_question = f"{question_object}的{clean_column_name}是什么？"
                else:
                    standard_question = f"{clean_column_name}是什么？"

                result_row = {
                    'chunk_id': chunk_id,
                    'header': header,
                    'content_type': 'table',
                    'content': str(row_line),
                    '标准问题': standard_question,
                    '发散问题': '',
                    '客服答案': clean_cell_value,
                    '图片': current_row_images  # 当前行的图片URL
                }
                tables_results.append(result_row)

    return tables_results


# 主处理函数
def process_markdown_chunks(json_file_path, output_excel_path, spark_appid, spark_apikey, spark_apisecret):
    """
    处理Markdown分块并生成问答对

    Args:
        json_file_path: 输入的JSON文件路径
        output_excel_path: 输出的Excel文件路径
        spark_appid: 星火大模型APPID
        spark_apikey: 星火大模型APIKey
        spark_apisecret: 星火大模型APISecret
    """

    # 读取JSON文件
    with open(json_file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    chunks = data.get('chunks', [])
    print(f"总共读取到 {len(chunks)} 个分块")

    # 存储结果
    results = []
    processed_count = 0
    empty_count = 0

    for chunk in chunks:
        try:
            chunk_id = chunk.get('chunk_id', '')
            header = chunk.get('header', '')
            content = chunk.get('content', '')
            detailed_content = chunk.get('detailed_content', '')
            texts = detailed_content.get('texts', '')
            if not texts:
                texts = texts
            else:
                texts = texts[0].get('content', '')
            images = detailed_content.get('images', '')
            if not images:
                image_urls = ','.join(images)
            else:
                image_urls = []
                for image in images:
                    image_url = image.get('image_url', '')
                    image_urls.append(image_url)
                image_urls = ','.join(image_urls)
            tables = detailed_content.get('tables', '')
            html_tables = detailed_content.get('html_tables', '')
            content_types = detailed_content.get('content_types', '')
            content_types = content_types[0].get('types', '')

            print(f"处理分块: {chunk_id} - {header} - 类型: {content_types}")

            # 跳过empty类型
            if not content_types:
                print(f"  跳过empty类型分块")
                empty_count += 1
                continue

            # 检查是否包含text或table
            if 'text' in content_types:
                print(f"  处理text内容，长度: {len(texts)}")

                # 生成问答对
                generator = SparkQuestionGenerator(spark_appid, spark_apikey, spark_apisecret)
                text_qa_pairs = generator.generate_text_questions(texts, header)

                # 处理文本问答对
                if text_qa_pairs and isinstance(text_qa_pairs, dict):
                    for qa_pair in text_qa_pairs['qa_pairs']:
                        processed_count += 1
                        standard_question = qa_pair.get('standard_question', '')
                        extended_question = qa_pair.get('extended_question', [])
                        service_answer = qa_pair.get('service_answer', '')

                        # 为每个扩展问题创建一行记录
                        for i, ext_question in enumerate(extended_question):
                            result_row = {
                                'chunk_id': chunk_id,
                                'header': header,
                                'content_type': 'text',
                                'content': texts[:500] + "..." if len(texts) > 500 else texts,
                                '标准问题': standard_question,
                                '发散问题': ext_question,
                                '客服答案': service_answer,
                                '图片': image_urls
                            }
                            results.append(result_row)

                        # 如果没有扩展问题，至少创建一行标准问题
                        if not extended_question:
                            result_row = {
                                'chunk_id': chunk_id,
                                'header': header,
                                'content_type': 'text',
                                'content': texts[:500] + "..." if len(texts) > 500 else texts,
                                '标准问题': standard_question,
                                '发散问题': '',
                                '客服答案': service_answer,
                                '图片': image_urls
                            }
                            results.append(result_row)

                # 添加延迟，避免请求过于频繁
                time.sleep(1)

            if content_types == 'images':
                result_row = {
                    'chunk_id': chunk_id,
                    'header': header,
                    'content_type': 'image',
                    'content': image_urls,
                    '标准问题': header+'是什么？',
                    '发散问题': '',
                    '客服答案': image_urls,
                    '图片': image_urls
                }
                results.append(result_row)
                print(result_row)

            if 'tables' in content_types:
                tables_results = generate_tables_questions(chunk_id, header, tables)
                for tables_result in tables_results:
                    results.append(tables_result)

            if 'html_tables' in content_types:
                html_tables_results = generate_html_tables_questions(chunk_id, header, html_tables)
                for html_tables_result in html_tables_results:
                    results.append(html_tables_result)
            #
            # else:
            #     print(f"  跳过非text类型: {content_types}")

        except Exception as e:
            print(f"处理出现错误: {e}")
            break

    # 保存到 Excel
    if results:
        df = pd.DataFrame(results)
        print(df)

        # 设置列顺序
        columns_order = [
            'chunk_id', 'header', 'content',
            '标准问题', '发散问题', '客服答案','图片'
        ]
        df = df[columns_order]

        # 保存Excel
        df.to_excel(output_excel_path, index=False, engine='openpyxl')
        print(f"\n处理完成！")
        print(f"总处理分块: {len(chunks)}")
        print(f"跳过empty分块: {empty_count}")
        print(f"成功生成问答对: {processed_count}")
        print(f"结果已保存到: {output_excel_path}")
    else:
        print("没有生成任何问答对")


# 简化版本（如果内容太长可以分批处理）
def process_with_content_limit(json_file_path, output_excel_path, spark_appid, spark_apikey, spark_apisecret,
                               max_chunks=None):
    """处理内容，可限制处理的分块数量"""

    with open(json_file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    chunks = data.get('chunks', [])

    if max_chunks:
        # chunks = chunks[:max_chunks]
        chunks = chunks[:]
        # print(f"限制处理前 {max_chunks} 个分块")

    # 创建一个修改后的数据对象
    modified_data = {'chunks': chunks}
    temp_json_path = 'temp_processing.json'

    with open(temp_json_path, 'w', encoding='utf-8') as f:
        json.dump(modified_data, f, ensure_ascii=False, indent=2)

    # 调用处理函数
    process_markdown_chunks(temp_json_path, output_excel_path, spark_appid, spark_apikey, spark_apisecret)

    # 清理临时文件
    import os
    os.remove(temp_json_path)


# 使用示例
if __name__ == "__main__":
    JSON_FILE = "./json_files/提取自J7保用服务手册-发布日期2025年7月21日修正版2025年12月3日_chunks_new.json"
    OUTPUT_EXCEL = "./temp_excel_files/J7新说明书_保用_问答对.xlsx"

    SPARK_APPID = "17fd554e"
    SPARK_APIKEY = "f6e09b7ea35d556c60c16bc8b06822ae"
    SPARK_APISECRET = "YzQwOWQ4M2U3NzM2ODYzYzE3ODI0M2M0"

    print("开始处理 Markdown 分块并生成问答对...")

    # 先用小样验证格式，确认没问题后再把 max_chunks 改大或去掉。
    process_with_content_limit(
        JSON_FILE,
        OUTPUT_EXCEL,
        SPARK_APPID,
        SPARK_APIKEY,
        SPARK_APISECRET,
        max_chunks=5,
    )
