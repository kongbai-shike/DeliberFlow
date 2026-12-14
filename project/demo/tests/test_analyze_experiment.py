"""实验分析脚本：把 raw.jsonl 折算成论文能引用的统计量。

为什么这层要单独钉测试：

`analyze_experiment.py` 的输出会被直接抄进论文表格。统计脚本最危险的 bug
不是崩溃，而是算出一个「看起来正常」的错误数字——标准差用错分母、配对时
把不同议题配到一起、把单次运行的极差当成模式差异。这类错误不会报错，
只会让论文里的结论站不住，所以用构造好的小样本把每个口径钉死。

这里不测文件读写和 argparse（那是 run_experiment 的活），只测纯统计函数。
"""

from __future__ import annotations

import argparse

import pytest

from analyze_experiment import (
    MODE_ORDER,
    _cell,
    _mean,
    _normalize,
    _stdev,
    group_by,
    monotonic_ratio,
    pearson,
)
from run_experiment import effective_repeats


def _record(topic_id="price_war", mode="delphi", repeat=1, **overrides) -> dict:
    """构造一条最小可用的 raw.jsonl 记录。"""
    base = {
        "topic_id": topic_id,
        "topic_name": "价格战",
        "mode": mode,
        "repeat": repeat,
        "status": "max_rounds",
        "rounds_held": 4,
        "final_consensus": 0.80,
        "final_distribution_consensus": 0.99,
        "final_judge_consensus": 0.66,
        "unresolved_count": 3,
        "total_tokens": 50000,
        "elapsed_sec": 170.0,
        "max_rounds": 4,
        "agenda": "",
        "trajectory": [0.75, 0.78, 0.79, 0.80],
    }
    base.update(overrides)
    return base


class TestMonotonicRatio:
    """轨迹形态是「讨论有没有累积」的核心证据，不能用「是否严格单调」糊过去。"""

    def test_rising_trajectory_is_one(self):
        assert monotonic_ratio([0.70, 0.75, 0.80, 0.85]) == 1.0

    def test_sawtooth_scores_by_steps_not_endpoints(self):
        # 0.82 → 0.79 → 0.82 → 0.81：3 步里 1 步上升 → 1/3。
        # 如果只比较首尾（0.82 vs 0.81）会误判成「下降」，丢掉锯齿特征。
        assert monotonic_ratio([0.82, 0.79, 0.82, 0.81]) == pytest.approx(1 / 3)

    def test_flat_counts_as_rising(self):
        # 持平不算回落：卡住不动和往下掉是两种不同的失败。
        assert monotonic_ratio([0.80, 0.80, 0.80]) == 1.0

    def test_single_point_is_trivially_monotonic(self):
        assert monotonic_ratio([0.80]) == 1.0

    def test_always_falling_is_zero(self):
        assert monotonic_ratio([0.85, 0.80, 0.75]) == 0.0


class TestSpread:
    def test_sample_stdev_uses_n_minus_1(self):
        # 样本标准差（n-1）。用总体标准差会把「只跑 3 次」的波动说小。
        assert _stdev([0.80, 0.82, 0.84]) == pytest.approx(0.02)

    def test_single_sample_has_no_spread(self):
        assert _stdev([0.80]) == 0.0

    def test_mean_of_empty_is_zero(self):
        assert _mean([]) == 0.0


class TestCell:
    def test_converged_rate_is_a_ratio_not_a_count(self):
        group = [
            _record(status="converged"),
            _record(status="max_rounds"),
            _record(status="max_rounds"),
            _record(status="converged"),
        ]
        assert _cell(group)["converged"] == 0.5

    def test_range_tracks_min_and_max(self):
        group = [_record(final_consensus=v) for v in (0.78, 0.86, 0.81)]
        cell = _cell(group)
        assert cell["consensus_min"] == 0.78
        assert cell["consensus_max"] == 0.86
        assert cell["consensus_mean"] == pytest.approx(0.8167, abs=1e-4)

    def test_monotonic_is_averaged_across_repeats(self):
        group = [
            _record(trajectory=[0.70, 0.80, 0.90]),  # 1.0
            _record(trajectory=[0.90, 0.80, 0.70]),  # 0.0
        ]
        assert _cell(group)["monotonic"] == 0.5


class TestPearson:
    def test_perfect_positive_correlation(self):
        assert pearson([1.0, 2.0, 3.0], [2.0, 4.0, 6.0]) == pytest.approx(1.0)

    def test_perfect_negative_correlation(self):
        assert pearson([1.0, 2.0, 3.0], [6.0, 4.0, 2.0]) == pytest.approx(-1.0)

    def test_constant_series_returns_none(self):
        # 分布通道饱和到所有值都一样时，相关系数没有定义——必须返回 None，
        # 不能返回 0.0（那会被读成「两个通道无关」，是个假结论）。
        assert pearson([0.99, 0.99, 0.99], [0.60, 0.70, 0.80]) is None

    def test_too_few_points_returns_none(self):
        assert pearson([0.9, 0.8], [0.6, 0.7]) is None


class TestGrouping:
    def test_groups_by_topic_and_mode(self):
        records = [
            _record(topic_id="price_war", mode="delphi"),
            _record(topic_id="price_war", mode="vote"),
            _record(topic_id="price_war", mode="delphi"),
        ]
        grouped = group_by(records, lambda r: (r["topic_id"], r["mode"]))
        assert len(grouped[("price_war", "delphi")]) == 2
        assert len(grouped[("price_war", "vote")]) == 1

    def test_mode_order_puts_baseline_first(self):
        # 论文表格里基线在前、讨论模式在后，顺序由常量固定而不是排序偶然决定。
        assert MODE_ORDER[0] == "vote"
        assert MODE_ORDER.index("delphi") < MODE_ORDER.index("free_chat")


class TestBatchRepeats:
    """批次 README 的「重复次数」必须来自数据，而不是命令行的默认值。

    main-v7 是「三个议题分三批跑、每批 --repeats 3、最后统一 regen」产出的。
    regen 时命令行不带 --repeats，argparse 默认是 2——直接照抄会把 27 场
    （每格 n=3）写成「每格 n=2」，论文里的样本量口径就错了。
    """

    def test_append_reads_max_repeat_from_data(self):
        args = argparse.Namespace(append=True, regen_only=False, repeats=2)
        records = [{"repeat": 1}, {"repeat": 3}, {"repeat": 2}]
        assert effective_repeats(records, args) == 3

    def test_regen_only_reads_max_repeat_from_data(self):
        args = argparse.Namespace(append=False, regen_only=True, repeats=2)
        assert effective_repeats([{"repeat": 1}, {"repeat": 2}], args) == 2

    def test_fresh_run_uses_cli_value(self):
        args = argparse.Namespace(append=False, regen_only=False, repeats=3)
        assert effective_repeats([], args) == 3

    def test_empty_records_fall_back_to_cli_value(self):
        # 没有样本时不能返回 0：空记录会先被 main 拦下，这里是防御性兜底。
        args = argparse.Namespace(append=True, regen_only=True, repeats=2)
        assert effective_repeats([], args) == 2


class TestLegacyRecords:
    """旧批次缺字段不能崩，也不能被编一个值糊过去。"""

    def test_missing_optional_fields_get_defaults(self):
        legacy = {"topic_id": "price_war", "mode": "delphi", "final_consensus": 0.80}
        normalized = _normalize(legacy)
        assert normalized["trajectory"] == []
        assert normalized["repeat"] == 1
        assert normalized["unresolved_count"] == 0

    def test_missing_topic_name_falls_back_to_id(self):
        # 旧批次只有 topic_id。显示 id 比显示空白好，但不能凭空造一个中文名。
        normalized = _normalize({"topic_id": "price_war", "mode": "vote", "final_consensus": 0.8})
        assert normalized["topic_name"] == "price_war"

    def test_existing_topic_name_is_kept(self):
        normalized = _normalize(
            {"topic_id": "price_war", "topic_name": "价格战", "mode": "vote", "final_consensus": 0.8}
        )
        assert normalized["topic_name"] == "价格战"


class TestFailureRecords:
    """失败的场次必须被识别出来，不能被当成一个共识为 0 的样本算进均值。"""

    def test_error_only_record_is_a_failure(self):
        item = {"topic_id": "price_war", "mode": "free_chat", "repeat": 3, "error": "LLM 返回空内容"}
        is_failure = "error" in item and "final_consensus" not in item
        assert is_failure

    def test_error_plus_metrics_is_not_a_failure(self):
        # 有些记录既有指标又带 error 字段（部分降级但跑完了），
        # 只要 final_consensus 在，它就是有效样本。
        item = {"topic_id": "price_war", "mode": "delphi", "final_consensus": 0.8, "error": "retry 1"}
        is_failure = "error" in item and "final_consensus" not in item
        assert not is_failure


class TestPairedComparisonSemantics:
    """配对差的分母/符号是最容易写错的地方，用显式断言固定口径。"""

    def test_difference_is_mode_minus_baseline(self):
        base = _record(mode="vote", final_consensus=0.84, total_tokens=12000)
        treatment = _record(mode="delphi", final_consensus=0.80, total_tokens=52000)
        # 报告里的口径：差值 = 该模式 − 投票基线，所以德尔菲是负的。
        assert treatment["final_consensus"] - base["final_consensus"] == pytest.approx(-0.04)
        assert treatment["total_tokens"] / base["total_tokens"] == pytest.approx(4.33, abs=0.01)

    def test_repeat_index_pairs_same_condition(self):
        # 配对必须按 (议题, 重复次数) 对齐；按列表顺序配对会在缺样本时错位，
        # 把「第 2 次德尔菲」和「第 1 次投票」相减，差值凭空多出一个重复间波动。
        records = [
            _record(mode="vote", repeat=1, final_consensus=0.84),
            _record(mode="vote", repeat=2, final_consensus=0.86),
            _record(mode="delphi", repeat=1, final_consensus=0.80),
            _record(mode="delphi", repeat=2, final_consensus=0.83),
        ]
        base = {(r["topic_id"], r["repeat"]): r for r in records if r["mode"] == "vote"}
        # 元组顺序与脚本一致：(基线, 该模式)。脚本里写的是 `for base, treatment in pairs`，
        # 差值口径 = 该模式 − 基线。
        pairs = [
            (base[(r["topic_id"], r["repeat"])], r)
            for r in records
            if r["mode"] == "delphi" and (r["topic_id"], r["repeat"]) in base
        ]
        diffs = [t["final_consensus"] - b["final_consensus"] for b, t in pairs]
        assert diffs == pytest.approx([-0.04, -0.03])
