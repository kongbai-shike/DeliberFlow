<template>
  <div class="shell">
    <aside class="rail">
      <div class="brand">
        <div class="brand-mark">圆桌</div>
        <div class="brand-sub">多智能体决策系统</div>
      </div>

      <nav class="nav">
        <router-link
          v-for="item in nav"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: isActive(item.path) }"
        >
          <span class="nav-index">{{ item.index }}</span>
          <span class="nav-label">{{ item.label }}</span>
        </router-link>
      </nav>

      <div class="rail-foot">
        <div class="rail-meta">
          <div class="eyebrow">Engine</div>
          <div class="rail-meta-line">LangGraph · 三模式</div>
        </div>
      </div>
    </aside>

    <main class="main">
      <router-view />
    </main>
  </div>
</template>

<script setup>
import { useRoute } from 'vue-router'

const route = useRoute()
const nav = [
  { path: '/setup', label: '会议设置', index: '01' },
  { path: '/history', label: '历史运行', index: '02' },
]

function isActive(path) {
  if (path === '/history') return route.path.startsWith('/history')
  return route.path.startsWith('/setup') || route.path.startsWith('/meeting')
}
</script>

<style scoped>
.shell {
  display: flex;
  min-height: 100vh;
  background: var(--paper);
}

/* 左侧：文档目录式的窄栏，不用图标、不用选中色块 */
.rail {
  flex: 0 0 196px;
  display: flex;
  flex-direction: column;
  padding: 28px 0 20px;
  border-right: 1px solid var(--rule);
  position: sticky;
  top: 0;
  height: 100vh;
  background: var(--paper);
}
.brand {
  padding: 0 22px 22px;
  border-bottom: 1px solid var(--rule);
  margin-bottom: 18px;
}
.brand-mark {
  font-family: var(--font-serif);
  font-size: 20px;
  font-weight: 600;
  letter-spacing: 0.16em;
  color: var(--ink);
}
.brand-sub {
  margin-top: 4px;
  font-size: 11.5px;
  letter-spacing: 0.08em;
  color: var(--ink-faint);
}
.nav {
  display: flex;
  flex-direction: column;
}
.nav-item {
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 9px 22px;
  text-decoration: none;
  color: var(--ink-muted);
  font-size: 13.5px;
  border-left: 2px solid transparent;
  transition: color 0.15s ease, border-color 0.15s ease;
}
.nav-item:hover { color: var(--ink); }
.nav-item.active {
  color: var(--ink);
  border-left-color: var(--accent);
  font-weight: 600;
}
.nav-index {
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--ink-faint);
  letter-spacing: 0.04em;
}
.nav-item.active .nav-index { color: var(--accent); }
.rail-foot {
  margin-top: auto;
  padding: 0 22px;
}
.rail-meta { border-top: 1px solid var(--rule); padding-top: 14px; }
.rail-meta-line {
  font-size: 11.5px;
  color: var(--ink-faint);
  margin-top: 4px;
  font-family: var(--font-mono);
}
.main {
  flex: 1;
  min-width: 0;
  padding: 34px 40px 64px;
  max-width: 1320px;
}

@media (max-width: 900px) {
  .shell { flex-direction: column; }
  .rail {
    position: static;
    height: auto;
    flex: none;
    border-right: 0;
    border-bottom: 1px solid var(--rule);
    padding: 18px 0 0;
  }
  .brand { border-bottom: 0; padding-bottom: 12px; }
  .nav { flex-direction: row; gap: 4px; padding: 0 14px 10px; }
  .nav-item { border-left: 0; border-bottom: 2px solid transparent; padding: 6px 10px; }
  .nav-item.active { border-left-color: transparent; border-bottom-color: var(--accent); }
  .rail-foot { display: none; }
  .main { padding: 20px 16px 48px; }
}
</style>
