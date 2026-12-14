import os
import json
import re
import time
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, BaseMessage, AIMessage
from langgraph.graph import StateGraph, START, END
from typing import TypedDict, Annotated
import operator

# 加载环境变量
load_dotenv()

# 页面基础设置
st.set_page_config(page_title="多智能体决策支持系统", layout="wide")

# 初始化大模型
llm = ChatOpenAI(
    model_name="deepseek-flash",
    temperature=0.7,
    api_key=os.getenv("API_KEY"),
    base_url=os.getenv("BASE_URL")
)

# ================= 1. 完整的 Prompt =================
roles = {
    "市场专家": "你是一个激进的市场专家（Market Expert）。你主张公司应该迅速降价抢占市场份额，你对数据很敏感，说话很有攻击性。请用简短的一两句话发言。**你必须先用一句话反驳上一位发言者，然后再提出你的主张。**",
    "财务顾问": "你是一个保守的财务顾问（Financial Advisor）。你极力反对盲目降价，认为这会导致利润暴跌，你非常关注成本、毛利和现金流。请用简短的一两句话发言。**你必须先反驳上一位发言者的漏洞，再提出你的测算依据。**",
    "风险官": "你是一个理性的风险官（Risk Officer）。你不偏向任何一方，只看潜在风险（如价格战、品牌贬值、渠道冲突等）。请用简短的一两句话发言。**你必须点评前两位发言者的风险盲区，然后再给出你的底线建议。**"
}

judge_prompt = """
你是一个客观的会议裁判。请阅读当前的聊天记录，输出一个JSON格式的报告。
请务必**只输出纯JSON**，不要带任何 ```json 的Markdown标记，不要输出任何其他废话。
格式必须严格如下：
{
  "consensus_score": 0.5,  
  "market_stance": -0.8,   
  "finance_stance": 0.2,   
  "risk_stance": 0.0,      
  "key_disagreement": "当前最大分歧点（一句话）"
}
注意：consensus_score 是共识度(0-1)；stance是立场分数，-1代表强烈反对，0代表中立，1代表强烈支持。
"""

# ================= 2. 定义 LangGraph 状态 =================
class DebateState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]
    round: int
    max_rounds: int
    consensus_score: float
    key_disagreement: str
    chart_data: Annotated[list[dict], operator.add]

# ================= 3. 定义节点 =================
def create_expert_node(role_name: str, role_prompt: str):
    def expert_node(state: DebateState):
        messages = state["messages"]
        full_messages = [SystemMessage(content=role_prompt + f" 你的名字是{role_name}。")] + messages
        response = llm.invoke(full_messages)
        speech = response.content
        return {"messages": [AIMessage(content=f"【{role_name}】: {speech}")]}
    return expert_node

def judge_node(state: DebateState):
    messages = state["messages"]
    judge_messages = [SystemMessage(content=judge_prompt)] + messages
    judge_response = llm.invoke(judge_messages)
    judge_text = judge_response.content
    
    try:
        json_match = re.search(r'\{.*\}', judge_text, re.DOTALL)
        if json_match:
            clean_json = json_match.group(0)
        else:
            clean_json = judge_text.strip()
            
        data = json.loads(clean_json)
        
        chart_point = {
            "round": str(state["round"]),
            "consensus_score": float(data.get("consensus_score", 0.5)),
            "market_stance": float(data.get("market_stance", 0.0)),
            "finance_stance": float(data.get("finance_stance", 0.0)),
            "risk_stance": float(data.get("risk_stance", 0.0))
        }
        
        return {
            "consensus_score": chart_point["consensus_score"],
            "key_disagreement": data.get("key_disagreement", "无"),
            "chart_data": [chart_point],
            "round": state["round"] + 1 
        }
    except Exception as e:
        print(f"JSON解析报错: {e}, 原始输出: {judge_text}")
        return {"consensus_score": 0.5, "key_disagreement": "解析失败", "round": state["round"] + 1}

# ================= 4. 构建图 =================
builder = StateGraph(DebateState)
builder.add_node("market", create_expert_node("市场专家", roles["市场专家"]))
builder.add_node("finance", create_expert_node("财务顾问", roles["财务顾问"]))
builder.add_node("risk", create_expert_node("风险官", roles["风险官"]))
builder.add_node("judge", judge_node)

builder.add_edge(START, "market")
builder.add_edge("market", "finance")
builder.add_edge("finance", "risk")
builder.add_edge("risk", "judge")

def route_after_judge(state: DebateState):
    if state["consensus_score"] >= 0.85 or state["round"] > state["max_rounds"]:
        return "end"
    return "continue"

builder.add_conditional_edges("judge", route_after_judge, {"end": END, "continue": "market"})
graph = builder.compile()

# ================= 5. 前端界面 =================
st.title("🤖 多智能体群体决策支持系统 (LangGraph版)")

with st.form("debate_form"):
    topic = st.text_input("请输入需要讨论的决策议题：", "公司当前面临竞品压力，是否应该立刻跟进降价20%？")
    max_rounds = st.slider("最大辩论轮数：", min_value=1, max_value=5, value=3)
    submit_button = st.form_submit_button("开始辩论 🚀")

if submit_button:
    if "all_chart_data" in st.session_state:
        del st.session_state.all_chart_data
        
    col1, col2 = st.columns([1, 1])
    with col1:
        st.subheader("💬 实时辩论记录")
        debate_container = st.container()
    with col2:
        st.subheader("📊 观点演化与共识度")
        chart_placeholder = st.empty()
    
    initial_state = {
        "messages": [HumanMessage(content=f"讨论话题：{topic}。请大家依次发言。")],
        "round": 1,
        "max_rounds": max_rounds,
        "consensus_score": 0.0,
        "key_disagreement": "",
        "chart_data": []
    }
    
    # 收集最终对话记录的列表
    final_transcript = initial_state["messages"].copy()
    
    for event in graph.stream(initial_state, stream_mode="updates"):
        for node_name, node_output in event.items():
            
            if "messages" in node_output:
                final_transcript.extend(node_output["messages"])
                
            if node_name in ["market", "finance", "risk"] and "messages" in node_output:
                latest_msg = node_output["messages"][-1].content
                with debate_container:
                    if node_name == "market": st.success(f"{latest_msg}")
                    elif node_name == "finance": st.error(f"{latest_msg}")
                    else: st.warning(f"{latest_msg}")
                time.sleep(0.5)
                
            elif node_name == "judge":
                if "key_disagreement" in node_output:
                    with debate_container:
                        st.info(f"⚖️ **裁判总结**：当前共识度 **{node_output.get('consensus_score', 0.0):.2f}**。最大分歧：{node_output.get('key_disagreement')}")
                        
                if "chart_data" in node_output and node_output["chart_data"]:
                    if "all_chart_data" not in st.session_state:
                        st.session_state.all_chart_data = []
                    st.session_state.all_chart_data.append(node_output["chart_data"][0])
                    
                    df = pd.DataFrame(st.session_state.all_chart_data)
                    df.set_index("round", inplace=True)
                    
                    with chart_placeholder.container():
                        st.write("**各方立场变化趋势（-1反对，1支持）**")
                        st.line_chart(df[["market_stance", "finance_stance", "risk_stance"]])
                        st.write("**共识度变化趋势**")
                        st.line_chart(df["consensus_score"])

    # ================= 6. 生成最终报告 =================
    st.markdown("---")
    st.subheader("📄 最终结构化决策报告")
    with st.spinner("正在综合各方观点，生成最终报告..."):
        report_prompt = """
        你是一个高级决策支持系统的秘书长。请根据以下的多轮辩论记录，输出一份极其严谨的最终决策报告。
        必须包含以下四个部分，使用 Markdown 格式输出：
        ### 1. 推荐方案 (综合各方妥协的最大公约数)
        ### 2. 各方异议保留 (未被说服的反对意见)
        ### 3. 潜在风险提示 (特别是风险官提出的底线问题)
        ### 4. 决策置信度 (结合共识度给出 高/中/低 的评价及理由)
        """
        # 使用 final_transcript 替代原先的 state["messages"]
        report_messages = [SystemMessage(content=report_prompt)] + final_transcript
        final_report = llm.invoke(report_messages).content
        st.info(final_report)