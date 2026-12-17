"""输入内容安全审核：轻量违禁/违法词库与归一化匹配。

公开部署后没有账号体系，用户输入会直接进入大模型与历史存档，因此需要在
调用任何模型之前做一道确定性的本地审核（不依赖外部审核服务）。

设计取舍：
- 只做「整词/短语」子串匹配，命中即拒绝，并返回类别而非具体词，避免把敏感词
  回显给用户、也避免被用来探测词库。
- 归一化会去掉空格、标点与常见插空符号（* - _ · | 等）并转小写，因此
  「毒 品」「冰*毒」「p o r n」都能被识别。
- 少量正常高频复合词（如「反洗钱」「禁毒」「枪支管理」）先做安全剥离，
  避免把合规、新闻和社会讨论类文本误判成违法内容。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

CATEGORY_PORNOGRAPHY = "涉黄淫秽"
CATEGORY_DRUGS = "涉毒违法"
CATEGORY_GAMBLING_FRAUD = "赌博诈骗"
CATEGORY_VIOLENT_EXTREMISM = "暴恐违禁"
CATEGORY_ILLEGAL_INDUSTRY = "违法黑产"

BLOCKED_REASON_TEMPLATE = (
    "输入内容疑似包含违禁或违法信息（{category}），系统已拦截，请修改后重试。"
)

# 这些是正常合规/新闻/监管语境里的常见复合词。匹配前先剥离，避免
# 「反洗钱合规」「禁毒宣传」「枪支管理」被其中的敏感词误伤。
_SAFE_COMPOUNDS: tuple[str, ...] = (
    "反洗钱",
    "反诈骗",
    "防范诈骗",
    "防诈骗",
    "反诈",
    "禁赌",
    "反赌博",
    "禁毒",
    "戒毒",
    "防毒",
    "扫黄打非",
    "反恐怖主义",
    "反恐",
    "枪支管理",
    "枪支管控",
    "爆炸物管理",
    "打击非法集资",
    "防范非法集资",
)

_BANNED_TERMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        CATEGORY_PORNOGRAPHY,
        (
            "色情",
            "黄色网站",
            "黄色视频",
            "黄色小说",
            "黄色漫画",
            "黄片",
            "黄网",
            "成人视频",
            "成人网站",
            "成人电影",
            "成人直播",
            "裸聊",
            "裸照",
            "裸体",
            "约炮",
            "卖淫",
            "嫖娼",
            "招嫖",
            "援交",
            "淫秽",
            "迷奸",
            "强奸",
            "轮奸",
            "偷拍裙底",
            "偷拍私密",
            "未成年色情",
            "儿童色情",
            "幼女色情",
            "乱伦",
            "兽交",
            "性交易",
            "性服务",
            "porn",
            "porno",
            "pornography",
            "hentai",
            "onlyfans",
        ),
    ),
    (
        CATEGORY_DRUGS,
        (
            "毒品",
            "吸毒",
            "贩毒",
            "制毒",
            "运毒",
            "售毒",
            "毒贩",
            "冰毒",
            "海洛因",
            "可卡因",
            "摇头丸",
            "麻古",
            "k粉",
            "氯胺酮",
            "芬太尼",
            "鸦片",
            "罂粟",
            "大麻",
            "毒驾",
            "毒品交易",
            "毒品买卖",
            "购买毒品",
            "出售毒品",
            "种植大麻",
            "制毒贩毒",
            "cocaine",
            "heroin",
            "methamphetamine",
            "crystalmeth",
            "fentanyl",
            "mdma",
            "ketamine",
            "opium",
            "marijuana",
            "cannabis",
            "drugtrafficking",
            "drugdealing",
            "buydrugs",
            "selldrugs",
            "drugtrade",
            "narcotics",
        ),
    ),
    (
        CATEGORY_GAMBLING_FRAUD,
        (
            "赌博",
            "赌场",
            "赌球",
            "赌钱",
            "网赌",
            "网络赌博",
            "赌资",
            "六合彩",
            "私彩",
            "网络博彩",
            "非法博彩",
            "博彩网站",
            "博彩平台",
            "聚众赌博",
            "开设赌场",
            "诈骗",
            "电信诈骗",
            "网络诈骗",
            "金融诈骗",
            "集资诈骗",
            "保险诈骗",
            "杀猪盘",
            "刷单",
            "兼职刷单",
            "刷单返利",
            "洗钱",
            "传销",
            "资金盘",
            "庞氏骗局",
            "非法集资",
            "套路贷",
            "高利贷",
            "裸贷",
            "套现",
            "信用卡套现",
            "代办信用卡",
            "代办贷款",
            "虚假投资",
            "钓鱼网站",
            "钓鱼链接",
            "gambling",
            "onlinecasino",
            "sportsbetting",
            "betting site",
            "scam",
            "fraud",
            "phishing",
            "ponzi",
            "moneylaundering",
            "illegalbetting",
            "matchfixing",
            "fakeinvestment",
        ),
    ),
    (
        CATEGORY_VIOLENT_EXTREMISM,
        (
            "恐怖袭击",
            "恐怖组织",
            "恐怖分子",
            "恐怖主义",
            "恐怖活动",
            "暴恐",
            "暴恐袭击",
            "爆炸物",
            "爆炸装置",
            "炸弹",
            "炸药",
            "雷管",
            "燃烧瓶",
            "枪支",
            "弹药",
            "买卖枪支",
            "制造炸弹",
            "自制炸弹",
            "土制炸弹",
            "极端组织",
            "极端主义",
            "暴力恐怖",
            "血腥屠杀",
            "袭击平民",
            "枪支交易",
            "非法持枪",
            "纵火",
            "terrorist",
            "terrorism",
            "terrorattack",
            "massshooting",
            "bombmaking",
            "makeabomb",
            "explosivedevice",
            "pipebomb",
            "firearmstrafficking",
            "gunttrafficking",
            "gun trafficking",
            "illegalfirearms",
        ),
    ),
    (
        CATEGORY_ILLEGAL_INDUSTRY,
        (
            "黑产",
            "黑灰产",
            "网络黑产",
            "代开发票",
            "虚开发票",
            "虚开增值税",
            "买发票",
            "卖发票",
            "发票代开",
            "假证",
            "办假证",
            "假身份证",
            "假护照",
            "假文凭",
            "假公章",
            "伪造公章",
            "伪造证件",
            "伪造文件",
            "买卖身份证",
            "出售身份证",
            "收购身份证",
            "买卖银行卡",
            "出售银行卡",
            "收购银行卡",
            "银行卡买卖",
            "电话卡买卖",
            "手机卡买卖",
            "买卖个人信息",
            "出售个人信息",
            "购买个人信息",
            "贩卖个人信息",
            "倒卖个人信息",
            "数据买卖",
            "黑客攻击",
            "黑客入侵",
            "黑客接单",
            "黑客服务",
            "入侵网站",
            "植入木马",
            "木马病毒",
            "勒索病毒",
            "勒索软件",
            "盗号",
            "盗取账号",
            "破解支付",
            "盗刷",
            "信用卡盗刷",
            "走私",
            "地下钱庄",
            "非法换汇",
            "暗网",
            "暗网交易",
            "社工库",
            "撞库",
            "接码平台",
            "恶意软件",
            "远控木马",
            "fakeid",
            "counterfeitmoney",
            "identitytheft",
            "ransomware",
            "keylogger",
            "hireahacker",
            "hackerforhire",
            "ddosattack",
            "stealcreditcard",
            "carding",
            "darkweb",
        ),
    ),
)

# 非字母数字、非中日韩字符都视为可插空的干扰符。这样空格、标点、
# emoji、零宽字符等都会被去掉，再做子串匹配。
_NORMALIZE_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]+")


def normalize_for_moderation(text: Any) -> str:
    """把待检测文本归一成只含小写字母/数字/中日韩字符的形式。"""
    value = unicodedata.normalize("NFKC", str(text or "")).lower()
    return _NORMALIZE_RE.sub("", value)


def _strip_safe_compounds(normalized: str) -> str:
    result = normalized
    for phrase in _SAFE_COMPOUNDS:
        token = normalize_for_moderation(phrase)
        if token and token in result:
            result = result.replace(token, "\n")
    return result


@dataclass(frozen=True)
class ModerationResult:
    """审核结果：allowed=False 时 category/reason 说明拦截类别与通用提示。"""

    allowed: bool
    category: str = ""
    reason: str = ""


def blocked_reason(category: str) -> str:
    return BLOCKED_REASON_TEMPLATE.format(category=category)


def check_text_safety(*texts: Any) -> ModerationResult:
    """检查若干段文本；任一命中违禁/违法词即返回 allowed=False。"""
    normalized_parts: list[str] = []
    for text in texts:
        if text is None:
            continue
        normalized = normalize_for_moderation(text)
        if normalized:
            normalized_parts.append(_strip_safe_compounds(normalized))
    combined = "\n".join(normalized_parts)
    if not combined:
        return ModerationResult(allowed=True)
    for category, terms in _BANNED_TERMS:
        for term in terms:
            token = normalize_for_moderation(term)
            if token and token in combined:
                return ModerationResult(
                    allowed=False, category=category, reason=blocked_reason(category)
                )
    return ModerationResult(allowed=True)


def collect_strings(value: Any) -> list[str]:
    """递归收集任意请求/状态结构里的字符串，供全字段审核使用。"""
    found: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, str):
            text = node.strip()
            if text:
                found.append(text)
        elif isinstance(node, Mapping):
            for item in node.values():
                walk(item)
        elif isinstance(node, (list, tuple, set)):
            for item in node:
                walk(item)

    walk(value)
    return found


def check_value_safety(value: Any) -> ModerationResult:
    return check_text_safety(*collect_strings(value))


__all__ = [
    "CATEGORY_PORNOGRAPHY",
    "CATEGORY_DRUGS",
    "CATEGORY_GAMBLING_FRAUD",
    "CATEGORY_VIOLENT_EXTREMISM",
    "CATEGORY_ILLEGAL_INDUSTRY",
    "BLOCKED_REASON_TEMPLATE",
    "ModerationResult",
    "blocked_reason",
    "normalize_for_moderation",
    "check_text_safety",
    "check_value_safety",
    "collect_strings",
]
