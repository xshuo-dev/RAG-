<script setup>
import { useRouter } from 'vue-router'

const router = useRouter()

function goHome() {
  router.push('/chat')
}
</script>

<template>
  <div class="not-found">
    <div class="nf-card">
      <div class="nf-code">404</div>
      <h2>页面不存在</h2>
      <p>你访问的页面未找到，可能是路径错误或该页面尚未开放。</p>
      <el-button type="primary" @click="goHome">返回首页</el-button>
    </div>
  </div>
</template>

<style scoped>
.not-found {
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f7fa;
}
.nf-card {
  text-align: center;
  background: #fff;
  padding: 48px 64px;
  border-radius: 12px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.06);
}
.nf-code {
  font-size: 64px;
  font-weight: 700;
  color: #409eff;
  line-height: 1;
}
.nf-card h2 {
  margin: 16px 0 8px;
  color: #303133;
}
.nf-card p {
  color: #909399;
  margin-bottom: 24px;
}
</style>
