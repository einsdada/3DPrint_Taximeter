<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import OrderConfirmationModal from '../components/OrderConfirmationModal.vue'
import { calculateQuote, createOrder, fetchMaterials } from '../services/visitorApi'

const MAX_MODEL_BYTES = 50 * 1024 * 1024
const MAX_IMAGE_BYTES = 10 * 1024 * 1024
const MODEL_EXTENSIONS = ['.stl', '.obj', '.3mf', '.step', '.stp']

const fallbackMaterials = [
  { id: null, name: 'PLA', colors: ['曜石黑', '象牙白'] },
]

const materials = ref(fallbackMaterials)
const form = reactive({
  materialId: null,
  materialName: 'PLA',
  color: '曜石黑',
  printHours: 6,
  materialGrams: 120,
  spoolCount: 1,
  notes: '',
  modelFile: null,
  referenceImage: null,
  modelFileName: '',
  imageFileName: '',
  imagePreview: '',
})
const modelInput = ref(null)
const imageInput = ref(null)
const quoteTotal = ref(null)
const quoteTime = ref('—')
const showConfirmation = ref(false)
const submitting = ref(false)
const createdOrderNumber = ref('')
const errorMessage = ref('')

const currentMaterial = computed(() => (
  materials.value.find((material) => material.id === form.materialId)
  || materials.value.find((material) => material.name === form.materialName)
  || materials.value[0]
))
const quotePayload = computed(() => ({
  material_id: currentMaterial.value?.id,
  color: form.color,
  print_hours: form.printHours,
  material_grams: form.materialGrams,
  spool_count: form.spoolCount,
}))

function money(value) {
  return value === null ? '待计算' : `¥ ${Number(value).toFixed(2)}`
}

function selectMaterial() {
  const material = currentMaterial.value
  if (!material) return
  form.materialId = material.id
  form.materialName = material.name
  form.color = material.colors[0] || ''
}

function selectModelFile(file) {
  if (!file) return
  if (!MODEL_EXTENSIONS.some((extension) => file.name.toLowerCase().endsWith(extension))) {
    errorMessage.value = '仅支持 STL、OBJ、3MF、STEP 或 STP 模型文件。'
    return
  }
  if (file.size > MAX_MODEL_BYTES) {
    errorMessage.value = '模型文件不能超过 50 MB。'
    return
  }
  errorMessage.value = ''
  form.modelFile = file
  form.modelFileName = file.name
}

function selectReferenceImage(file) {
  if (!file) return
  if (file.size > MAX_IMAGE_BYTES) {
    errorMessage.value = '参考图片不能超过 10 MB。'
    return
  }
  errorMessage.value = ''
  form.referenceImage = file
  form.imageFileName = file.name
  if (form.imagePreview) URL.revokeObjectURL(form.imagePreview)
  form.imagePreview = URL.createObjectURL(file)
}

function handlePaste(event) {
  const image = [...(event.clipboardData?.items || [])].find((item) => item.type.startsWith('image/'))
  if (image) selectReferenceImage(image.getAsFile())
}

async function loadMaterials() {
  try {
    const data = await fetchMaterials()
    if (!data.length) throw new Error('暂时没有可用耗材，请稍后再试。')
    materials.value = data
    form.materialId = data[0].id
    form.materialName = data[0].name
    form.color = data[0].colors[0] || ''
  } catch (error) {
    errorMessage.value = error.message
  }
}

async function refreshQuote() {
  errorMessage.value = ''
  if (!currentMaterial.value?.id) {
    errorMessage.value = '未能从后端加载耗材，请刷新页面后重试。'
    return
  }
  try {
    const data = await calculateQuote(quotePayload.value)
    quoteTotal.value = Number(data.total)
    quoteTime.value = new Date(data.quoted_at).toLocaleString('zh-CN', { hour12: false })
  } catch (error) {
    errorMessage.value = error.message
  }
}

function openConfirmation() {
  if (quoteTotal.value === null) {
    errorMessage.value = '请先点击“计算报价”获取后端报价。'
    return
  }
  errorMessage.value = ''
  showConfirmation.value = true
}

async function submitOrder() {
  submitting.value = true
  errorMessage.value = ''
  try {
    const data = await createOrder({
      ...quotePayload.value,
      notes: form.notes,
      model_file: form.modelFile,
      reference_image: form.referenceImage,
    })
    createdOrderNumber.value = data.order_number
    quoteTotal.value = Number(data.estimated_price)
    showConfirmation.value = false
  } catch (error) {
    errorMessage.value = error.message
  } finally {
    submitting.value = false
  }
}

watch(quotePayload, () => { quoteTotal.value = null }, { deep: true })

onMounted(() => {
  document.addEventListener('paste', handlePaste)
  loadMaterials()
})

onBeforeUnmount(() => {
  document.removeEventListener('paste', handlePaste)
  if (form.imagePreview) URL.revokeObjectURL(form.imagePreview)
})
</script>

<template>
  <main class="quote-page">
    <section class="quote-intro">
      <span>INSTANT QUOTE</span>
      <h1>3D 打印计价系统</h1>
      <p>填写打印参数，即刻获得由后端统一计算的透明报价。</p>
    </section>

    <section class="quote-card">
      <div class="form-side">
        <div class="section-title"><div><h2>打印信息</h2><p>填写模型与打印要求</p></div></div>
        <div class="print-form-sections">
          <section class="print-field-group">
            <h3>耗材选择</h3>
            <div class="material-fields">
              <label>耗材类型
                <select v-model="form.materialId" @change="selectMaterial">
                  <option v-for="material in materials" :key="material.name" :value="material.id">{{ material.name }}</option>
                </select>
              </label>
              <label>耗材颜色
                <select v-model="form.color">
                  <option v-for="color in currentMaterial?.colors || []" :key="color">{{ color }}</option>
                </select>
              </label>
            </div>
          </section>

          <section class="print-field-group">
            <h3>打印参数</h3>
            <div class="parameter-fields">
              <label>打印时间<span>小时</span><input v-model.number="form.printHours" min="0.01" step="0.5" type="number"></label>
              <label>耗材用量<span>克</span><input v-model.number="form.materialGrams" min="0.01" step="1" type="number"></label>
              <label>打印盘数<span>盘</span><input v-model.number="form.spoolCount" min="1" step="1" type="number"></label>
            </div>
          </section>

          <section class="print-field-group model-field-group">
            <div class="model-group-heading"><h3>模型资料</h3><span>支持模型文件与参考截图</span></div>
            <div class="upload-grid">
              <button class="dropzone" @click="modelInput.click()" @dragover.prevent @drop.prevent="selectModelFile($event.dataTransfer.files[0])">
                <b>＋</b><span>{{ form.modelFileName || '拖入或选择模型文件' }}</span><small>STL、OBJ、3MF、STEP、STP，最大 50MB</small>
              </button>
              <input ref="modelInput" hidden type="file" accept=".stl,.obj,.3mf,.step,.stp" @change="selectModelFile($event.target.files[0])">
              <button class="dropzone image" @click="imageInput.click()">
                <b v-if="!form.imagePreview">⌘</b><img v-else :src="form.imagePreview" alt="参考图预览"><span>{{ form.imageFileName || '粘贴或选择模型截图' }}</span><small>支持 Ctrl + V 快速粘贴</small>
              </button>
              <input ref="imageInput" hidden type="file" accept="image/*" @change="selectReferenceImage($event.target.files[0])">
            </div>
          </section>

          <section class="print-field-group notes-field-group">
            <h3>备注</h3>
            <label class="note">补充说明<textarea v-model="form.notes" rows="3" placeholder="请补充期望交付时间、表面质量、支撑、装配等要求…"></textarea></label>
          </section>
        </div>
      </div>

      <aside class="price-side">
        <div class="section-title"><div><h2>报价信息</h2><p>修改参数后请重新计算报价</p></div></div>
        <div class="quote-sheet-box">
          <div class="quote-preview-title"><h3>报价单</h3></div>
          <dl class="compact-quote-list">
            <div><dt>报价时间：</dt><dd>{{ quoteTime }}</dd></div>
            <div><dt>耗材类型：</dt><dd>{{ form.materialName }}</dd></div>
            <div><dt>耗材颜色：</dt><dd>{{ form.color || '暂无可选颜色' }}</dd></div>
            <div><dt>加工时长：</dt><dd>{{ form.printHours }} 小时</dd></div>
            <div><dt>耗材用量：</dt><dd>{{ form.materialGrams }} 克</dd></div>
            <div><dt>打印盘数：</dt><dd>{{ form.spoolCount }} 盘</dd></div>
            <div class="note-row"><dt>附加备注：</dt><dd>{{ form.notes || '无' }}</dd></div>
          </dl>
          <div class="compact-quote-total"><span>报价金额：</span><strong>{{ money(quoteTotal) }}</strong></div>
        </div>
        <div class="submit-actions">
          <button class="secondary" @click="refreshQuote">计算报价</button>
          <button class="primary" :disabled="quoteTotal === null" @click="openConfirmation">提交订单</button>
        </div>
      </aside>
    </section>

    <div v-if="createdOrderNumber" class="success-banner">
      <span>✓</span><div><b>订单提交成功</b><p>您的订单号：<strong>{{ createdOrderNumber }}</strong>，请妥善保存。</p></div><button aria-label="关闭" @click="createdOrderNumber = ''">×</button>
    </div>
    <div v-if="errorMessage && !showConfirmation" class="api-error-banner">
      <b>操作失败</b><span>{{ errorMessage }}</span><button aria-label="关闭" @click="errorMessage = ''">×</button>
    </div>

    <OrderConfirmationModal
      v-if="showConfirmation"
      :form="form"
      :quote-total="quoteTotal"
      :submitting="submitting"
      :error="errorMessage"
      @close="showConfirmation = false"
      @confirm="submitOrder"
    />
  </main>
</template>
