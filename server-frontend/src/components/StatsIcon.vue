<script setup>
defineProps({
  name: { type: String, required: true },
});
</script>

<template>
  <svg
    class="stats-icon"
    viewBox="0 0 24 24"
    aria-hidden="true"
    focusable="false"
  >
    <path
      v-if="name === 'warning'"
      d="M12 3.4 21.2 19.5H2.8L12 3.4Zm0 5.2v5.1m0 2.6h.01"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'check'"
      d="M5 12.5 9.5 17 19 7.5"
      fill="none"
      stroke="currentColor"
      stroke-width="2.2"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'value'"
      d="M12 3.5c4.7 0 8.5 1.6 8.5 3.6S16.7 10.7 12 10.7 3.5 9.1 3.5 7.1 7.3 3.5 12 3.5Zm8.5 5.2v3.1c0 2-3.8 3.6-8.5 3.6S3.5 13.8 3.5 11.8V8.7m17 4.7v3.1c0 2-3.8 3.6-8.5 3.6S3.5 18.5 3.5 16.5v-3.1"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
    />
    <path
      v-else-if="name === 'invested'"
      d="M4 8.5h16v10.2a1.8 1.8 0 0 1-1.8 1.8H5.8A1.8 1.8 0 0 1 4 18.7V8.5Zm3.2 0V6.8A2.3 2.3 0 0 1 9.5 4.5h5a2.3 2.3 0 0 1 2.3 2.3v1.7M4 12.2h16"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'profit'"
      d="M4 16.5 9.2 11l3.3 3.2L20 7.5M15.2 7.5H20V12"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'loss'"
      d="M4 7.5 9.2 13l3.3-3.2L20 16.5M15.2 16.5H20V12"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'roi'"
      d="M7.2 16.8 16.8 7.2M8.2 8.4a1.7 1.7 0 1 1-3.4 0 1.7 1.7 0 0 1 3.4 0Zm11 7.2a1.7 1.7 0 1 1-3.4 0 1.7 1.7 0 0 1 3.4 0Z"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
    />
    <path
      v-else-if="name === 'owned'"
      d="M7.2 5.2h9.6A1.7 1.7 0 0 1 18.5 6.9v12.2L12 16.2 5.5 19.1V6.9A1.7 1.7 0 0 1 7.2 5.2Z"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'chart'"
      d="M4.5 19.5h15M7 16.2V11m5 5.2V6.5m5 9.7v-7.4"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
    />
    <path
      v-else-if="name === 'history'"
      d="M12 7.2V12l3.2 2M12 4.5a7.5 7.5 0 1 1-6.6 4M5.2 4.8v3.8H9"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'snapshot'"
      d="M7.2 5.5h9.6A1.7 1.7 0 0 1 18.5 7.2v11.1a1.7 1.7 0 0 1-1.7 1.7H7.2a1.7 1.7 0 0 1-1.7-1.7V7.2A1.7 1.7 0 0 1 7.2 5.5ZM8.2 3.8v3.2m7.6-3.2v3.2M5.5 10.2h13"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
    />
    <path
      v-else-if="name === 'prune'"
      d="M5 7.2h14M9.2 7.2V5.6A1.4 1.4 0 0 1 10.6 4.2h2.8a1.4 1.4 0 0 1 1.4 1.4v1.6m-7.3 0 .8 11.2A1.6 1.6 0 0 0 9.9 19.8h4.2a1.6 1.6 0 0 0 1.6-1.4l.8-11.2"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'save'"
      d="M6.2 4.5h9.1L19.5 8.7v10.1a1.7 1.7 0 0 1-1.7 1.7H6.2a1.7 1.7 0 0 1-1.7-1.7V6.2A1.7 1.7 0 0 1 6.2 4.5Zm2.1 0v5.1h7.2V4.5M8.3 19.5v-5.2h7.4v5.2"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'price'"
      d="M4.8 12.2 12.2 4.8h6.3v6.3L11.1 18.5a1.8 1.8 0 0 1-2.5 0L4.8 14.7a1.8 1.8 0 0 1 0-2.5Zm11.1-4.3h.01"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'change'"
      d="M7.2 8.2h9.6M14.2 5.5 17.5 8.2 14.2 10.9M16.8 15.8H7.2M9.8 13.1 6.5 15.8 9.8 18.5"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'absolute'"
      d="M6.2 7.2h11.6M6.2 12h11.6M6.2 16.8h11.6"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
    />
    <path
      v-else-if="name === 'relative'"
      d="M7.2 16.8 16.8 7.2M8.2 8.4a1.7 1.7 0 1 1-3.4 0 1.7 1.7 0 0 1 3.4 0Zm11 7.2a1.7 1.7 0 1 1-3.4 0 1.7 1.7 0 0 1 3.4 0Z"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
    />
    <path
      v-else-if="name === 'set'"
      d="M5.2 7.2h13.6v11.1H5.2V7.2Zm2.2-2.4h9.2v2.4H7.4V4.8Z"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'art'"
      d="M12 4.5a7.5 7.5 0 1 0 0 15h1.4a2.1 2.1 0 0 0 0-4.2H12a1.6 1.6 0 0 1 0-3.2h3.4A4.1 4.1 0 0 0 19.5 8 7.5 7.5 0 0 0 12 4.5Zm-3.4 4.2h.01M8.2 13h.01m3.3-5.3h.01"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
    />
    <path
      v-else-if="name === 'storage'"
      d="M4.5 8.2 12 4.5l7.5 3.7v9.1L12 21l-7.5-3.7V8.2Zm0 0L12 12l7.5-3.8M12 12v9"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'all'"
      d="M5 5.5h6.2v6.2H5V5.5Zm7.8 0H19v6.2h-6.2V5.5ZM5 13.3h6.2V19.5H5v-6.2Zm7.8 0H19v6.2h-6.2v-6.2Z"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'collected'"
      d="M5.2 12.4 9.4 16.6 18.8 7.2"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'finance'"
      d="M4.5 9.2h15v9.1H4.5V9.2Zm2.2-3.4h10.6v3.4H6.7V5.8Zm3.1 7.2h4.4"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'trash'"
      d="M5 7.2h14M9.2 7.2V5.6A1.4 1.4 0 0 1 10.6 4.2h2.8a1.4 1.4 0 0 1 1.4 1.4v1.6m-7.3 0 .8 11.2A1.6 1.6 0 0 0 9.9 19.8h4.2a1.6 1.6 0 0 0 1.6-1.4l.8-11.2"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'chevronDown'"
      d="M6.5 9.2 12 14.8 17.5 9.2"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'chevronRight'"
      d="M9.2 6.5 14.8 12 9.2 17.5"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'chevronUp'"
      d="M6.5 14.8 12 9.2 17.5 14.8"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      v-else-if="name === 'rarity'"
      d="M12 3.8 14.4 9l5.8.6-4.4 3.8 1.3 5.7L12 16.4 6.9 19.1l1.3-5.7L3.8 9.6 9.6 9 12 3.8Z"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linejoin="round"
    />
  </svg>
</template>
