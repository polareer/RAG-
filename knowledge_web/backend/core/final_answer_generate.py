import os
import time
# 安装 SDK: pip install 'volcengine-python-sdk[ark]'
from volcenginesdkarkruntime import Ark

# 豆包大模型调用类（替代原星火大模型调用类）
class DoubaoAnswerGenerator:
    def __init__(self, api_key="8161e3a4-7864-4133-88dc-1d92215466ec", base_url="https://ark.cn-beijing.volces.com/api/v3", model_id="doubao-seed-1-6-251015"):
        # 初始化豆包模型客户端
        self.client = Ark(
            base_url=base_url,
            api_key=api_key if api_key else os.getenv('ARK_API_KEY'),  # 优先传入，否则从环境变量获取
        )
        self.model_id = model_id  # 豆包模型ID，可根据实际需求替换
        self.message_history = []  # 保留历史消息属性，保持接口一致性

    def generate_final_answer(self, query, qa_contents):
        # print(f"qa_contents: {qa_contents}")
        """生成最终答案（保留原业务逻辑，仅替换模型调用方式）"""
        prompt = f"""
        你是一位专业的客服专家，请基于提供的参考段落回答用户的问题。请严格遵循以下要求：

        【任务要求】
        1. 知识范围限制：回答必须严格依托【参考段落】内容，严禁超出段落信息边界，不添加任何个人观点、猜测或外部知识。
        2. 回答完整性：尽可能全面回应用户问题；若【参考段落】中无对应信息，需如实告知用户“暂无相关信息可提供”，不回避、不误导。
        3. 客服专业性：语言正式得体、清晰易懂，符合客服沟通场景，避免口语化、生硬表述，同时保证信息准确无误。
        4. 结构优化：若回答内容包含多条信息（如分点原因、步骤等），需采用分点形式呈现，提升阅读便捷性.

        【参考段落】
        {qa_contents}

        【用户问题】
        {query}

        【回答格式】
        请严格按照以下固定格式生成回答，不得擅自调整结构：
        【答案正文】
        （此处填写针对用户问题的具体回复，按需分点，语言简洁专业）
        """
        # 最多尝试3次
        for attempt in range(3):
            try:
                final_answer = self._send_request(prompt)
                if final_answer:
                    return final_answer
                time.sleep(2)  # 重试前等待2秒
            except Exception as e:
                print(f"第{attempt + 1}次尝试失败: {e}")
                time.sleep(2)

        return "暂未生成答案，点击查询进行重试"

    def _send_request(self, prompt):
        """发送请求到豆包模型并获取响应（替换原星火的websocket调用）"""
        # 调用豆包模型的chat completions接口
        completion = self.client.chat.completions.create(
            model=self.model_id,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,  # 保持原星火的温度参数
            max_tokens=2048   # 保持原星火的最大token数
        )
        # 提取模型返回的内容
        return completion.choices[0].message.content


# 测试示例（使用时请配置环境变量ARK_API_KEY或直接传入api_key）
if __name__ == "__main__":
    # 初始化豆包生成器
    doubao_generator = DoubaoAnswerGenerator(
        # api_key="你的火山方舟API Key",  # 也可直接传入，替代环境变量
        model_id="doubao-seed-1-6-251015"  # 豆包模型ID，可根据实际更新
    )
    # 参考段落（即之前对话中的故障信息）
    qa_content = """'67', '故障名称': '尿素压力传感器信号电压超出上限值', '图片链接': 'https://img.remit.ee/api/file/BQACAgUAAyEGAASHRsPbAAEHHoVpFToLhaTF1vNi4Mm8gakDEhwWcwACC2wAAuMZqVSDnfm7JDrmtjYE.png,https://img.remit.ee/api/file/BQACAgUAAyEGAASHRsPbAAELha1pJASgW0eHGsmez8xG2K1uzfVY-AACazYAAtIbIFU-XopEmD4VKjYE.png', '维修故障码': 'P204A12', '故障归档': '当天停驶后处理', '故障描述': '尿素压力信号故障', '故障原因': '1、尿素压力传感器故障； 2、尿素压力传感器信号对高电平短路； 3、线束接错； 4、传感器地线开路；', '维修指导意见': '1、检查传感器接插件端子是否腐蚀、损坏； 2、检查传感器接插件是否松脱； 3、检查传感器是否线束开路、线束间短路； 4、检查传感器是否损坏'"""
    # 用户问题
    user_query = "P204A12的故障原因是什么？"
    # 生成答案
    answer = doubao_generator.generate_final_answer(user_query, qa_content)
    print("生成的回答：\n", answer)