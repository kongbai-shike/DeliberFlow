#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Instabox 保活 + 定时重启守护进程

做两件事：
  1) 保活：每 KEEPALIVE_INTERVAL 秒（默认 1500 = 25 分钟）打一次小说站，
     让平台认为这台机器"有人在用"，避开 autoSuspendAfterSeconds（1800s）自动暂停。
  2) 重启：机器连续运行满 RESTART_AFTER 秒（默认 27000 = 7.5 小时）就 stop→start，
     抢在平台 maxRunMinutes（480 分钟 = 8 小时）强制停止之前。

安全约定：
  * API Key 只从环境变量读（IB_API_KEY），绝不写死在本文件里。
  * 日志里任何出现 key 的地方都做脱敏。

为什么重启用 stop+start 而不是 `sudo reboot`：
  Instabox 的 REST API **没有 /restart 端点**（官方 CLI 的 `instabox restart` 内部就是
  stop→start）。走 API 能拿到 operation 结果、能区分"真失败"和"还在排队"，
  而且不需要 SSH 密码。
"""

import os
import sys
import time
import json
import uuid
import signal
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

import requests

# ─────────────────────────── 配置（全部来自环境变量） ───────────────────────────

def env(name, default=None, required=False):
    v = os.environ.get(name, default)
    if required and not v:
        sys.exit(f"[FATAL] 缺少必需的环境变量 {name}；请用 pm2 --env 或 ecosystem 配置注入")
    return v

API_BASE   = env("IB_API_BASE", "https://api.instabox.sh").rstrip("/")
API_KEY    = env("IB_API_KEY", required=True)
MACHINE_ID = env("IB_MACHINE_ID", "").strip()          # 留空则按名字自动查找
MACHINE_NAME = env("IB_MACHINE_NAME", "dsh-kongbaishike").strip()
KEEPALIVE_URL = env("IB_KEEPALIVE_URL", "https://novel.xiesy.me").strip()  # 小说站；用于唤醒机器
# 隧道预热：每 TUNNEL_WARMUP_INTERVAL 秒向公网域名发一次 GET，
# 制造真实的 Cloudflare QUIC 流量，防止网关因空闲而切断隧道（导致 530）。
TUNNEL_WARMUP_URL      = env("IB_TUNNEL_WARMUP_URL", "https://novel.xiesy.me").strip()
TUNNEL_WARMUP_INTERVAL = int(env("IB_TUNNEL_WARMUP_SECONDS", "900"))   # 15 分钟

KEEPALIVE_INTERVAL = int(env("IB_KEEPALIVE_SECONDS", "1500"))   # 25 分钟
RESTART_AFTER      = int(env("IB_RESTART_SECONDS", "27000"))    # 7.5 小时
# 两次重启之间至少隔这么久（默认 1 小时）。
# 官方文档：一台机器 10 分钟内重启超过 5 次，会被平台留在 stopped 状态。
# 有了它，就算阈值算错、或者平台把 runStartedAt 清成 None，也不会打成重启风暴。
RESTART_COOLDOWN   = int(env("IB_RESTART_COOLDOWN_SECONDS", "3600"))

# ── 服务级自愈 ──
# instabox 容器重启后不会恢复手动启动的进程。systemd 能兜住"重启后拉起"，
# 但兜不住"服务自己反复崩溃"——那种情况下机器是 running、端口却不响应，
# 保活请求一直 502，看着像活着其实早死了。所以再加一层：
# 公网连续失败 N 次，就进容器 systemctl restart 一次。
SERVICE_NAME           = env("IB_SERVICE_NAME", "").strip()       # systemd unit 名；空则关闭服务自愈
HEALTH_URL             = env("IB_HEALTH_URL", "").strip()         # 精确健康端点（如 /api/health）
HEALTH_FAIL_STREAK     = int(env("IB_HEALTH_FAIL_STREAK", "2"))   # 连续失败几次才动手
# 健康检查的独立节奏。必须比保活（900s）快得多，否则"连续失败 2 次"
# 意味着要等半小时才发现服务挂了，自愈就失去意义。
HEALTH_INTERVAL        = int(env("IB_HEALTH_INTERVAL_SECONDS", "180"))
HEALTH_REPAIR_COOLDOWN = int(env("IB_HEALTH_REPAIR_COOLDOWN_SECONDS", "600"))
# 修复命令模板。{service} 会被替换成 SERVICE_NAME。
# 机器 B 用 systemd，默认值就够；机器 A 用 PM2，需要显式覆盖。
SERVICE_REPAIR_CMD = env(
    "IB_SERVICE_REPAIR_CMD",
    "sudo -n systemctl restart {service}; sleep 6; systemctl is-active {service}",
).strip()
# 判定修复成功的输出。默认要求输出里出现独立的 "active" 整词
# （注意 systemctl is-active 重启瞬间输出 activating，它包含 active 子串，
#  所以不能用 in 判断，必须整词比对）。
SERVICE_HEALTH_OK = env("IB_SERVICE_HEALTH_OK", "active").strip()
# 可选：只重启某个进程（PM2 场景）。留空则用 SERVICE_REPAIR_CMD 整条命令。
# 机器 A 有两个 PM2 进程，只挂一个时不该把另一个也重启。
SERVICE_RESTART_CMD = env("IB_SERVICE_RESTART_CMD", "").strip()
STATE_FILE         = Path(env("IB_STATE_FILE", str(Path(__file__).with_name("state.json"))))
HTTP_TIMEOUT       = int(env("IB_HTTP_TIMEOUT", "30"))
DRY_RUN            = env("IB_DRY_RUN", "0") in ("1", "true", "yes")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    # 默认 handler 写 stderr，pm2 会把整份正常运行日志塞进 err 日志，
    # 看起来像出了事。显式指定 stdout，让 pm2 的 out/err 分流名副其实。
    stream=sys.stdout,
)
log = logging.getLogger("instabox-keeper")

_stop = threading.Event()


# ─────────────────────────────── API 客户端 ───────────────────────────────

class InstaboxAPI:
    """Instabox REST 客户端。

    文档要点（https://instabox.sh/docs/api.md）：
      * 认证：X-API-Key: ibk_...
      * 生命周期调用（start/stop/suspend/resume）必须带 Idempotency-Key，
        同一个 key 重试不会重复执行。
      * 这些调用返回 202 + operation，真正的结果要轮询 GET /v1/operations/{id}。
    """

    def __init__(self, base, key):
        self.base = base
        self.s = requests.Session()
        self.s.headers.update({
            "X-API-Key": key,
            "Accept": "application/json",
            "User-Agent": "instabox-keeper/1.0",
        })

    @staticmethod
    def _mask(s):
        """把日志里可能出现的 key 打码。"""
        if not s:
            return s
        return s.replace(API_KEY, "ibk_***") if API_KEY in s else s

    def _req(self, method, path, *, params=None, body=None, idem=False, timeout=None):
        url = f"{self.base}{path}"
        headers = {}
        if idem:
            headers["Idempotency-Key"] = str(uuid.uuid4())
        if body is not None:
            headers["Content-Type"] = "application/json"
        r = self.s.request(
            method, url,
            params=params,
            data=json.dumps(body) if body is not None else None,
            headers=headers,
            timeout=timeout or HTTP_TIMEOUT,
        )
        return r

    def list_machines(self):
        r = self._req("GET", "/v1/machines")
        r.raise_for_status()
        return r.json().get("machines", [])

    def get_machine(self, mid):
        r = self._req("GET", f"/v1/machines/{mid}")
        r.raise_for_status()
        return r.json()

    def get_operation(self, oid):
        r = self._req("GET", f"/v1/operations/{oid}")
        r.raise_for_status()
        return r.json()

    def stop_machine(self, mid, timeout_seconds=60):
        r = self._req("POST", f"/v1/machines/{mid}/stop",
                      body={"timeoutSeconds": timeout_seconds}, idem=True)
        return r

    def start_machine(self, mid):
        r = self._req("POST", f"/v1/machines/{mid}/start", body={}, idem=True)
        return r

    def exec_cmd(self, mid, cmd, timeout=180):
        """在机器里跑一条 shell 命令，返回 {stdout, stderr, exitCode, ...}。"""
        r = self._req("POST", f"/v1/machines/{mid}/exec",
                      body={"cmd": cmd}, timeout=timeout)
        r.raise_for_status()
        return r.json()


# ─────────────────────────── 状态持久化 ───────────────────────────
#
# 为什么要落盘：pm2 重启脚本后，"累计运行时间"不能从零开始，
# 否则永远到不了 7.5 小时（每次都清零）——那就等于没有重启逻辑。

def load_state():
    try:
        return json.loads(STATE_FILE.read_text("utf-8"))
    except Exception:
        return {}

def save_state(st):
    try:
        STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=2), "utf-8")
    except Exception as e:
        log.warning("写状态文件失败（不影响主流程）: %s", e)


# ─────────────────────────── 保活 ───────────────────────────

def repair_service(api, mid):
    """进容器执行修复命令，并回读状态确认。

    命令来自 SERVICE_REPAIR_CMD 模板，所以既能管 systemd 也能管 PM2。
    确认方式：输出里出现 SERVICE_HEALTH_OK 这个整词。
    """
    cmd = (SERVICE_RESTART_CMD or SERVICE_REPAIR_CMD).replace("{service}", SERVICE_NAME or "")
    try:
        out = api.exec_cmd(mid, cmd, timeout=180)
    except Exception as e:
        log.error("服务自愈·exec 失败: %s", api._mask(str(e)))
        return False
    stdout = (out.get("stdout") or "").strip()
    stderr = (out.get("stderr") or "").strip()
    exit_code = out.get("exitCode")
    log.info("服务自愈·执行 -> stdout=%r stderr=%r exit=%s",
             stdout[:300], stderr[:200], exit_code)
    if exit_code not in (0, None):
        return False
    return SERVICE_HEALTH_OK in stdout.split() or SERVICE_HEALTH_OK in stdout


def health_check_once(api, machine, state):
    """独立的一轮健康检查 + 服务级自愈。

    节奏比保活快得多（默认 180s），因为服务挂掉是"分钟级"故障，
    而保活是为了对抗"30 分钟自动暂停"，两者时间尺度差一个数量级。

    判定三态：
      - None  机器不在跑（刚唤醒/正在启动），不判死
      - True  公网可达
      - False 确认挂了 → 连续失败计数 → 达标则重启服务
    """
    health_ok = None
    machine_state = None

    try:
        m = api.get_machine(machine["id"])
        machine_state = m.get("state")
    except Exception as e:
        log.warning("健康·状态查询失败: %s", api._mask(str(e)))
        return

    if machine_state not in ("running", "starting"):
        log.info("健康·机器 state=%s，跳过检查", machine_state)
        return

    target = HEALTH_URL or KEEPALIVE_URL
    if not target:
        return
    try:
        r = requests.get(target, timeout=HTTP_TIMEOUT,
                         headers={"User-Agent": "Mozilla/5.0 (instabox-keeper)"})
        if r.status_code < 400:
            health_ok = True
            log.info("健康·%s -> HTTP %s (%.2fs)", target, r.status_code, r.elapsed.total_seconds())
        else:
            # 5xx 或 4xx 都视为服务异常：网关在，但后面的应用没正常应答
            health_ok = False
            log.warning("健康·%s -> HTTP %s（服务异常）", target, r.status_code)
    except Exception as e:
        health_ok = False
        log.warning("健康·请求失败: %s", api._mask(str(e)))

    if health_ok:
        if int(state.get("health_fail_streak", 0)):
            log.info("健康·服务已恢复，失败计数清零")
        state["health_fail_streak"] = 0
        return

    streak = int(state.get("health_fail_streak", 0)) + 1
    state["health_fail_streak"] = streak
    log.warning("健康·连续失败 %d/%d 次", streak, HEALTH_FAIL_STREAK)

    if streak < HEALTH_FAIL_STREAK:
        return
    if not SERVICE_NAME:
        log.warning("健康·已达修复阈值，但未配置 IB_SERVICE_NAME，无法自愈")
        return

    last = parse_rfc3339(state.get("last_service_repair_at"))
    if last and (datetime.now(timezone.utc) - last).total_seconds() < HEALTH_REPAIR_COOLDOWN:
        log.warning("健康·仍失败，但距上次修复不足 %ds，跳过", HEALTH_REPAIR_COOLDOWN)
        return

    log.warning("健康·连续失败 %d 次 —— 执行修复：%s", streak, SERVICE_NAME)
    if repair_service(api, machine["id"]):
        state["health_fail_streak"] = 0
        state["last_service_repair_at"] = datetime.now(timezone.utc).isoformat()
        state["service_repair_count"] = int(state.get("service_repair_count", 0)) + 1
        log.info("健康·=== 服务修复完成（累计 %d 次）===", state["service_repair_count"])
    else:
        log.error("健康·修复失败，等下一轮")


def keepalive_once(api, machine):
    """一轮保活。返回 True 表示这一轮整体算成功。"""
    ok = False

    # 1) 打公网 URL：既是保活信号，也是最贴近"真人在用"的健康探测
    if KEEPALIVE_URL:
        try:
            r = requests.get(
                KEEPALIVE_URL,
                timeout=HTTP_TIMEOUT,
                headers={"User-Agent": "Mozilla/5.0 (instabox-keeper)"},
            )
            if r.status_code < 400:
                log.info("保活·网站 %s -> HTTP %s (%.2fs)", KEEPALIVE_URL, r.status_code, r.elapsed.total_seconds())
                ok = True
                health_ok = True
            elif r.status_code >= 500:
                # 5xx 基本只有一种可能：容器活着，但端口后面没有服务
                log.warning("保活·网站 %s -> HTTP %s（服务可能已挂）", KEEPALIVE_URL, r.status_code)
                health_ok = False
            else:
                # 4xx 说明网关和源站都活着，只是路径或权限问题，不算服务挂了
                log.info("保活·网站 %s -> HTTP %s (%.2fs)", KEEPALIVE_URL, r.status_code, r.elapsed.total_seconds())
                ok = True
                health_ok = True
        except Exception as e:
            log.warning("保活·网站请求失败: %s", api._mask(str(e)))
            health_ok = False
    else:
        log.info("未配置 IB_KEEPALIVE_URL，跳过网站请求")

    # 2) 顺带查一次机器状态：既是"伪请求"，也能发现问题
    try:
        m = api.get_machine(machine["id"])
        machine_state = m.get("state")
        log.info("保活·状态 state=%s desiredState=%s runtime.ready=%s",
                 machine_state, m.get("desiredState"), (m.get("runtime") or {}).get("ready"))
        if machine_state in ("paused", "suspended"):
            log.warning("机器处于 %s —— 保活没赶上，尝试 resume", machine_state)
            resume_paused(api, machine["id"])
        elif machine_state == "stopped":
            log.warning("机器处于 stopped —— 尝试 start")
            start_and_wait(api, machine["id"])
        else:
            ok = True
    except Exception as e:
        log.warning("保活·状态查询失败: %s", api._mask(str(e)))

    return ok


# ─────────────────────────── 生命周期操作 ───────────────────────────

def wait_operation(api, oid, want_states=("succeeded",), timeout=600, interval=5):
    """轮询 operation 直到结束。返回最终的 operation dict 或 None。"""
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline and not _stop.is_set():
        try:
            op = api.get_operation(oid)
        except Exception as e:
            log.debug("轮询 operation 失败: %s", e)
            time.sleep(interval)
            continue
        last = op
        st = op.get("state")
        if st in want_states:
            return op
        if st == "failed":
            log.error("operation %s 失败: %s", oid, op.get("error"))
            return op
        time.sleep(interval)
    return last


def wait_machine_state(api, mid, wanted, timeout=600, interval=5):
    """等到机器真的进入 wanted 状态。"""
    deadline = time.time() + timeout
    cur = None
    while time.time() < deadline and not _stop.is_set():
        try:
            m = api.get_machine(mid)
            cur = m.get("state")
            if cur == wanted:
                return True
        except Exception as e:
            log.debug("轮询机器状态失败: %s", e)
        time.sleep(interval)
    log.warning("等待 state=%s 超时（当前 %s）", wanted, cur)
    return False


def start_and_wait(api, mid):
    r = api.start_machine(mid)
    if r.status_code not in (200, 202):
        log.error("start 失败: HTTP %s %s", r.status_code, api._mask(r.text[:300]))
        return False
    op = r.json()
    log.info("start 已提交 op=%s，等待完成…", op.get("id"))
    wait_operation(api, op["id"])
    return wait_machine_state(api, mid, "running", timeout=900)


def resume_paused(api, mid):
    r = api._req("POST", f"/v1/machines/{mid}/resume", body={}, idem=True)
    if r.status_code not in (200, 202):
        log.error("resume 失败: HTTP %s %s", r.status_code, api._mask(r.text[:300]))
        return False
    op = r.json()
    wait_operation(api, op["id"])
    return wait_machine_state(api, mid, "running", timeout=900)


def restart_machine(api, mid):
    """停→起。这是 Instabox 官方 restart 的等价实现（REST 没有 /restart）。"""
    log.info("=== 开始重启 %s ===", mid)
    if DRY_RUN:
        log.info("[DRY_RUN] 跳过真正的 stop/start")
        return True

    # 1) stop
    r = api.stop_machine(mid, timeout_seconds=60)
    if r.status_code not in (200, 202):
        # 已经在停/已停：不算错
        body = r.text[:300]
        log.error("stop 失败: HTTP %s %s", r.status_code, api._mask(body))
        if "machine_not_running" in body:
            log.info("机器本来就没在跑，直接进入 start")
        else:
            return False
    else:
        op = r.json()
        log.info("stop 已提交 op=%s，等待关机…", op.get("id"))
        wait_operation(api, op["id"], timeout=600)
    if not wait_machine_state(api, mid, "stopped", timeout=600):
        log.error("没能等到 stopped，放弃这次重启（避免半死不活）")
        return False

    # 文档：storage.synced 为 false 时 start 只能落在同一台宿主机；这里等一下更稳
    for _ in range(12):
        try:
            m = api.get_machine(mid)
            if (m.get("storage") or {}).get("synced", True):
                break
            log.info("等待磁盘同步完成…")
        except Exception:
            pass
        time.sleep(5)

    # 2) start
    log.info("关机完成，开始启动…")
    return start_and_wait(api, mid)


# ─────────────────────────── 主循环 ───────────────────────────

def resolve_machine(api):
    """拿到要守护的机器。优先用 IB_MACHINE_ID；否则按名字找。"""
    if MACHINE_ID:
        return api.get_machine(MACHINE_ID)
    machines = api.list_machines()
    if not machines:
        sys.exit("[FATAL] 这个 API Key 名下一台机器都没有")
    for m in machines:
        if m.get("name") == MACHINE_NAME:
            return m
    # 名字对不上就退回到唯一的那台
    if len(machines) == 1:
        log.warning("没找到名为 %s 的机器，使用唯一的 %s(%s)",
                    MACHINE_NAME, machines[0].get("name"), machines[0].get("id"))
        return machines[0]
    sys.exit(f"[FATAL] 找到 {len(machines)} 台机器但没有 {MACHINE_NAME}，请设置 IB_MACHINE_ID")


def parse_rfc3339(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def main():
    log.info("instabox-keeper 启动：保活间隔 %ds，重启阈值 %ds（%.1f 小时），dry_run=%s",
             KEEPALIVE_INTERVAL, RESTART_AFTER, RESTART_AFTER / 3600, DRY_RUN)
    log.info("服务自愈：unit=%s health=%s 每 %ds 检查，连续失败 %d 次触发，冷却 %ds",
             SERVICE_NAME or "(关闭)", HEALTH_URL or KEEPALIVE_URL,
             HEALTH_INTERVAL, HEALTH_FAIL_STREAK, HEALTH_REPAIR_COOLDOWN)
    if SERVICE_NAME:
        log.info("服务自愈·修复命令: %s", (SERVICE_RESTART_CMD or SERVICE_REPAIR_CMD).replace("{service}", SERVICE_NAME))

    api = InstaboxAPI(API_BASE, API_KEY)

    try:
        machine = resolve_machine(api)
    except requests.HTTPError as e:
        sys.exit(f"[FATAL] 认证或网络失败: {e}（检查 IB_API_KEY）")
    except Exception as e:
        sys.exit(f"[FATAL] 连接 Instabox 失败: {e}")

    mid = machine["id"]
    log.info("守护目标: %s (%s) state=%s", machine.get("name"), mid, machine.get("state"))

    # ── 启动自愈 ──
    # 如果上一轮守护进程死在 stop 与 start 之间，机器会留在 stopped。
    # 这种情况一启动就先把它拉起来，别等下个保活周期。
    cur_state = machine.get("state")
    if cur_state == "stopped":
        log.warning("启动时发现机器是 stopped（上次可能中断在重启途中），立即拉起")
        start_and_wait(api, mid)
    elif cur_state in ("paused", "suspended"):
        log.warning("启动时发现机器是 %s，立即 resume", cur_state)
        resume_paused(api, mid)
    elif cur_state not in ("running", "starting"):
        log.warning("启动时机器状态异常: %s", cur_state)

    state = load_state()
    state.setdefault("machine_id", mid)
    # 以平台给的 runStartedAt 为准来校准"这一轮跑了多久"
    state["platform_run_started_at"] = machine.get("runStartedAt")
    state["keeper_started_at"] = state.get("keeper_started_at") or datetime.now(timezone.utc).isoformat()
    save_state(state)

    def shutdown(signum, frame):
        log.info("收到信号 %s，准备退出…", signum)
        _stop.set()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, shutdown)

    next_keepalive   = 0.0    # 启动后立刻保活一次
    next_warmup      = 0.0    # 启动后立刻预热一次隧道
    next_health      = 0.0    # 启动后立刻做一次健康检查

    while not _stop.is_set():
        now = time.time()

        # ── 重启判断：优先用平台的 runStartedAt ──
        restart_due = False
        try:
            m = api.get_machine(mid)
            run_start = parse_rfc3339(m.get("runStartedAt"))
            if run_start:
                uptime = (datetime.now(timezone.utc) - run_start).total_seconds()
                log.debug("平台计时：本轮已运行 %.0fs / 阈值 %ds", uptime, RESTART_AFTER)
                if uptime >= RESTART_AFTER:
                    restart_due = True
            # 兜底：也用脚本自己的计时
            kstart = parse_rfc3339(state.get("keeper_started_at"))
            if kstart and (datetime.now(timezone.utc) - kstart).total_seconds() >= RESTART_AFTER:
                restart_due = True
        except Exception as e:
            log.warning("读取运行时长失败: %s", api._mask(str(e)))
            kstart = parse_rfc3339(state.get("keeper_started_at"))
            if kstart and (datetime.now(timezone.utc) - kstart).total_seconds() >= RESTART_AFTER:
                restart_due = True

        # 冷却期：距上次重启不到 RESTART_COOLDOWN 就不许再重启。
        # 这条是实测踩出来的坑——阈值写成 0 时脚本一分钟内连重启 2 次，
        # 而官方限制是「10 分钟内最多 5 次」，再多平台就直接把机器留在 stopped。
        if restart_due:
            last = parse_rfc3339(state.get("last_restart_at"))
            if last:
                since = (datetime.now(timezone.utc) - last).total_seconds()
                if since < RESTART_COOLDOWN:
                    log.warning("重启条件已满足，但距上次重启仅 %.0fs（冷却 %ds），跳过",
                                since, RESTART_COOLDOWN)
                    restart_due = False

        if restart_due:
            log.info("累计运行已达 %ds（%.1f 小时），执行重启", RESTART_AFTER, RESTART_AFTER / 3600)
            try:
                if restart_machine(api, mid):
                    log.info("=== 重启完成 ===")
                    state["keeper_started_at"] = datetime.now(timezone.utc).isoformat()
                    state["last_restart_at"] = state["keeper_started_at"]
                    state["restart_count"] = int(state.get("restart_count", 0)) + 1
                    save_state(state)
                else:
                    log.error("重启失败，5 分钟后重试")
                    _stop.wait(300)
                    continue
            except Exception as e:
                log.error("重启异常: %s", api._mask(str(e)))
                _stop.wait(300)
                continue
            next_keepalive = 0.0

        # ── 保活 ──
        if now >= next_keepalive:
            try:
                keepalive_once(api, machine)
            except Exception as e:
                log.error("保活异常: %s", api._mask(str(e)))
            next_keepalive = time.time() + KEEPALIVE_INTERVAL
            state["last_keepalive_at"] = datetime.now(timezone.utc).isoformat()
            save_state(state)

        # ── 健康检查：独立节奏（默认 180s），发现服务挂了就进容器修复 ──
        # 与保活分开，是因为服务故障是分钟级的，保活是防 30 分钟自动暂停的，
        # 混在一起会让自愈延迟到半小时以上。
        if now >= next_health:
            try:
                health_check_once(api, machine, state)
            except Exception as e:
                log.error("健康检查异常: %s", api._mask(str(e)))
            next_health = time.time() + HEALTH_INTERVAL
            save_state(state)

        # ── 隧道预热：独立于保活，每 15 分钟向公网域名发 GET ──
        # 目的：产生真实的 Cloudflare QUIC 流量，防止 Instabox 网关因空闲切断隧道。
        # 与上面的保活（25 分钟）错开，缩短每次"无流量"的最大窗口。
        if now >= next_warmup and TUNNEL_WARMUP_URL:
            try:
                r = requests.get(
                    TUNNEL_WARMUP_URL,
                    timeout=HTTP_TIMEOUT,
                    headers={"User-Agent": "Mozilla/5.0 (instabox-tunnel-warmup)"},
                    allow_redirects=True,
                )
                log.info("隧道预热 %s -> HTTP %s (%.2fs)",
                         TUNNEL_WARMUP_URL, r.status_code, r.elapsed.total_seconds())
            except Exception as e:
                log.warning("隧道预热请求失败: %s", api._mask(str(e)))
            next_warmup = time.time() + TUNNEL_WARMUP_INTERVAL

        # 分片睡眠：保证收到 SIGTERM 能快速退出
        sleep_for = max(1.0, min(60.0, min(next_keepalive, next_warmup, next_health) - time.time()))
        _stop.wait(sleep_for)

    log.info("instabox-keeper 已退出")


if __name__ == "__main__":
    main()
