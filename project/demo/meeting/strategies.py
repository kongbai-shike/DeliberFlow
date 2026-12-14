"""收敛策略（Convergence Strategy）：同一张会议图，可插拔的三种"开会方式"。

设计动机对应孔丁科老师意见(2)：话题收敛模式不止一种方法，要能多方法比较、做实验量化。

- delphi    同步德尔菲：同轮互不可见，只看观察员压缩后的累计摘要（现有基线）
- free_chat 自由群聊：按顺序发言，能看到本轮前面发言者的原话（对应 AutoGen GroupChat）
- vote      投票聚合：只有一轮、完全看不到别人，直接聚合分布（对应 JEV / 群体判断）

策略只负责三件事，不碰 LLM 调用本身：
1. peers_section：每个角色能看到别人多少信息（摘要 / 原话 / 什么都看不到）；
2. mechanism：写进系统提示词的"会议机制"说明——必须和真实可见性严格一致，
   否则模型会编造"我听到了某某说"这类不存在的记忆；
3. finalize_status：轮次预算与停止判定（投票模式只跑一轮，且没有"僵局"概念）。

加新模式的成本：写一个 Strategy 子类 + 在 STRATEGIES 注册，图结构完全不用动。
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from . import prompts
from .config import AgentSpec, MeetingConfig


class Strategy:
    """收敛策略基类。默认行为就是同步德尔菲（历史基线）。"""

    id: str = "delphi"
    label: str = "同步德尔菲"
    description: str = ""
    hint: str = ""  # 一句话机制提示，前端直接展示
    peer_visibility: str = "summary"  # summary | verbatim | none
    single_round: bool = False

    # ---- 提示词层 ----

    def mechanism(self) -> str:
        """写进系统提示词的会议机制说明，必须与真实可见性一致。"""
        return prompts.MECHANISM_DELPHI

    def peers_section(
        self,
        *,
        spec: AgentSpec,
        specs: Sequence[AgentSpec],
        briefs: Mapping[str, str],
        positions: Mapping[str, str],
        convictions: Mapping[str, float],
        round_turns: Sequence[Mapping[str, Any]],
    ) -> str:
        body = prompts.format_peers(
            spec.id, specs, briefs, positions, convictions
        )
        return "【其他角色的累计观点摘要（观察员整理，不是原话）】\n" + body

    def round_note(self, round_index: int, spec: AgentSpec) -> str | None:
        """返回 None 表示用 prompts 里的默认说明。"""
        return None

    def self_history_limit(self) -> int:
        return 3

    # ---- 判定层 ----

    def finalize_status(
        self, status: str, *, consensus: float, config: MeetingConfig
    ) -> str:
        return status

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "hint": self.hint,
            "peer_visibility": self.peer_visibility,
            "single_round": self.single_round,
        }


class DelphiStrategy(Strategy):
    """M1 同步德尔菲：同轮信息隔离，靠观察员摘要跨轮传递。"""

    id = "delphi"
    label = "同步德尔菲"
    description = (
        "每轮所有人同时发言、同轮互不可见，只看到观察员压缩后的他人摘要。"
        "优点是抑制从众与发言顺序效应，适合需要独立判断的评审类会议。"
    )
    hint = (
        "同步德尔菲机制：同轮互不可见，跨轮只共享观察员摘要；"
        "共识达标会提前结束。"
    )
    peer_visibility = "summary"


class FreeChatStrategy(Strategy):
    """M2 自由群聊：按顺序发言，能看到本轮前面的人的原话。"""

    id = "free_chat"
    label = "自由群聊"
    description = (
        "按顺序发言，后发言者能看到本轮前面发言者的原话，可以直接接话、追问、反驳。"
        "优点是讨论更自然、更容易暴露真实分歧；代价是存在发言顺序效应与从众压力。"
    )
    hint = (
        "自由群聊机制：按顺序发言，能看到本轮前面发言者的原话；"
        "从众与发言顺序效应是这种模式的主要风险。"
    )
    peer_visibility = "verbatim"

    def mechanism(self) -> str:
        return prompts.MECHANISM_FREE_CHAT

    def peers_section(
        self,
        *,
        spec: AgentSpec,
        specs: Sequence[AgentSpec],
        briefs: Mapping[str, str],
        positions: Mapping[str, str],
        convictions: Mapping[str, float],
        round_turns: Sequence[Mapping[str, Any]],
    ) -> str:
        verbatim = {
            str(turn.get("agent")): str(turn.get("speech") or "")
            for turn in round_turns
        }
        body = prompts.format_peers(
            spec.id, specs, briefs, positions, convictions, verbatim=verbatim
        )
        return (
            "【其他角色（本轮已发言者的原话 + 未发言者的累计摘要）】\n" + body
        )

    def round_note(self, round_index: int, spec: AgentSpec) -> str | None:
        if round_index <= 0:
            return (
                "这是开场轮（自由群聊）：你排在第一个发言，还没有人说过话。"
                "请先给出你作为独立角色的判断，不要先猜别人会怎么说。"
            )
        return (
            "这是自由群聊轮：你可以直接回应、追问或反驳前面发言的人，"
            "也可以带来新证据；但每次发言仍要落到「选哪个方案、为什么、什么条件」。"
        )

    def self_history_limit(self) -> int:
        return 2


class VoteStrategy(Strategy):
    """M3 投票聚合：只有一轮、无任何交流，直接聚合各角色分布。"""

    id = "vote"
    label = "投票聚合"
    description = (
        "没有辩论环节：所有角色在看不到彼此任何信息的情况下各投一次，"
        "直接聚合分布作为群体结论。作为「交流到底有没有用」的对照基线。"
    )
    hint = (
        "投票聚合机制：只有一次表态，没有任何讨论；"
        "用来对照「讨论到底带来了多少改变」。"
    )
    peer_visibility = "none"
    single_round = True

    def mechanism(self) -> str:
        return prompts.MECHANISM_VOTE

    def peers_section(
        self,
        *,
        spec: AgentSpec,
        specs: Sequence[AgentSpec],
        briefs: Mapping[str, str],
        positions: Mapping[str, str],
        convictions: Mapping[str, float],
        round_turns: Sequence[Mapping[str, Any]],
    ) -> str:
        return (
            "【其他角色】\n"
            "- （投票模式：你看不到任何其他人的观点，也没有观察员摘要。"
            "请独立判断，不要猜测别人怎么投。）"
        )

    def round_note(self, round_index: int, spec: AgentSpec) -> str | None:
        return (
            "这是唯一一次表态：没有下一轮，也没有讨论。"
            "请直接给出你的方案选择与分布，并把支持它的关键前提写清楚。"
        )

    def self_history_limit(self) -> int:
        return 0

    def finalize_status(
        self, status: str, *, consensus: float, config: MeetingConfig
    ) -> str:
        # 单轮是投票模式的设计，不是"跑满了轮数上限"——因此把
        # max_rounds 也一并改写为按阈值判定的结果。
        if status not in ("continue", "max_rounds"):
            return status
        return "converged" if consensus >= config.consensus_threshold else "voted"


STRATEGIES: dict[str, Strategy] = {
    DelphiStrategy.id: DelphiStrategy(),
    FreeChatStrategy.id: FreeChatStrategy(),
    VoteStrategy.id: VoteStrategy(),
}

DEFAULT_MODE = DelphiStrategy.id


def get_strategy(mode: str | None) -> Strategy:
    """未知模式回退到德尔菲，保证旧存档/旧请求仍能跑。"""
    return STRATEGIES.get(str(mode or DEFAULT_MODE).strip(), STRATEGIES[DEFAULT_MODE])


def strategy_catalog() -> list[dict[str, Any]]:
    return [strategy.to_dict() for strategy in STRATEGIES.values()]
