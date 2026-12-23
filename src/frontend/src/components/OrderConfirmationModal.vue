<script setup>
defineProps({
  form: { type: Object, required: true },
  quoteTotal: { type: Number, required: true },
  submitting: { type: Boolean, default: false },
  error: { type: String, default: '' },
})

defineEmits(['close', 'confirm'])

function money(value) {
  return `¥ ${Number(value || 0).toFixed(2)}`
}
</script>

<template>
  <div class="modal-backdrop" @click.self="$emit('close')">
    <section class="modal confirm-modal" role="dialog" aria-modal="true" aria-labelledby="confirmation-title">
      <button class="close" aria-label="关闭" @click="$emit('close')">×</button>
      <span>ORDER CONFIRMATION</span>
      <h2 id="confirmation-title">确认提交订单？</h2>
      <p class="confirm-tip">请核对以下订单信息。提交后工作人员将审核模型与参数，并与您确认最终价格。</p>
      <div class="confirm-order-box">
        <h3>订单信息</h3>
        <dl>
          <div><dt>耗材类型：</dt><dd>{{ form.materialName }}</dd></div>
          <div><dt>耗材颜色：</dt><dd>{{ form.color }}</dd></div>
          <div><dt>耗材用量：</dt><dd>{{ form.materialGrams }} 克</dd></div>
          <div><dt>加工时长：</dt><dd>{{ form.printHours }} 小时</dd></div>
          <div><dt>打印盘数：</dt><dd>{{ form.spoolCount }} 盘</dd></div>
          <div class="confirm-note"><dt>附加备注：</dt><dd>{{ form.notes || '无' }}</dd></div>
          <div class="confirm-price"><dt>预估报价：</dt><dd>{{ money(quoteTotal) }}</dd></div>
        </dl>
      </div>
      <p v-if="error" class="confirm-api-error">{{ error }}</p>
      <footer>
        <button class="secondary" :disabled="submitting" @click="$emit('close')">返回修改</button>
        <button class="primary" :disabled="submitting" @click="$emit('confirm')">
          {{ submitting ? '正在提交…' : '确认提交订单' }}
        </button>
      </footer>
    </section>
  </div>
</template>
