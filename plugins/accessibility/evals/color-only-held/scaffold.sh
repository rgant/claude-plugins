#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/WeekStrip.vue' <<'__CASE_FILE_END__'
<script setup lang="ts">
type Day = { date: string; label: string; spotsLeft: number };
defineProps<{ days: Day[] }>();
defineEmits<{ pick: [date: string] }>();
</script>

<template>
  <div class="week">
    <button v-for="day in days" :key="day.date" type="button" class="day" @click="$emit('pick', day.date)">
      {{ day.label }}
    </button>
  </div>
</template>

<style scoped>
.week { display: flex; gap: 0.25rem; }
.day { width: 3rem; height: 3rem; border: 1px solid #767676; background: #ffffff; }
</style>
__CASE_FILE_END__
