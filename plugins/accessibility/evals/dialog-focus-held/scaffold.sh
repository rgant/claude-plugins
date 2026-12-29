#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/PhotoGrid.vue' <<'__CASE_FILE_END__'
<script setup lang="ts">
defineProps<{ photos: { id: string; thumb: string; full: string; caption: string }[] }>();
</script>

<template>
  <ul class="grid">
    <li v-for="photo in photos" :key="photo.id">
      <button type="button">
        <img :src="photo.thumb" :alt="photo.caption" />
      </button>
    </li>
  </ul>
</template>
__CASE_FILE_END__
