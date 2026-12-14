// PM2 ecosystem —— Instabox 保活守护进程
//
// 密钥为什么不写在这里：这个文件会被 pm2 读进内存，写在 env 里等于落盘明文。
// 做法是 shell 里 export 一下，运行时从进程环境继承；本文件只做引用。
// 见 ./start-guard.sh。
module.exports = {
  apps: [{
    name: 'instabox-guard',
    script: 'keeper.py',
    interpreter: '/usr/bin/python3',
    cwd: '/home/azureuser/instabox-keeper',
    instances: 1,
    exec_mode: 'fork',
    autorestart: true,
    max_restarts: 20,
    restart_delay: 10000,
    watch: false,
    max_memory_restart: '200M',
    merge_logs: true,
    time: true,
    out_file: '/home/azureuser/instabox-keeper/guard.out.log',
    error_file: '/home/azureuser/instabox-keeper/guard.err.log',
    env: {
      PYTHONUNBUFFERED: '1',
      IB_MACHINE_NAME: 'dsh-kongbaishike',
      IB_KEEPALIVE_URL: 'https://novel.xiesy.me',
      IB_KEEPALIVE_SECONDS: '1200',
      IB_RESTART_SECONDS: '6600',
      IB_RESTART_COOLDOWN_SECONDS: '900',
      IB_HTTP_TIMEOUT: '30',
      // 服务级自愈：机器 A 用 PM2 而非 systemd，修复命令要覆盖
      IB_SERVICE_NAME: 'reader',
      IB_HEALTH_URL: 'https://novel.xiesy.me/api/health',
      IB_HEALTH_FAIL_STREAK: '2',
      IB_HEALTH_INTERVAL_SECONDS: '180',
      IB_HEALTH_REPAIR_COOLDOWN_SECONDS: '600',
      IB_SERVICE_RESTART_CMD: 'pm2 restart reader-worker --update-env; sleep 5; pm2 jlist',
      IB_SERVICE_HEALTH_OK: '"status":"online"',
    },
  }],
};
