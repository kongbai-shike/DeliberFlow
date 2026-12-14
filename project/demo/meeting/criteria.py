"""S1/S4 的评价准则集：把「一个概率分布」升级成「一张带准则的评分表」。

决策链里 S3（讨论收敛）只回答「大家更倾向哪个」，回答不了「为什么」和「值不值得」。
要让结论可解释，必须先把「用什么标准衡量」写下来——这就是 S1 的产物、S4 的输入。

设计要点：
1. 准则必须可测量。「好」「优秀」不是准则，「首年现金流出」才是。
2. 权重归一化到 1，报告里能直接说「这条准则占 30%」。
3. 每个准则带一句 scoring_hint，告诉评分者「几分算好、几分算差」，
   否则同一份准则在不同角色手里会被理解成不同尺度，评估一致性就无从谈起。
4. 准则集按会议类型分开：评审会关心可回滚，投资会关心资金压力，
   用同一套准则评所有会议，等于默认所有决策是同一类决策。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Criterion:
    id: str
    name: str
    description: str
    weight: float = 1.0
    # 打分口径：写清楚 1 分和 5 分分别意味着什么，避免各角色尺度不一。
    scoring_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "weight": self.weight,
            "scoring_hint": self.scoring_hint,
        }


@dataclass(frozen=True)
class CriteriaSet:
    id: str
    name: str
    description: str
    criteria: tuple[Criterion, ...]

    def normalized_weights(self) -> dict[str, float]:
        total = sum(max(0.0, c.weight) for c in self.criteria) or 1.0
        return {c.id: max(0.0, c.weight) / total for c in self.criteria}

    def names(self) -> list[str]:
        return [c.name for c in self.criteria]

    def by_name(self) -> dict[str, Criterion]:
        return {c.name: c for c in self.criteria}

    def to_dict(self) -> dict[str, Any]:
        weights = self.normalized_weights()
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "criteria": [
                {**c.to_dict(), "normalized_weight": round(weights[c.id], 4)}
                for c in self.criteria
            ],
        }


CRITERIA_SETS: dict[str, CriteriaSet] = {
    # 通用决策：不给场景时用这套，四条覆盖"值不值/花多少/多险/做不做得到"。
    "general": CriteriaSet(
        id="general",
        name="通用决策准则",
        description="适用于没有专门准则集的决策：收益、成本、风险、可执行性各占四分之一。",
        criteria=(
            Criterion(
                id="benefit",
                name="预期收益",
                description="这个方案对目标的直接贡献有多大。",
                weight=1.0,
                scoring_hint="5=直接解决核心问题；3=有间接帮助；1=基本不解决。",
            ),
            Criterion(
                id="cost",
                name="投入成本",
                description="需要投入的钱、人、时间，以及这些资源的机会成本。",
                weight=1.0,
                scoring_hint="5=成本很低可忽略；3=需要挤占一部分现有资源；1=成本高到影响主业。",
            ),
            Criterion(
                id="risk",
                name="下行风险",
                description="失败时的损失规模，以及能否及时止损。",
                weight=1.0,
                scoring_hint="5=失败了几乎无损失、随时可停；3=有明确止损线；1=失败会伤及根本。",
            ),
            Criterion(
                id="feasibility",
                name="可执行性",
                description="现有团队与流程能否真的把它做出来。",
                weight=1.0,
                scoring_hint="5=现有能力直接可做；3=需要补人或补流程；1=缺关键能力。",
            ),
        ),
    ),
    # 设计/方案评审：关心用户价值与能不能回滚，不关心市场份额。
    "review": CriteriaSet(
        id="review",
        name="方案评审准则",
        description="评一个已经成型的方案：值不值得改、改坏了能不能退回来。",
        criteria=(
            Criterion(
                id="user_value",
                name="用户价值",
                description="对目标用户的实际改善幅度，而不是「看起来更现代」。",
                weight=1.2,
                scoring_hint="5=目标用户能明确感知到效率提升；3=有改善但需要教育；1=只是内部觉得好。",
            ),
            Criterion(
                id="cost",
                name="实现成本",
                description="研发工时、迁移成本、对现有排期的挤压。",
                weight=1.0,
                scoring_hint="5=两周内可完成；3=需要一个迭代；1=要跨季度重构。",
            ),
            Criterion(
                id="reversibility",
                name="可回滚性",
                description="上线后发现问题，能不能低成本退回原状。",
                weight=1.0,
                scoring_hint="5=开关一切即回滚；3=需要数据迁移才能回；1=不可逆。",
            ),
            Criterion(
                id="consistency",
                name="一致性风险",
                description="对已有用户习惯、下游系统、文档的破坏程度。",
                weight=0.8,
                scoring_hint="5=对老用户几乎无感；3=需要一轮适应期；1=会打断现有工作流。",
            ),
        ),
    ),
    # 投资/预算决策：关心回报确定性与资金压力，风险按"最坏情况"算。
    "budget": CriteriaSet(
        id="budget",
        name="投资/预算决策准则",
        description="评一笔钱该不该花：回报有多确定、花了会不会卡住现金流、下行有多大。",
        criteria=(
            Criterion(
                id="return_certainty",
                name="回报确定性",
                description="回报有没有可验证的证据，而不是只靠推演。",
                weight=1.3,
                scoring_hint="5=已有小规模数据证明；3=有同类案例可参照；1=纯假设。",
            ),
            Criterion(
                id="cash_pressure",
                name="资金压力",
                description="这笔投入对现金流和后续预算的挤压程度。",
                weight=1.0,
                scoring_hint="5=不影响任何其他项目；3=需要挪用其他预算；1=会威胁现金流安全。",
            ),
            Criterion(
                id="strategic_fit",
                name="战略契合",
                description="是否服务于已经确定的战略方向。",
                weight=0.9,
                scoring_hint="5=直接支撑年度战略目标；3=间接相关；1=偏离主线。",
            ),
            Criterion(
                id="downside",
                name="下行可控性",
                description="最坏情况下的损失上限，以及能不能分段止损。",
                weight=1.1,
                scoring_hint="5=可以分阶段投、随时停；3=有明确止损线；1=一次性投入不可撤回。",
            ),
        ),
    ),
}

DEFAULT_CRITERIA = ""  # 空字符串 = 不做 S4 多准则评估


def get_criteria_set(criteria_id: str | None) -> CriteriaSet | None:
    """空串/未知返回 None（不做评估），而不是静默回退到 general。

    静默回退会让「我没配准则」和「我配了 general」两种情况产生同样的报告，
    论文里就分不清 S4 到底有没有生效。
    """
    key = str(criteria_id or "").strip()
    if not key:
        return None
    return CRITERIA_SETS.get(key)


def criteria_catalog() -> list[dict[str, Any]]:
    return [item.to_dict() for item in CRITERIA_SETS.values()]
