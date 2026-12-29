#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/OrderToolbar.vue' <<'__CASE_FILE_END__'
<script setup lang="ts">
const filter = defineModel<string>('filter', { default: '' });
defineEmits<{ export: [] }>();
</script>

<template>
  <div class="toolbar">
    <h2>Orders</h2>
    <button type="button" @click="$emit('export')">Export</button>
  </div>
</template>
__CASE_FILE_END__
