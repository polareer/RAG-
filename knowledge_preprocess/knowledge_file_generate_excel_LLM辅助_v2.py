# -*- coding=utf-8 -*-
# @Time: 2025/10/11 15:14
# @Author: 邱楠
# @File: knowledge_file_generate_excel_保养.py
# @Software: PyCharm

import json
import pandas as pd
import re
import uuid


def clean_text(text):
    """清理文本，移除多余空格和换行"""
    if pd.isna(text):
        return ""
    return str(text).strip().replace('\n', ' ').replace('\r', '')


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
            clean_key = str(key).replace('\n', '').strip()
            clean_value = clean_text(value)
            content_dict[clean_key] = clean_value
    
    return content_dict


def generate_qa_pairs(row):
    """
    根据行数据生成问答对（固定逻辑，不使用大模型）
    
    Args:
        row: 行数据字典
        
    Returns:
        list: 包含问答对的列表
    """
    qa_results = []
    
    # 提取关键信息
    fault_name = clean_text(row.get("故障名称", ""))
    fault_code = clean_text(row.get("维修故障码", ""))
    fault_archive = clean_text(row.get("故障归档", ""))
    fault_description = clean_text(row.get("故障描述", ""))
    fault_reason = clean_text(row.get("故障原因", ""))
    repair_advice = clean_text(row.get("维修指导意见", ""))
    img_link = clean_text(row.get("图片链接", ""))
    
    # 生成header_info
    header_info = ""
    if fault_name and fault_code:
        header_info = f"{fault_name}({fault_code})"
    elif fault_name:
        header_info = fault_name
    elif fault_code:
        header_info = f"故障码({fault_code})"
    else:
        header_info = "未知故障"
    
    # 生成标准问题
    standard_question = f"{header_info}的故障原因是什么？维修指导意见是什么？"
    
    # 生成发散问题（固定模板）
    extended_question = f""
    
    # 生成客服答案（固定模板）
    answer_parts = []
    
    if header_info:
        answer_parts.append(f"{header_info}")
        
        if fault_description:
            answer_parts.append(f"即{fault_description}")
            
        if fault_archive and fault_archive != fault_description:
            answer_parts.append(f"{fault_archive}")
    
    # 添加故障原因部分
    if fault_reason:
        # 处理故障原因中的编号格式（如1、2、3或1. 2. 3.等）
        reason_text = fault_reason
        
        # 如果故障原因已经有序号，保持原样
        if any(marker in reason_text for marker in ['1、', '1.', '①', '一、']):
            answer_parts.append(f"故障原因是：{reason_text}")
        else:
            # 尝试分割不同的原因
            reasons = re.split(r'[；;。，,]', reason_text)
            reasons = [r.strip() for r in reasons if r.strip()]
            
            if len(reasons) > 1:
                formatted_reasons = []
                for i, reason in enumerate(reasons, 1):
                    formatted_reasons.append(f"{i}、{reason}")
                answer_parts.append(f"故障原因是：{'；'.join(formatted_reasons)}")
            else:
                answer_parts.append(f"故障原因是：{reason_text}")
    else:
        answer_parts.append("故障原因：暂无具体信息")
    
    # 添加维修指导意见部分
    if repair_advice:
        # 处理维修指导意见中的编号格式
        repair_text = repair_advice
        
        # 如果指导意见已经有序号，保持原样
        if any(marker in repair_text for marker in ['1、', '1.', '①', '一、']):
            answer_parts.append(f"维修指导意见是：{repair_text}")
        else:
            # 尝试分割不同的步骤
            steps = re.split(r'[；;。]', repair_text)
            steps = [s.strip() for s in steps if s.strip()]
            
            if len(steps) > 1:
                formatted_steps = []
                for i, step in enumerate(steps, 1):
                    formatted_steps.append(f"{i}、{step}")
                answer_parts.append(f"维修指导意见是：{'；'.join(formatted_steps)}")
            else:
                answer_parts.append(f"维修指导意见是：{repair_text}")
    else:
        answer_parts.append("维修指导意见：暂无具体指导")
    
    # 组合客服答案
    customer_service_answer = "。".join(answer_parts) + "。"
    
    # 清理答案中的多余句号
    customer_service_answer = re.sub(r'。{2,}', '。', customer_service_answer)
    
    # 生成问答对
    qa_pair = {
        'standard_question': standard_question,
        'extended_question': extended_question, 
        'customer_service_answer': customer_service_answer,
        'img_link': img_link if img_link and img_link != "——" else ""
    }
    qa_results.append(qa_pair)
    
    return qa_results


# 主处理函数
def process_excel_sheets(file_name, excel_file_path, output_excel_path):
    """
    处理Excel表格的多个sheet，为每一行数据生成问答对
    
    Args:
        file_name: 文件名
        excel_file_path: 输入的Excel文件路径
        output_excel_path: 输出的Excel文件路径
    """
    
    # 读取Excel文件的所有sheet
    excel_file = pd.ExcelFile(excel_file_path)
    sheet_names = excel_file.sheet_names
    print(f"总共读取到 {len(sheet_names)} 个sheet: {sheet_names}")
    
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
                
                # 处理故障原因（处理合并单元格）
                reason = row.get("故障原因", "")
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
                repair_advice = row.get("维修指导意见", "")
                if pd.isna(repair_advice) or str(repair_advice).strip() == "":
                    # 使用上一行的值
                    repair_advice = last_repair_advice
                    if repair_advice:
                        print(f"    🔄 维修指导意见使用上一行的值")
                else:
                    # 更新上一行的值
                    last_repair_advice = str(repair_advice).strip()
                    repair_advice = last_repair_advice
                
                # 更新row_data中的值
                row_data["故障原因"] = reason
                row_data["维修指导意见"] = repair_advice
                
                # 创建内容字段
                content = create_content_from_row(row_data)
                
                # 使用固定逻辑生成问答对
                qa_pairs = generate_qa_pairs(row_data)
                
                # 为每个发散问题创建单独的结果行
                for qa_pair in qa_pairs:
                    # 生成chunk_id（唯一标识符）
                    chunk_id = f"{file_name}_{sheet_name}_{index}"
                    
                    # 创建结果行
                    result_row = {
                        'chunk_id': chunk_id,
                        'header': sheet_name,
                        'content': content,
                        '标准问题': qa_pair.get('standard_question', ''),
                        '发散问题': qa_pair.get('extended_question', ''),
                        '客服答案': qa_pair.get('customer_service_answer', ''),
                        '图片': qa_pair.get('img_link', ''),
                        '文件来源': file_name,
                        'label': "故障码"  
                    }
                
                    results.append(result_row)
                    processed_rows += 1
                
                # 显示处理进度
                if (index + 1) % 10 == 0:
                    print(f"    已处理 {index + 1} 行，生成 {len(results)} 个问答对")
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
        
        # 统计信息
        print("\n统计信息:")
        print(f"有效问答对数量: {len(output_df)}")
        print(f"有图片链接的数量: {output_df['图片'].astype(bool).sum()}")
        print(f"平均答案长度: {output_df['客服答案'].str.len().mean():.1f} 字符")
    else:
        print("没有生成任何问答对")


# 使用示例
if __name__ == "__main__":
    # 配置参数
    INPUT_EXCEL = "./raw_files/J7_DL_EMS_故障码表.xlsx"
    FILE_NAME = "J7_DL_EMS_故障码表.xlsx"
    OUTPUT_EXCEL = "J7_DL_EMS_故障码_J7_问答对生成结果v2.xlsx"
    
    # 执行处理
    print("开始处理Excel并生成问答对...")
    print("=" * 50)
    print("使用固定数据处理逻辑，不调用大模型API")
    print("=" * 50)
    
    process_excel_sheets(FILE_NAME, INPUT_EXCEL, OUTPUT_EXCEL)