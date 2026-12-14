#!/usr/bin/env python3
"""keeper.py 三次补丁：把健康检查从保活里拆出来，用更快的独立节奏。

问题：第一版补丁把健康检查塞进了 keepalive_once()，而保活间隔是 900 秒。
连续 2 次失败才修复 → 最坏 30 分钟才发现服务挂了，跟没有自愈差不多。

改法：健康检查独立成一个 fast loop，默认 180 秒一次。
连续失败 2 次 → 约 6 分钟内发现并修复。

顺带把 keepalive_once 里的健康逻辑摘掉，只留"打 URL + 查状态"，
两件事各司其职，日志也不再混在一起。

幂等：已经拆过会提示并退出。
"""

import sys
import shutil
from pathlib import Path

TARGET = Path(sys.argv[1] if len(sys.argv) > 1 else "keeper.py")

# ── 1. 新增配置 ──
OLD_CFG = '''HEALTH_FAIL_STREAK     = int(env("IB_HEALTH_FAIL_STREAK", "2"))   # 连续失败几次才动手'''
NEW_CFG = '''HEALTH_FAIL_STREAK     = int(env("IB_HEALTH_FAIL_STREAK", "2"))   # 连续失败几次才动手
# 健康检查的独立节奏。必须比保活（900s）快得多，否则"连续失败 2 次"
# 意味着要等半小时才发现服务挂了，自愈就失去意义。
HEALTH_INTERVAL        = int(env("IB_HEALTH_INTERVAL_SECONDS", "180"))'''

# ── 2. keepalive_once：摘掉健康检查，恢复成纯保活 ──
OLD_KA_HEAD = '''def keepalive_once(api, machine, state=None):
    """一轮保活 + 健康检查。返回 True 表示这一轮整体算成功。

    健康判定分两级：
      - health_ok=None  没测出来 / 机器刚唤醒，不做判断
      - health_ok=True  公网可达
      - health_ok=False 确认服务挂了，进入连续失败计数
    """
    if state is None:
        state = {}
    ok = False
    health_ok = None          # None=未判定；True=健康；False=确认挂了
'''

NEW_KA_HEAD = '''def health_check_once(api, machine, state):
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
'''

OLD_KA_MID = '''    # 1b) 精确健康端点：首页是 HTML 时，用它区分"页面在"和"API 在"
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
    try:'''

NEW_KA_MID = '''    # 2) 顺带查一次机器状态：既是"伪请求"，也能发现问题
    try:'''

# keepalive 里原来的 5xx 分支不再需要判定 health_ok，简化掉
OLD_KA_STATUS = '''        machine_state = m.get("state")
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
            ok = True'''

NEW_KA_STATUS = '''        machine_state = m.get("state")
        log.info("保活·状态 state=%s desiredState=%s runtime.ready=%s",
                 machine_state, m.get("desiredState"), (m.get("runtime") or {}).get("ready"))
        if machine_state in ("paused", "suspended"):
            log.warning("机器处于 %s —— 保活没赶上，尝试 resume", machine_state)
            resume_paused(api, machine["id"])
        elif machine_state == "stopped":
            log.warning("机器处于 stopped —— 尝试 start")
            start_and_wait(api, machine["id"])
        else:
            ok = True'''

# 删掉 keepalive 尾部那段服务自愈（已挪到 health_check_once）
OLD_KA_TAIL = '''    # 3) 服务级自愈：确认挂了、机器又确实在跑，才动手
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

NEW_KA_TAIL = '''    return ok'''

# ── 3. 主循环：加 next_health ──
OLD_LOOP_INIT = '''    next_keepalive   = 0.0    # 启动后立刻保活一次
    next_warmup      = 0.0    # 启动后立刻预热一次隧道'''

NEW_LOOP_INIT = '''    next_keepalive   = 0.0    # 启动后立刻保活一次
    next_warmup      = 0.0    # 启动后立刻预热一次隧道
    next_health      = 0.0    # 启动后立刻做一次健康检查'''

OLD_LOOP_CALL = '''                keepalive_once(api, machine, state)'''
NEW_LOOP_CALL = '''                keepalive_once(api, machine)'''

OLD_LOOP_AFTER_KA = '''            next_keepalive = time.time() + KEEPALIVE_INTERVAL
            state["last_keepalive_at"] = datetime.now(timezone.utc).isoformat()
            save_state(state)'''

NEW_LOOP_AFTER_KA = '''            next_keepalive = time.time() + KEEPALIVE_INTERVAL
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
            save_state(state)'''

OLD_SLEEP = '''        sleep_for = max(1.0, min(60.0, min(next_keepalive, next_warmup) - time.time()))'''
NEW_SLEEP = '''        sleep_for = max(1.0, min(60.0, min(next_keepalive, next_warmup, next_health) - time.time()))'''

OLD_STARTUP_LOG = '''    log.info("服务自愈：unit=%s health=%s 连续失败 %d 次触发，冷却 %ds",
             SERVICE_NAME or "(关闭)", HEALTH_URL or KEEPALIVE_URL, HEALTH_FAIL_STREAK, HEALTH_REPAIR_COOLDOWN)'''

NEW_STARTUP_LOG = '''    log.info("服务自愈：unit=%s health=%s 每 %ds 检查，连续失败 %d 次触发，冷却 %ds",
             SERVICE_NAME or "(关闭)", HEALTH_URL or KEEPALIVE_URL,
             HEALTH_INTERVAL, HEALTH_FAIL_STREAK, HEALTH_REPAIR_COOLDOWN)'''


def main():
    src = TARGET.read_text("utf-8")

    if "health_check_once" in src:
        print(f"[SKIP] {TARGET} 健康检查已拆分")
        return 0

    for name, anchor in [
        ("CFG", OLD_CFG), ("KA_HEAD", OLD_KA_HEAD), ("KA_MID", OLD_KA_MID),
        ("KA_STATUS", OLD_KA_STATUS), ("KA_TAIL", OLD_KA_TAIL),
        ("LOOP_INIT", OLD_LOOP_INIT), ("LOOP_CALL", OLD_LOOP_CALL),
        ("LOOP_AFTER_KA", OLD_LOOP_AFTER_KA), ("SLEEP", OLD_SLEEP),
        ("STARTUP_LOG", OLD_STARTUP_LOG),
    ]:
        if anchor not in src:
            print(f"[FAIL] 找不到锚点 {name}")
            return 1

    shutil.copy2(TARGET, str(TARGET) + ".bak3")
    print(f"[OK] 已备份到 {TARGET}.bak3")

    for old, new in [
        (OLD_CFG, NEW_CFG), (OLD_KA_HEAD, NEW_KA_HEAD), (OLD_KA_MID, NEW_KA_MID),
        (OLD_KA_STATUS, NEW_KA_STATUS), (OLD_KA_TAIL, NEW_KA_TAIL),
        (OLD_LOOP_INIT, NEW_LOOP_INIT), (OLD_LOOP_CALL, NEW_LOOP_CALL),
        (OLD_LOOP_AFTER_KA, NEW_LOOP_AFTER_KA), (OLD_SLEEP, NEW_SLEEP),
        (OLD_STARTUP_LOG, NEW_STARTUP_LOG),
    ]:
        src = src.replace(old, new, 1)

    TARGET.write_text(src, "utf-8")
    print(f"[OK] 已写入 {TARGET}")

    import py_compile
    py_compile.compile(str(TARGET), doraise=True)
    print("[OK] 语法检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
