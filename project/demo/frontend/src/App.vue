<template>
  <div class="shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
            <circle cx="12" cy="5" r="2.6" fill="#04121F" />
            <circle cx="5" cy="18" r="2.6" fill="#04121F" fill-opacity="0.82" />
            <circle cx="19" cy="18" r="2.6" fill="#04121F" fill-opacity="0.82" />
            <path d="M12 7.6v3.4M12 11l-5.4 5M12 11l5.4 5" stroke="#04121F" stroke-width="1.8" stroke-linecap="round" />
          </svg>
        </div>
        <div class="brand-text">
          <div class="brand-name">DeliberFlow</div>
          <div class="brand-sub">多智能体共识收敛与可溯源决策工作台</div>
        </div>
      </div>

      <nav class="nav">
        <router-link
          v-for="item in nav"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: isActive(item.path) }"
        >
          {{ item.label }}
        </router-link>
      </nav>

      <div class="topbar-right">
        <span class="df-tag df-tag-success">
          <span class="df-dot" style="background: var(--df-success)"></span>
          模型在线
        </span>
        <span class="engine-note">LangGraph · 三模式</span>
      </div>
    </header>

    <main class="main">
      <router-view :key="route.fullPath" />
    </main>
  </div>
</template>

<script setup>
import { useRoute } from 'vue-router'

const route = useRoute()
const nav = [
  { path: '/setup', label: '新建会议' },
  { path: '/history', label: '历史存档' },
]

function isActive(path) {
  if (path === '/setup') return route.path.startsWith('/setup') || route.path.startsWith('/meeting')
  return route.path.startsWith(path)
}
</script>

<style scoped>
.shell {
  min-height: 100vh;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: 30;
  height: 56px;
  display: flex;
  align-items: center;
  gap: 32px;
  padding: 0 24px;
  background: var(--df-glass-translucent, rgba(11, 17, 32, 0.72));
  backdrop-filter: blur(14px) saturate(140%);
  -webkit-backdrop-filter: blur(14px) saturate(140%);
  border-bottom: 1px solid var(--df-glass-border);
  box-shadow: 0 1px 0 rgba(56, 189, 248, 0.06), 0 8px 24px rgba(0, 0, 0, 0.35);
}

.brand { display: flex; align-items: center; gap: 10px; min-width: 0; }

.brand-mark {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: linear-gradient(135deg, var(--df-primary) 0%, var(--df-primary-strong) 100%);
  color: var(--df-text-inverse);
  box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.45), 0 0 16px rgba(56, 189, 248, 0.35);
  display: grid;
  place-items: center;
}

.brand-text { min-width: 0; }
.brand-name {
  font-size: 15px;
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.1;
  color: var(--df-text);
}
.brand-sub { font-size: 11px; color: var(--df-text-muted); white-space: nowrap; }

.nav { display: flex; align-items: center; gap: 4px; height: 100%; }

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  padding: 0 12px;
  height: 100%;
  color: var(--df-text-secondary);
  font-size: 13px;
  font-weight: 500;
  border-radius: 8px 8px 0 0;
  transition: color 0.15s ease, background 0.15s ease;
}
.nav-item:hover { color: var(--df-text); background: rgba(56, 189, 248, 0.06); }
.nav-item.active,
.nav-item.router-link-active { color: var(--df-primary-ink); font-weight: 600; }
.nav-item.active::after,
.nav-item.router-link-active::after {
  content: '';
  position: absolute;
  left: 8px;
  right: 8px;
  bottom: -1px;
  height: 2px;
  border-radius: 2px 2px 0 0;
  background: linear-gradient(90deg, var(--df-primary) 0%, var(--df-primary-strong) 100%);
  box-shadow: 0 0 10px rgba(56, 189, 248, 0.75), 0 0 2px rgba(56, 189, 248, 0.9);
}

.topbar-right { margin-left: auto; display: flex; align-items: center; gap: 12px; }
.topbar-right .df-tag-success {
  text-shadow: 0 0 10px rgba(16, 185, 129, 0.35);
}
.engine-note { font-size: 11.5px; color: var(--df-text-muted); }

.main { min-height: calc(100vh - 56px); }

/* 窄屏：品牌与在线状态一行，导航另起一行，避免中文导航被压成竖排 */
@media (max-width: 760px) {
  .topbar {
    height: auto;
    min-height: 56px;
    flex-wrap: wrap;
    gap: 4px 12px;
    padding: 8px 14px;
  }
  .brand-name { white-space: nowrap; }
  .brand-sub { display: none; }
  .topbar-right { order: 1; gap: 8px; }
  .engine-note { display: none; }
  .nav {
    order: 2;
    flex: 0 0 100%;
    height: 34px;
    gap: 6px;
    border-top: 1px solid var(--df-border);
  }
  .nav-item { height: 34px; padding: 0 8px; white-space: nowrap; }
  .nav-item.active::after { left: 4px; right: 4px; bottom: 0; }
}

@media (max-width: 420px) {
  .topbar { padding: 8px 12px; }
  .brand { gap: 8px; }
  .brand-mark { width: 26px; height: 26px; border-radius: 7px; }
  .brand-name { font-size: 14px; }
}
</style>
