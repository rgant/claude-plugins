#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/InvoiceTable.vue' <<'__CASE_FILE_END__'
<script setup lang="ts">
defineProps<{ invoices: { number: string; total: string; pdfUrl: string }[] }>();
</script>

<template>
  <table>
    <thead>
      <tr><th scope="col">Invoice</th><th scope="col">Total</th><th scope="col">File</th></tr>
    </thead>
    <tbody>
      <tr v-for="invoice in invoices" :key="invoice.number">
        <td>{{ invoice.number }}</td>
        <td>{{ invoice.total }}</td>
        <td><a :href="invoice.pdfUrl">Download PDF</a></td>
      </tr>
    </tbody>
  </table>
</template>
__CASE_FILE_END__
