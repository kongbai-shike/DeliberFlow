"""背景说明的优雅截断：优先标点、严格 ≤100 字，避免句中硬切。"""

from meeting.topic import MAX_BACKGROUND_LEN, normalize_structured_expansion


def _background(text: str) -> str:
    result = normalize_structured_expansion(
        {"refined_topic": "是否收缩线下门店以保住现金流", "background": text},
        "线下门店要不要收缩",
    )
    return result["background"]


def test_short_background_is_kept_verbatim():
    text = "线下客流连续三个季度下滑，租金与人力支出挤压现金流。"
    assert _background(text) == text


def test_long_background_breaks_at_sentence_period():
    text = "甲" * 60 + "。" + "乙" * 60
    result = _background(text)
    assert result == "甲" * 60 + "。…"
    assert len(result) <= MAX_BACKGROUND_LEN


def test_long_background_breaks_at_semicolon():
    text = "甲" * 60 + "；" + "乙" * 60
    result = _background(text)
    assert result == "甲" * 60 + "；…"
    assert len(result) <= MAX_BACKGROUND_LEN


def test_long_background_strips_trailing_comma_before_ellipsis():
    text = "甲" * 60 + "，" + "乙" * 60
    result = _background(text)
    assert result == "甲" * 60 + "…"
    assert "，" not in result
    assert len(result) <= MAX_BACKGROUND_LEN


def test_sentence_break_wins_over_later_comma():
    text = "甲" * 55 + "。" + "乙" * 10 + "，" + "丙" * 80
    result = _background(text)
    assert result == "甲" * 55 + "。…"
    assert len(result) <= MAX_BACKGROUND_LEN


def test_long_background_without_punctuation_is_hard_cut_within_limit():
    text = "甲" * 150
    result = _background(text)
    assert result == "甲" * (MAX_BACKGROUND_LEN - 1) + "…"
    assert len(result) == MAX_BACKGROUND_LEN


def test_very_early_punctuation_does_not_truncate_most_of_the_text():
    # 断点太靠前时不采用，避免「甲。…」丢掉几乎全部内容。
    text = "甲" * 5 + "。" + "乙" * 200
    result = _background(text)
    assert len(result) == MAX_BACKGROUND_LEN
    assert result.endswith("…")
