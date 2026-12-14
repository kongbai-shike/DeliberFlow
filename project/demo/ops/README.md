# ops —— 部署与守护脚本

这个目录放的是**不随应用代码一起运行**的运维脚本，主要是 instabox 的保活/自愈守护。
归档在这里是为了重装或换机器时有据可查，不必再去 Azure 上翻历史。

## 目录内容

| 文件 | 说明 |
| --- | --- |
| `keeper-b.py` | 机器 B 守护脚本的**当前最终版本**（已含全部 4 个补丁） |
| `ecosystem-a.config.js` | 机器 A 守护进程的 PM2 配置（systemd 无关，服务用 PM2） |
| `ecosystem-b.config.js` | 机器 B 守护进程的 PM2 配置（服务用 systemd） |
| `patch-1-health.py` | 补丁 1：新增服务级自愈（健康判定 + 进容器重启） |
| `patch-2-repair-cmd.py` | 补丁 2：修复命令可配置（systemd / PM2 通用） |
| `patch-3-split-health.py` | 补丁 3：健康检查从保活循环里拆出来，独立 180s 节奏 |
| `patch-4-restart-cmd.py` | 补丁 4：支持只重启指定进程，避免 `pm2 restart all` 误伤 |

补丁脚本是**顺序执行**的，且都做了幂等检查（已打过会跳过）。重装时按编号顺序跑即可：

```bash
cd ~/instabox-keeper-b
python3 patch-1-health.py keeper.py
python3 patch-2-repair-cmd.py keeper.py
python3 patch-3-split-health.py keeper.py
python3 patch-4-restart-cmd.py keeper.py
python3 -c "import py_compile;py_compile.compile('keeper.py',doraise=True)"
./start-guard.sh
```

## 两台的差异

同一个 `keeper.py`，靠环境变量区分行为：

| 变量 | 机器 A（小说站） | 机器 B（会议 demo） |
| --- | --- | --- |
| `IB_SERVICE_NAME` | `reader` | `meeting-demo` |
| `IB_HEALTH_URL` | `https://novel.xiesy.me/api/health` | `https://8000-….instabox.tech/api/health` |
| `IB_SERVICE_RESTART_CMD` | `pm2 restart reader-worker --update-env; sleep 5; pm2 jlist` | 留空（走默认 `systemctl restart`） |
| `IB_SERVICE_HEALTH_OK` | `"status":"online"` | `active` |

## 关键节奏

```
KEEPALIVE_INTERVAL = 1200  # 20 分钟保活，对抗 30 分钟自动暂停
HEALTH_INTERVAL    = 180   # 3 分钟探活，对抗服务崩溃
HEALTH_FAIL_STREAK = 2     # 连续 2 次失败才修，避开瞬时抖动
RESTART_AFTER      = 6600  # 110 分钟主动重启，抢在平台 120 分钟强停之前
RESTART_COOLDOWN   = 900   # 两次重启至少隔 15 分钟
```

## 别踩这些坑

1. **`maxRunMinutes` 是 120，不是 480**。最早按 480 配成 27000 秒，导致主动重启从未触发过。
2. **健康检查不能塞进保活循环**。保活 900 秒一次，连续 2 次失败要等半小时，自愈就失去意义。
3. **`systemctl is-active` 的 `activating` 包含 `active` 子串**，必须按整词比对。
4. **机器 A 有两个 PM2 进程**，`pm2 restart all` 会把正常的那个也重启，要精确指定。
5. **容器重启不会恢复 `nohup` 启动的进程**，必须 `systemctl enable`。
