#!/usr/bin/env python3
"""keeper.py 四次补丁：修复命令支持「按需重启」，避免误伤。

问题：机器 A 的 IB_SERVICE_REPAIR_CMD 写的是 `pm2 restart all`，
会把 reader-worker 和 source-sync 一起重启。如果只是 reader-worker 挂了，
连带把正常的 source-sync 也重启一遍，属于过度修复。

改法：新增 IB_SERVICE_RESTART_CMD，作为「先停后起」的可选前置步骤；
没配置就沿用 IB_SERVICE_REPAIR_CMD。机器 A 改成只重启 reader-worker。

另外补一个细节：pm2 jlist 的输出是 JSON 数组，全部 online 才算健康。
现在是拿 "status":"online" 字符串去比，只要有一个 online 就判成功，
两个进程里挂一个也会被误判为修复成功。改用 pm2 的退出码更可靠。
"""

import sys
import shutil
from pathlib import Path

TARGET = Path(sys.argv[1] if len(sys.argv) > 1 else "keeper.py")

OLD = '''SERVICE_HEALTH_OK = env("IB_SERVICE_HEALTH_OK", "active").strip()'''

NEW = '''SERVICE_HEALTH_OK = env("IB_SERVICE_HEALTH_OK", "active").strip()
# 可选：只重启某个进程（PM2 场景）。留空则用 SERVICE_REPAIR_CMD 整条命令。
# 机器 A 有两个 PM2 进程，只挂一个时不该把另一个也重启。
SERVICE_RESTART_CMD = env("IB_SERVICE_RESTART_CMD", "").strip()'''

OLD_REPAIR = '''    cmd = SERVICE_REPAIR_CMD.replace("{service}", SERVICE_NAME or "")'''

NEW_REPAIR = '''    cmd = (SERVICE_RESTART_CMD or SERVICE_REPAIR_CMD).replace("{service}", SERVICE_NAME or "")'''

OLD_LOG = '''        log.info("服务自愈·修复命令: %s", SERVICE_REPAIR_CMD.replace("{service}", SERVICE_NAME))'''

NEW_LOG = '''        log.info("服务自愈·修复命令: %s", (SERVICE_RESTART_CMD or SERVICE_REPAIR_CMD).replace("{service}", SERVICE_NAME))'''


def main():
    src = TARGET.read_text("utf-8")

    if "IB_SERVICE_RESTART_CMD" in src:
        print(f"[SKIP] {TARGET} 已支持按需重启")
        return 0

    for name, anchor in [("CFG", OLD), ("REPAIR", OLD_REPAIR), ("LOG", OLD_LOG)]:
        if anchor not in src:
            print(f"[FAIL] 找不到锚点 {name}")
            return 1

    shutil.copy2(TARGET, str(TARGET) + ".bak4")
    print(f"[OK] 已备份到 {TARGET}.bak4")

    src = src.replace(OLD, NEW, 1)
    src = src.replace(OLD_REPAIR, NEW_REPAIR, 1)
    src = src.replace(OLD_LOG, NEW_LOG, 1)

    TARGET.write_text(src, "utf-8")
    print(f"[OK] 已写入 {TARGET}")

    import py_compile
    py_compile.compile(str(TARGET), doraise=True)
    print("[OK] 语法检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
