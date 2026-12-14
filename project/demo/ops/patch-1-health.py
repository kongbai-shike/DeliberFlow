#!/usr/bin/env python3
"""给 instabox-keeper 的 keeper.py 打补丁：增加「服务级自愈」。

背景：instabox 容器重启后不会恢复手动启动的进程。虽然我们已经用 systemd
托管了 meeting-demo，但 systemd 也可能因为端口冲突、OOM、配置写错而反复
重启失败——这时机器是 running 的，keeper 的保活请求却一直 502，
机器看着"活着"，实际服务早死了（2026-11-30 就是这样挂了近一小时）。

补丁做四件事：
  1. 新增配置项 IB_SERVICE_NAME / IB_HEALTH_URL / IB_HEALTH_FAIL_STREAK /
     IB_HEALTH_REPAIR_COOLDOWN_SECONDS
  2. InstaboxAPI 增加 exec_cmd()，通过 /v1/machines/{id}/exec 在容器里跑命令
  3. 新增 repair_service()：systemctl restart + 回读 is-active 确认
  4. keepalive_once() 增加健康判定与连续失败计数，达标就触发修复

脚本是幂等的：已经打过补丁会直接提示并退出。
"""

import sys
import shutil
import re
from pathlib import Path

TARGET = Path(sys.argv[1] if len(sys.argv) > 1 else "keeper.py")

CONFIG_ANCHOR = 'RESTART_COOLDOWN   = int(env("IB_RESTART_COOLDOWN_SECONDS", "3600"))'
CONFIG_ADD = '''RESTART_COOLDOWN   = int(env("IB_RESTART_COOLDOWN_SECONDS", "3600"))

# ── 服务级自愈 ──
# instabox 容器重启后不会恢复手动启动的进程。systemd 能兜住"重启后拉起"，
# 但兜不住"服务自己反复崩溃"——那种情况下机器是 running、端口却不响应，
# 保活请求一直 502，看着像活着其实早死了。所以再加一层：
# 公网连续失败 N 次，就进容器 systemctl restart 一次。
SERVICE_NAME           = env("IB_SERVICE_NAME", "").strip()       # systemd unit 名；空则关闭服务自愈
HEALTH_URL             = env("IB_HEALTH_URL", "").strip()         # 精确健康端点（如 /api/health）
HEALTH_FAIL_STREAK     = int(env("IB_HEALTH_FAIL_STREAK", "2"))   # 连续失败几次才动手
HEALTH_REPAIR_COOLDOWN = int(env("IB_HEALTH_REPAIR_COOLDOWN_SECONDS", "600"))'''

EXEC_ANCHOR = '''    def start_machine(self, mid):
        r = self._req("POST", f"/v1/machines/{mid}/start", body={}, idem=True)
        return r'''

EXEC_ADD = '''    def start_machine(self, mid):
        r = self._req("POST", f"/v1/machines/{mid}/start", body={}, idem=True)
        return r

    def exec_cmd(self, mid, cmd, timeout=180):
        """在机器里跑一条 shell 命令，返回 {stdout, stderr, exitCode, ...}。"""
        r = self._req("POST", f"/v1/machines/{mid}/exec",
                      body={"cmd": cmd}, timeout=timeout)
        r.raise_for_status()
        return r.json()'''

REPAIR_FUNC = '''def repair_service(api, mid):
    """进容器重启 systemd 服务，并回读 is-active 确认。

    注意 systemctl is-active 在重启瞬间会输出 activating ——
    它包含 "active" 子串，所以必须按整词比对，不能用 in 判断。
    """
    cmd = (f"sudo -n systemctl restart {SERVICE_NAME}; sleep 6; "
           f"systemctl is-active {SERVICE_NAME}")
    try:
        out = api.exec_cmd(mid, cmd, timeout=180)
    except Exception as e:
        log.error("服务自愈·exec 失败: %s", api._mask(str(e)))
        return False
    stdout = (out.get("stdout") or "").strip()
    stderr = (out.get("stderr") or "").strip()
    log.info("服务自愈·restart %s -> stdout=%r stderr=%r exit=%s",
             SERVICE_NAME, stdout[:200], stderr[:200], out.get("exitCode"))
    return "active" in stdout.split()


def keepalive_once(api, machine, state=None):
'''

OLD_KEEPALIVE_START = 'def keepalive_once(api, machine):'

OLD_KEEPALIVE_BODY = '''    """一轮保活。返回 True 表示这一轮整体算成功。"""
    ok = False

    # 1) 打小说站：走公网 URL，最贴近"真人在用"的信号
    if KEEPALIVE_URL:
        try:
            r = requests.get(
                KEEPALIVE_URL,
                timeout=HTTP_TIMEOUT,
                headers={"User-Agent": "Mozilla/5.0 (instabox-keeper)"},
            )
            if r.status_code < 500:
                log.info("保活·网站 %s -> HTTP %s (%.2fs)", KEEPALIVE_URL, r.status_code, r.elapsed.total_seconds())
                ok = True
            else:
                log.warning("保活·网站返回 HTTP %s，稍后重试", r.status_code)
        except Exception as e:
            log.warning("保活·网站请求失败: %s", api._mask(str(e)))
    else:
        log.info("未配置 IB_KEEPALIVE_URL，跳过网站请求")

    # 2) 顺带查一次机器状态：既是"伪请求"，也能发现问题
    try:
        m = api.get_machine(machine["id"])
        state = m.get("state")
        log.info("保活·状态 state=%s desiredState=%s runtime.ready=%s",
                 state, m.get("desiredState"), (m.get("runtime") or {}).get("ready"))
        if state in ("paused", "suspended"):
            log.warning("机器处于 %s —— 保活没赶上，尝试 resume", state)
            resume_paused(api, machine["id"])
        elif state == "stopped":
            log.warning("机器处于 stopped —— 尝试 start")
            start_and_wait(api, machine["id"])
        else:
            ok = True
    except Exception as e:
        log.warning("保活·状态查询失败: %s", api._mask(str(e)))

    return ok'''

NEW_KEEPALIVE_BODY = '''    """一轮保活 + 健康检查。返回 True 表示这一轮整体算成功。

    健康判定分两级：
      - health_ok=None  没测出来 / 机器刚唤醒，不做判断
      - health_ok=True  公网可达
      - health_ok=False 确认服务挂了，进入连续失败计数
    """
    if state is None:
        state = {}
    ok = False
    health_ok = None          # None=未判定；True=健康；False=确认挂了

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

    # 1b) 精确健康端点：首页是 HTML 时，用它区分"页面在"和"API 在"
    if HEALTH_URL:
        try:
            h = requests.get(HEALTH_URL, timeout=HTTP_TIMEOUT,
                             headers={"User-Agent": "Mozilla/5.0 (instabox-keeper)"})
            log.info("保活·健康 %s -> HTTP %s", HEALTH_URL, h.status_code)
            health_ok = h.status_code < 400
            if health_ok:
                ok = True
        except Exception as e:
            log.warning("保活·健康端点失败: %s", api._mask(str(e)))
            health_ok = False

    # 2) 顺带查一次机器状态：既是"伪请求"，也能发现问题
    machine_state = None
    try:
        m = api.get_machine(machine["id"])
        machine_state = m.get("state")
        log.info("保活·状态 state=%s desiredState=%s runtime.ready=%s",
                 machine_state, m.get("desiredState"), (m.get("runtime") or {}).get("ready"))
        if machine_state in ("paused", "suspended"):
            log.warning("机器处于 %s —— 保活没赶上，尝试 resume", machine_state)
            resume_paused(api, machine["id"])
            health_ok = None          # 刚唤醒，服务还没起来，别急着判死
        elif machine_state == "stopped":
            log.warning("机器处于 stopped —— 尝试 start")
            start_and_wait(api, machine["id"])
            health_ok = None
        else:
            ok = True
    except Exception as e:
        log.warning("保活·状态查询失败: %s", api._mask(str(e)))

    # 3) 服务级自愈：确认挂了、机器又确实在跑，才动手
    if health_ok is False and SERVICE_NAME and machine_state in ("running", "starting"):
        streak = int(state.get("health_fail_streak", 0)) + 1
        state["health_fail_streak"] = streak
        last = parse_rfc3339(state.get("last_service_repair_at"))
        cooling = bool(last) and (datetime.now(timezone.utc) - last).total_seconds() < HEALTH_REPAIR_COOLDOWN

        if streak < HEALTH_FAIL_STREAK:
            log.warning("服务健康检查连续失败 %d/%d 次，暂不动手", streak, HEALTH_FAIL_STREAK)
        elif cooling:
            log.warning("服务健康检查仍失败，但距上次修复不足 %ds，跳过", HEALTH_REPAIR_COOLDOWN)
        else:
            log.warning("服务健康检查连续失败 %d 次 —— 重启 %s", streak, SERVICE_NAME)
            if repair_service(api, machine["id"]):
                state["health_fail_streak"] = 0
                state["last_service_repair_at"] = datetime.now(timezone.utc).isoformat()
                state["service_repair_count"] = int(state.get("service_repair_count", 0)) + 1
                ok = True
    elif health_ok is True:
        if int(state.get("health_fail_streak", 0)):
            log.info("服务已恢复，健康失败计数清零")
        state["health_fail_streak"] = 0

    return ok'''


def main():
    src = TARGET.read_text("utf-8")

    if "IB_SERVICE_NAME" in src:
        print(f"[SKIP] {TARGET} 已经打过服务自愈补丁")
        return 0

    for name, anchor in [
        ("CONFIG_ANCHOR", CONFIG_ANCHOR),
        ("EXEC_ANCHOR", EXEC_ANCHOR),
        ("OLD_KEEPALIVE_START", OLD_KEEPALIVE_START),
        ("OLD_KEEPALIVE_BODY", OLD_KEEPALIVE_BODY),
        ("restart log line", 'log.info("累计运行已达 %ds（7.5 小时），执行重启", RESTART_AFTER)'),
        ("keepalive call", "                keepalive_once(api, machine)"),
        ("startup log", 'log.info("instabox-keeper 启动：保活间隔 %ds，重启阈值 %ds，dry_run=%s",\n             KEEPALIVE_INTERVAL, RESTART_AFTER, DRY_RUN)'),
    ]:
        if anchor not in src:
            print(f"[FAIL] 找不到锚点 {name}")
            return 1

    shutil.copy2(TARGET, str(TARGET) + ".bak")
    print(f"[OK] 已备份到 {TARGET}.bak")

    src = src.replace(CONFIG_ANCHOR, CONFIG_ADD, 1)
    src = src.replace(EXEC_ANCHOR, EXEC_ADD, 1)

    # keepalive_once：整段替换（从 def 到函数体结尾的 "return ok"）
    start = src.index(OLD_KEEPALIVE_START)
    end = src.index(OLD_KEEPALIVE_BODY) + len(OLD_KEEPALIVE_BODY)
    src = src[:start] + REPAIR_FUNC + NEW_KEEPALIVE_BODY + src[end:]

    src = src.replace(
        'log.info("累计运行已达 %ds（7.5 小时），执行重启", RESTART_AFTER)',
        'log.info("累计运行已达 %ds（%.1f 小时），执行重启", RESTART_AFTER, RESTART_AFTER / 3600)',
        1)

    src = src.replace(
        "                keepalive_once(api, machine)",
        "                keepalive_once(api, machine, state)",
        1)

    src = src.replace(
        'log.info("instabox-keeper 启动：保活间隔 %ds，重启阈值 %ds，dry_run=%s",\n             KEEPALIVE_INTERVAL, RESTART_AFTER, DRY_RUN)',
        'log.info("instabox-keeper 启动：保活间隔 %ds，重启阈值 %ds（%.1f 小时），dry_run=%s",\n             KEEPALIVE_INTERVAL, RESTART_AFTER, RESTART_AFTER / 3600, DRY_RUN)\n'
        '    log.info("服务自愈：unit=%s health=%s 连续失败 %d 次触发，冷却 %ds",\n'
        '             SERVICE_NAME or "(关闭)", HEALTH_URL or KEEPALIVE_URL, HEALTH_FAIL_STREAK, HEALTH_REPAIR_COOLDOWN)',
        1)

    TARGET.write_text(src, "utf-8")
    print(f"[OK] 已写入 {TARGET}")

    import py_compile
    py_compile.compile(str(TARGET), doraise=True)
    print("[OK] 语法检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
