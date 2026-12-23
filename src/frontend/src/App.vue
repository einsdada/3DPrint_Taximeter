<script setup>
import VisitorQuoteView from './views/VisitorQuoteView.vue'
import { WEB_VERSION } from './version'
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <a class="brand" href="/" aria-label="返回 3D PrintQuote 首页">
        <span>3D</span>
        <b>PrintQuote</b>
      </a>
      <div class="user-state"><span class="status-dot"></span>在线计价服务</div>
    </header>

    <VisitorQuoteView />

    <footer class="visitor-footer">
      <div>
        <span class="footer-brand">3D</span>
        <p><b>PrintQuote</b><small>3D 打印计价与订单系统 · {{ WEB_VERSION }}</small></p>
      </div>
      <a class="admin-entry" href="/admin/">后台管理</a>
    </footer>
  </div>
</template>
