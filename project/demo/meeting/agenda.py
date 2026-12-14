"""议程模板（Agenda Template）：把"会议怎么组织"从一句模式说明，升级成有阶段的结构。

设计动机对应孔丁科老师意见(3)：
「典型群体讨论场景，比如产品头脑风暴、设计评审等等，都会有不同的会议组织方式和收敛方式，
  论文里可做案例，工程上可以做模板，增加毕设的工作量和完成度。」

三种收敛模式回答的是「谁能看到谁」（信息可见性），议程模板回答的是「现在该干什么」。
同一套 Agent、同一张图，阶段不同，要求就不同：

- 发散阶段：不要求选方案，要求每人给出至少一个具体做法与前提；
- 质询阶段：必须指名回应某人的论据，不许重复自己的立场；
- 收敛阶段：必须落到「选哪个方案 + 什么条件下会改主意」。

如果不分阶段，模型会从第一轮就直接选方案（实测就是这样），
"头脑风暴"退化成"三个人各自表个态"——这是把场景模板做深的关键一步。

参考：AgendaFlow（Findings of EMNLP 2026）发现会议级组织（阶段 + 主持人 + 共享产物 + 完成检查）
带来的收益大于角色多样性本身。本模块是它的极简实现：只有阶段，没有共享产物检查。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence


@dataclass(frozen=True)
class AgendaStage:
    """一个会议阶段。rounds 是建议轮数，不是硬约束（收敛了会提前结束）。"""

    id: str
    name: str
    goal: str
    rounds: int = 1
    # 阶段对发言的硬要求，直接拼进提示词；空字符串表示不加额外要求
    requirement: str = ""
    # 是否鼓励提出候选做法（发散阶段为 True，观察员会把它们归类成想法清单）
    diverge: bool = False
    # 给主持人的阶段说明（主持人模式下用；其他模式忽略）
    host_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "goal": self.goal,
            "rounds": self.rounds,
            "requirement": self.requirement,
            "diverge": self.diverge,
            "host_note": self.host_note,
        }


@dataclass(frozen=True)
class AgendaPlan:
    """一套完整议程。"""

    id: str
    name: str
    stages: tuple[AgendaStage, ...] = field(default_factory=tuple)

    def total_rounds(self) -> int:
        return sum(stage.rounds for stage in self.stages)

    def stage_at(self, round_index: int) -> AgendaStage:
        """按累计轮数定位阶段；超出范围时停在最后一个阶段。"""
        if not self.stages:
            raise ValueError(f"议程 {self.id} 没有阶段")
        cursor = 0
        for stage in self.stages:
            cursor += max(1, stage.rounds)
            if round_index < cursor:
                return stage
        return self.stages[-1]

    def index_at(self, round_index: int) -> int:
        cursor = 0
        for position, stage in enumerate(self.stages):
            cursor += max(1, stage.rounds)
            if round_index < cursor:
                return position
        return len(self.stages) - 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "total_rounds": self.total_rounds(),
            "stages": [stage.to_dict() for stage in self.stages],
        }


# ---- 三个典型场景各一套议程 ----------------------------------------------

AGENDA_BRAINSTORM = AgendaPlan(
    id="brainstorm",
    name="头脑风暴：发散 → 归类 → 收敛",
    stages=(
        AgendaStage(
            id="diverge",
            name="发散",
            goal="先把可能性铺开：每人给出至少两个具体做法，并说明各自成立的前提。",
            rounds=2,
            requirement=(
                "本阶段不要急着选方案。请给出至少两个具体做法（可以是同一方案下的不同执行路径），"
                "每个做法写清楚：它靠什么成立、需要什么前提、失败的早期信号是什么。"
                "把它们写进 proposal 字段，多条用「；」分隔。"
            ),
            diverge=True,
            host_note="让每个人都把想法说出来，不要过早收敛，不要让别人重复已经说过的做法。",
        ),
        AgendaStage(
            id="cluster",
            name="归类",
            goal="把散落的做法归成几类，指出哪两类其实是一回事、哪两类是真冲突。",
            rounds=1,
            requirement=(
                "本阶段做归类，不要新增做法。请指出：哪些做法其实在解决同一个问题、"
                "哪两个做法互相排斥不能同时做、你愿意合并哪一条。"
            ),
            host_note="逼大家做归类：合并重复项，点出真正互斥的选择。",
        ),
        AgendaStage(
            id="converge",
            name="收敛",
            goal="在给定方案里做出选择，并写清楚什么条件下会改主意。",
            rounds=2,
            requirement=(
                "本阶段必须落到选择：position 从给定方案里选一个，"
                "并写清楚「什么条件下你会改主意」（concession 或 speech 里说）。"
            ),
            host_note="必须收敛：要求每个人明确表态，并说出改主意的条件。",
        ),
    ),
)

AGENDA_REVIEW = AgendaPlan(
    id="review",
    name="设计评审：独立评审 → 逐条质询 → 定稿",
    stages=(
        AgendaStage(
            id="independent",
            name="独立评审",
            goal="各自独立给出评审结论与主要风险，不要参考别人的意见。",
            rounds=1,
            requirement=(
                "本阶段是独立评审：只依据方案本身和你的职责给结论，"
                "列出你认为最该被否决的一条理由，以及一条可以接受的补救措施。"
            ),
            host_note="保持独立，先不要交叉讨论；每人只给结论 + 一条否决理由 + 一条补救措施。",
        ),
        AgendaStage(
            id="challenge",
            name="逐条质询",
            goal="针对别人提出的否决理由逐条回应：接受、驳回还是要求补充证据。",
            rounds=2,
            requirement=(
                "本阶段必须点名回应至少一个别人提出的否决理由（responds_to 写角色名），"
                "并明确表态：接受 / 驳回 / 要求补充证据。不接受空泛的「我同意大家」。"
            ),
            host_note="安排交叉质询：每个人都要回应别人的否决理由，不许各说各话。",
        ),
        AgendaStage(
            id="finalize",
            name="定稿",
            goal="给出评审结论，并保留仍然成立的反对意见。",
            rounds=1,
            requirement=(
                "本阶段给最终评审结论：通过 / 有条件通过 / 不通过，"
                "并把仍然成立的反对意见明确写出来（不要为了显得一致而删掉）。"
            ),
            host_note="收口：明确结论，并确保少数派意见被写进记录。",
        ),
    ),
)

AGENDA_NEGOTIATION = AgendaPlan(
    id="negotiation",
    name="决策谈判：立场陈述 → 交叉质询 → 条件谈判 → 裁定",
    stages=(
        AgendaStage(
            id="stance",
            name="立场陈述",
            goal="各自给出初始立场与最关键的一条依据。",
            rounds=1,
            requirement="本阶段只给立场和最关键的**一条**依据，不要展开成清单。",
            host_note="每人一句话立场 + 一条最关键依据。",
        ),
        AgendaStage(
            id="cross_exam",
            name="交叉质询",
            goal="找出对方依据里最脆弱的一环，并要求可验证的证据。",
            rounds=2,
            requirement=(
                "本阶段不要重复自己的立场。请指出别人依据里最脆弱的一环（点名），"
                "并说明需要什么数据才能证实或推翻它。"
            ),
            host_note="把质询对准论据而不是结论：谁的数字是假设，谁能给出验证方式。",
        ),
        AgendaStage(
            id="bargain",
            name="条件谈判",
            goal="用条件换条件：我接受你的方案，但需要这几个前置条件。",
            rounds=2,
            requirement=(
                "本阶段做条件交换：如果你接受某个方案，必须同时给出你要求的前置条件"
                "（阈值、时限、责任人、止损线），写进 speech。"
            ),
            host_note="推动条件交换：让让步带上具体条件，而不是口头同意。",
        ),
        AgendaStage(
            id="rule",
            name="裁定",
            goal="形成可执行的会议结论，或明确写出无法决策的原因。",
            rounds=1,
            requirement=(
                "本阶段必须给出可执行结论：选哪个方案、谁负责、什么时间点、什么条件下翻案。"
                "如果确实无法决策，就明确写出缺哪一项信息，不要假装达成一致。"
            ),
            host_note="裁定：要么给出可执行结论，要么明确说清缺什么，不许含糊。",
        ),
    ),
)

AGENDA_SINGLE = AgendaPlan(
    id="single",
    name="单轮表态：无交流基线",
    stages=(
        AgendaStage(
            id="vote",
            name="表态",
            goal="独立给出判断与分布，不需要讨论。",
            rounds=1,
            requirement="本阶段只有一次表态：直接给出方案选择与分布，并写清支持它的关键前提。",
            host_note="",
        ),
    ),
)

AGENDA_PLANS: dict[str, AgendaPlan] = {
    plan.id: plan
    for plan in (
        AGENDA_BRAINSTORM,
        AGENDA_REVIEW,
        AGENDA_NEGOTIATION,
        AGENDA_SINGLE,
    )
}

DEFAULT_AGENDA = AGENDA_NEGOTIATION.id


def get_agenda(agenda_id: str | None) -> AgendaPlan:
    """未知议程回退到默认（决策谈判），保证旧请求/旧存档仍能跑。"""
    return AGENDA_PLANS.get(str(agenda_id or DEFAULT_AGENDA).strip(), AGENDA_PLANS[DEFAULT_AGENDA])


def agenda_catalog() -> list[dict[str, Any]]:
    return [plan.to_dict() for plan in AGENDA_PLANS.values()]


def stage_block(plan: AgendaPlan, round_index: int) -> str:
    """拼进角色提示词的【会议阶段】块。空议程返回空串。"""
    stage = plan.stage_at(round_index)
    position = plan.index_at(round_index)
    lines = [
        f"【会议阶段 {position + 1}/{len(plan.stages)}：{stage.name}】",
        f"本阶段目标：{stage.goal}",
    ]
    if stage.requirement:
        lines.append(f"本阶段硬要求：{stage.requirement}")
    return "\n".join(lines)
