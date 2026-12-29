#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/ShareLink.vue' <<'__CASE_FILE_END__'
<script setup lang="ts">
const props = defineProps<{ url: string }>();

async function copy() {
  await navigator.clipboard.writeText(props.url);
}
</script>

<template>
  <div class="share">
    <code>{{ url }}</code>
    <button type="button" @click="copy">Copy link</button>
  </div>
</template>
__CASE_FILE_END__
