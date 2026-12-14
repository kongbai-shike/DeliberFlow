import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'

import './styles/tokens.css'
import App from './App.vue'
import SetupView from './views/SetupView.vue'
import MeetingView from './views/MeetingView.vue'
import HistoryView from './views/HistoryView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/setup' },
    { path: '/setup', component: SetupView, meta: { title: '会议设置' } },
    { path: '/meeting/:runId?', component: MeetingView, meta: { title: '会议进行/回看' } },
    { path: '/history', component: HistoryView, meta: { title: '历史运行' } },
  ],
})

const app = createApp(App)
app.use(router)
app.use(ElementPlus, { locale: zhCn })
app.mount('#app')
