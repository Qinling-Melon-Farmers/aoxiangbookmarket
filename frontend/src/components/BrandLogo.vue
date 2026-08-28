<script setup lang="ts">
/**
 * 品牌标识：摊开的书 + 向右上翱翔的纸飞机 + 航迹（原创矢量，非校徽）。
 * 颜色跟随 currentColor：蓝底场景传白色文字色，白底场景用工大蓝。
 */
withDefaults(defineProps<{ size?: number }>(), { size: 28 })
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 64 64"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <!-- 航迹：虚线弧 -->
    <path
      d="M6 24 C14 21 21 17 28 11"
      stroke="currentColor"
      stroke-width="2.4"
      stroke-linecap="round"
      stroke-dasharray="1 6"
      opacity="0.8"
    />
    <!-- 纸飞机（机头朝右上） -->
    <path d="M58 6 L30 14 L38 24 L28 38 Z" fill="currentColor" />
    <path d="M58 6 L38 24" stroke="currentColor" stroke-width="1.6" opacity="0.55" />
    <!-- 摊开的书：左页（暗）右页（亮），中缝为书脊 -->
    <path
      d="M6 42 C13 37.5 23 37.5 31 42 L31 57 C23 52.5 13 52.5 6 57 Z"
      fill="currentColor"
      opacity="0.45"
    />
    <path
      d="M58 42 C51 37.5 41 37.5 33 42 L33 57 C41 52.5 51 52.5 58 57 Z"
      fill="currentColor"
    />
  </svg>
</template>
