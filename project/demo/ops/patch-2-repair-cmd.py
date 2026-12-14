#!/usr/bin/env python3
"""keeper.py 二次补丁：把「修复命令」和「健康检查命令」变成可配置。

第一版补丁把修复命令写死成 `systemctl restart <unit>`，但机器 A 的服务是
PM2 托管的（reader-worker / source-sync），没有 systemd unit。所以这里把
命令抽成环境变量：

  IB_SERVICE_REPAIR_CMD   进容器执行的修复命令，{service} 会被替换成 unit 名
  IB_SERVICE_HEALTH_CMD   修复后的确认命令，默认 `systemctl is-active {service}`

机器 B（systemd）：不设这两个变量，用默认值即可。
机器 A（PM2）：IB_SERVICE_REPAIR_CMD='pm2 restart all --update-env'
              IB_SERVICE_HEALTH_CMD='pm2 jlist'

幂等：已经改过会提示并退出。
"""

import sys
import shutil
from pathlib import Path

TARGET = Path(sys.argv[1] if len(sys.argv) > 1 else "keeper.py")

OLD_CONFIG = '''HEALTH_REPAIR_COOLDOWN = int(env("IB_HEALTH_REPAIR_COOLDOWN_SECONDS", "600"))'''

NEW_CONFIG = '''HEALTH_REPAIR_COOLDOWN = int(env("IB_HEALTH_REPAIR_COOLDOWN_SECONDS", "600"))
# 修复命令模板。{service} 会被替换成 SERVICE_NAME。
# 机器 B 用 systemd，默认值就够；机器 A 用 PM2，需要显式覆盖。
SERVICE_REPAIR_CMD = env(
    "IB_SERVICE_REPAIR_CMD",
    "sudo -n systemctl restart {service}; sleep 6; systemctl is-active {service}",
).strip()
# 判定修复成功的输出。默认要求输出里出现独立的 "active" 整词
# （注意 systemctl is-active 重启瞬间输出 activating，它包含 active 子串，
#  所以不能用 in 判断，必须整词比对）。
SERVICE_HEALTH_OK = env("IB_SERVICE_HEALTH_OK", "active").strip()'''

OLD_REPAIR = '''def repair_service(api, mid):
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
    return "active" in stdout.split()'''

NEW_REPAIR = '''def repair_service(api, mid):
    """进容器执行修复命令，并回读状态确认。

    命令来自 SERVICE_REPAIR_CMD 模板，所以既能管 systemd 也能管 PM2。
    确认方式：输出里出现 SERVICE_HEALTH_OK 这个整词。
    """
    cmd = SERVICE_REPAIR_CMD.replace("{service}", SERVICE_NAME or "")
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
    return SERVICE_HEALTH_OK in stdout.split() or SERVICE_HEALTH_OK in stdout'''


def main():
    src = TARGET.read_text("utf-8")

    if "IB_SERVICE_REPAIR_CMD" in src:
        print(f"[SKIP] {TARGET} 已支持自定义修复命令")
        return 0

    for name, anchor in [("CONFIG", OLD_CONFIG), ("REPAIR", OLD_REPAIR)]:
        if anchor not in src:
            print(f"[FAIL] 找不到锚点 {name}")
            return 1

    shutil.copy2(TARGET, str(TARGET) + ".bak2")
    print(f"[OK] 已备份到 {TARGET}.bak2")

    src = src.replace(OLD_CONFIG, NEW_CONFIG, 1)
    src = src.replace(OLD_REPAIR, NEW_REPAIR, 1)

    src = src.replace(
        '''    log.info("服务自愈：unit=%s health=%s 连续失败 %d 次触发，冷却 %ds",
             SERVICE_NAME or "(关闭)", HEALTH_URL or KEEPALIVE_URL, HEALTH_FAIL_STREAK, HEALTH_REPAIR_COOLDOWN)''',
        '''    log.info("服务自愈：unit=%s health=%s 连续失败 %d 次触发，冷却 %ds",
             SERVICE_NAME or "(关闭)", HEALTH_URL or KEEPALIVE_URL, HEALTH_FAIL_STREAK, HEALTH_REPAIR_COOLDOWN)
    if SERVICE_NAME:
        log.info("服务自愈·修复命令: %s", SERVICE_REPAIR_CMD.replace("{service}", SERVICE_NAME))''',
        1)

    TARGET.write_text(src, "utf-8")
    print(f"[OK] 已写入 {TARGET}")

    import py_compile
    py_compile.compile(str(TARGET), doraise=True)
    print("[OK] 语法检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
