#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/QuantityField.vue' <<'__CASE_FILE_END__'
<script setup lang="ts">
import { computed } from 'vue';

const props = defineProps<{ stock: number }>();
const quantity = defineModel<number>({ default: 1 });
const overStock = computed(() => quantity.value > props.stock);
</script>

<template>
  <div class="field">
    <label for="quantity">Quantity</label>
    <input id="quantity" v-model.number="quantity" type="number" min="1" />
  </div>
</template>
__CASE_FILE_END__
