<script lang="ts">
  let { size = 24 }: { size?: number } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
  <path d="M5 9l4.5 15a2 2 0 0 0 3.7.3L16 18l2.8 6.3a2 2 0 0 0 3.7-.3L27 9" stroke="var(--primary)" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" />
  <circle cx="5" cy="7" r="3" fill="var(--surface-container-low)" stroke="var(--primary)" stroke-width="2.5" />
  <circle cx="27" cy="7" r="3" fill="var(--surface-container-low)" stroke="var(--primary)" stroke-width="2.5" />
</svg>
