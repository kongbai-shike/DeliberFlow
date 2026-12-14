// PM2 ecosystem —— Instabox 保活守护进程（机器 B：kongbaihsike-instabox）
//
// 与 instabox-keeper（机器 A：dsh-kongbaishike）并存，互不干扰：
// 独立的 cwd、独立的 state.json、独立的 PM2 进程名。
// 密钥同样只从 secrets.env 经 start-guard.sh 注入环境，不写在这里。
module.exports = {
  apps: [{
    name: 'instabox-guard-b',
    script: 'keeper.py',
    interpreter: '/usr/bin/python3',
    cwd: '/home/azureuser/instabox-keeper-b',
    instances: 1,
    exec_mode: 'fork',
    autorestart: true,
    max_restarts: 20,
    restart_delay: 10000,
    watch: false,
    max_memory_restart: '200M',
    merge_logs: true,
    time: true,
    out_file: '/home/azureuser/instabox-keeper-b/guard.out.log',
    error_file: '/home/azureuser/instabox-keeper-b/guard.err.log',
    env: {
      PYTHONUNBUFFERED: '1',
      IB_MACHINE_ID: 'm_agq7gmgeagusrlgcltzbdhclj4',
      IB_MACHINE_NAME: 'kongbaihsike-instabox',
      IB_KEEPALIVE_URL: 'https://8000-agq7gmgeagusrlgcltzbdhclj4.instabox.tech',
      IB_TUNNEL_WARMUP_URL: 'https://8000-agq7gmgeagusrlgcltzbdhclj4.instabox.tech',
      IB_KEEPALIVE_SECONDS: '1200',
      IB_TUNNEL_WARMUP_SECONDS: '900',
      IB_RESTART_SECONDS: '6600',
      IB_RESTART_COOLDOWN_SECONDS: '900',
      IB_HTTP_TIMEOUT: '30',
      // 服务级自愈：公网连续失败 2 次就进容器 systemctl restart
      IB_SERVICE_NAME: 'meeting-demo',
      IB_HEALTH_URL: 'https://8000-agq7gmgeagusrlgcltzbdhclj4.instabox.tech/api/health',
      IB_HEALTH_FAIL_STREAK: '2',
      IB_HEALTH_INTERVAL_SECONDS: '180',
      IB_HEALTH_REPAIR_COOLDOWN_SECONDS: '600',
    },
  }],
};
