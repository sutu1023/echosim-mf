<script setup lang="ts">
import Brand from './Brand.vue'
</script>
<template>
  <main class="login-layout">
    <section class="login-story">
      <Brand />
      <div class="story-content">
        <div class="signal-visual" aria-hidden="true">
          <i></i><i></i><i></i><i></i><i></i><b></b>
        </div>
        <h1>舆情推演<br />工作台</h1>
        <p>从一份背景材料出发，观察假设公告如何在不同群体之间传播。</p>
      </div>
      <p class="story-case">武汉大学品牌声誉案例</p>
    </section>
    <section class="login-panel">
      <slot />
    </section>
  </main>
</template>
