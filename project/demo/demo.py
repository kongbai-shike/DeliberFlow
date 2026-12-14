import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
import json

load_dotenv()

_API_KEY = os.getenv("API_KEY")
_BASE_URL = os.getenv("BASE_URL")

llm = ChatOpenAI(model_name="deepseek-flash",temperature=0.7, api_key=_API_KEY, base_url=_BASE_URL)

roles = {
    "市场专家": "你是一个激进的市场专家，主张公司应该迅速降价抢占市场份额，你对数据很敏感，说话很有攻击性。",
    "财务顾问": "你是一个保守的财务顾问，极力反对降价，认为这会导致利润暴跌，你关注成本和现金流。",
    "风险控制官": "你是一个理性的风险官，你不偏向任何一方，只看潜在风险（如价格战、品牌贬值等），并在必要时提出警告。"
}

judge_prompt = """
你是一个客观的会议裁判。请阅读当前的聊天记录，输出一个JSON格式的报告，不要输出任何其他废话。
格式如下：
{
  "consensus_score": 0.5,  // 共识度，0到1之间的小数，越大代表越趋于一致
  "market_stance": -0.8,   // 市场专家的立场，-1代表强烈反对，1代表强烈支持
  "finance_stance": 0.2,   // 财务顾问的立场
  "risk_stance": 0.0,      // 风险官的立场
  "key_disagreement": "当前最大分歧点（一句话）"
}
"""

topic = "公司当前面临竞品压力，是否应该立刻跟进降价20%？"

chat_history = [HumanMessage(content=f"讨论话题：{topic}。请大家依次发言。")]

print(f"=== 辩论开始：{topic} ===\n")

for round_num in range(1, 3):
    print(f"\n--- 第 {round_num} 轮 ---")
    
    for role_name, role_prompt in roles.items():
        # 把系统提示词和当前的聊天记录拼在一起
        messages = [
            SystemMessage(content=role_prompt + f" 你的名字是{role_name}。请用简短的一两句话发言。")
        ] + chat_history
        
        # 让大模型生成发言
        response = llm.invoke(messages)
        speech = response.content
        
        # 打印发言，并存入聊天记录
        print(f"\n【{role_name}】: {speech}")
        chat_history.append(HumanMessage(content=f"【{role_name}】: {speech}"))

    judge_messages = [SystemMessage(content=judge_prompt)] + chat_history
    judge_response = llm.invoke(judge_messages)
    print(f"\n[裁判数据提取] {judge_response.content}")
