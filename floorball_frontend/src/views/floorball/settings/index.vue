<template>
  <div class="settings-page">
    <div class="page-header">
      <h2><setting-outlined /> AI 配置</h2>
      <p class="page-desc"
        >配置 AI 能力：阿里云 RAG 智能分析（默认），未配置时降级使用下方 AI 服务商</p
      >
    </div>

    <a-spin :spinning="loading" tip="加载中...">
      <!-- 阿里云 RAG 配置 -->
      <div class="aliyun-section">
        <div class="aliyun-header">
          <div class="aliyun-title">
            <cloud-server-outlined />
            <h3>阿里云 RAG 配置</h3>
            <a-tag :color="aliyunConfig.has_api_key ? 'success' : 'default'">
              {{ aliyunConfig.has_api_key ? '已配置' : '未配置' }}
            </a-tag>
          </div>
          <p class="aliyun-desc">
            配置后启用向量检索（EMBED_MODEL）、视觉理解（VL_MODEL）与报告生成（REPORT_MODEL）；
            未配置 Key 时自动降级为关键词检索 + 下方 AI 服务商。保存会写入 .env，重启后端后保留。
          </p>
        </div>

        <div class="form-area">
          <div class="form-section" v-for="field in aliyunFields" :key="field.key">
            <div class="field-icon-wrap" :style="{ background: field.bg }">
              <component :is="field.icon" />
            </div>
            <div class="field-content">
              <div class="field-label">{{ field.label }}</div>
              <div class="field-desc">{{ field.desc }}</div>
              <div class="field-control">
                <template v-if="field.key === 'api_key'">
                  <a-input-password
                    v-model:value="aliyunConfig.api_key"
                    :placeholder="
                      aliyunConfig.has_api_key ? '•••••••• 已配置，留空则保留' : 'sk-...'
                    "
                    allow-clear
                    class="field-input"
                  />
                </template>
                <template v-else>
                  <a-input
                    v-model:value="(aliyunConfig as any)[field.key]"
                    :placeholder="field.placeholder"
                    class="field-input"
                  />
                </template>
              </div>
            </div>
          </div>
        </div>

        <div class="aliyun-actions">
          <a-button type="primary" :loading="aliyunSaving" @click="handleAliyunSave">
            <template #icon><save-outlined /></template>
            保存阿里云配置
          </a-button>
          <a-button :loading="aliyunTestLoading" @click="handleAliyunTest">
            <template #icon><thunderbolt-outlined /></template>
            测试连接
          </a-button>
          <a-button @click="handleAliyunReset">
            <template #icon><undo-outlined /></template>
            重置
          </a-button>
        </div>
        <transition name="fade">
          <a-alert
            v-if="aliyunTestResult"
            :type="aliyunTestResult.success ? 'success' : 'error'"
            closable
            :message="aliyunTestResult.message"
            style="margin-top: 10px; border-radius: 6px"
            @close="aliyunTestResult = null"
          />
        </transition>
      </div>

      <!-- AI Provider（降级服务商） -->
      <div class="provider-section">
        <a-divider style="margin: 72px 0 24px" />
        <div class="provider-header">
          <div class="provider-title">
            <robot-outlined />
            <h3>AI Provider 配置</h3>
            <a-tag color="orange">降级服务商</a-tag>
          </div>
          <p class="provider-desc">
            当上方阿里云 RAG 未配置 API Key 时，使用这里选择的服务商作为降级方案生成报告。
          </p>
        </div>

        <!-- Provider 切换标签 -->
        <div class="provider-tabs" v-if="providers.length">
          <div
            v-for="(prov, idx) in providers"
            :key="prov.name + idx"
            class="provider-tab"
            :class="{ active: activeTabIdx === idx }"
            @click="activeTabIdx = idx"
          >
            <div class="provider-tab-body">
              <div class="provider-tab-icon">
                <robot-outlined />
              </div>
              <div class="provider-tab-info">
                <span class="provider-tab-name">{{ prov.name }}</span>
                <div class="provider-tab-meta">
                  <a-badge :status="prov.has_api_key ? 'success' : 'default'" />
                  <span>{{ prov.has_api_key ? '已配置' : '未配置' }}</span>
                  <a-tag v-if="prov.builtin" color="blue" size="small" style="margin-left: 6px"
                    >内置</a-tag
                  >
                  <a-tag v-else color="orange" size="small" style="margin-left: 6px">自定义</a-tag>
                </div>
              </div>
            </div>
            <div
              v-if="!prov.builtin"
              class="provider-tab-close"
              @click.stop="handleDelete(prov.name, idx)"
            >
              <close-outlined />
            </div>
          </div>

          <div class="provider-tab add-tab" @click="handleAdd">
            <plus-outlined />
            <span>添加服务商</span>
          </div>
        </div>

        <!-- 表单区域 -->
        <div class="form-area" v-if="currentProvider">
          <div class="form-section" v-for="field in formFields" :key="field.key">
            <div class="field-icon-wrap" :style="{ background: field.bg }">
              <component :is="field.icon" />
            </div>
            <div class="field-content">
              <div class="field-label">{{ field.label }}</div>
              <div class="field-desc">{{ field.desc }}</div>
              <div class="field-control">
                <template v-if="field.key === 'name'">
                  <a-input
                    v-if="!currentProvider.builtin"
                    v-model:value="currentProvider.name"
                    placeholder="输入服务商名称"
                    class="field-input"
                  />
                  <a-input v-else :value="currentProvider.name" disabled class="field-input" />
                </template>

                <template v-else-if="field.key === 'api_key'">
                  <a-input-password
                    v-model:value="currentProvider.api_key"
                    :placeholder="
                      currentProvider.has_api_key ? '•••••••• 已配置，留空则保留' : 'sk-...'
                    "
                    allow-clear
                    class="field-input"
                  />
                </template>

                <template v-else-if="field.key === 'status'">
                  <div class="status-row">
                    <a-tag
                      :color="currentProvider.has_api_key ? 'success' : 'default'"
                      style="padding: 2px 12px; border-radius: 4px"
                    >
                      <template #icon>
                        <check-circle-outlined v-if="currentProvider.has_api_key" />
                        <close-circle-outlined v-else />
                      </template>
                      {{ currentProvider.has_api_key ? 'API Key 已配置' : 'API Key 未配置' }}
                    </a-tag>
                    <a-button
                      :loading="testLoading[activeTabIdx]"
                      :disabled="!currentProvider.api_key && !currentProvider.has_api_key"
                      @click="handleTest"
                      class="test-btn"
                    >
                      <template #icon><thunderbolt-outlined /></template>
                      测试连接
                    </a-button>
                    <a-popconfirm
                      v-if="!currentProvider.builtin"
                      title="确定删除这个服务商？"
                      @confirm="handleDelete(currentProvider.name, activeTabIdx)"
                    >
                      <a-button danger class="delete-btn">
                        <template #icon><delete-outlined /></template>
                        删除此服务商
                      </a-button>
                    </a-popconfirm>
                  </div>
                  <transition name="fade">
                    <a-alert
                      v-if="testResult[activeTabIdx]"
                      :type="testResult[activeTabIdx]?.success ? 'success' : 'error'"
                      closable
                      :message="testResult[activeTabIdx]?.message"
                      style="margin-top: 10px; border-radius: 6px"
                      @close="testResult[activeTabIdx] = null"
                    />
                  </transition>
                </template>

                <template v-else>
                  <a-input
                    v-model:value="(currentProvider as any)[field.key]"
                    :placeholder="field.placeholder"
                    class="field-input"
                  />
                </template>
              </div>
            </div>
          </div>
        </div>

        <a-empty v-else description="暂无 AI Provider，请点击上方「添加服务商」" />

        <!-- 底部操作栏 -->
        <div class="bottom-bar" v-if="providers.length">
          <a-divider style="margin: 0 0 20px" />

          <div class="active-selector">
            <span class="active-label"><check-circle-outlined /> 当前使用的 AI 服务商：</span>
            <a-radio-group v-model:value="activeProvider" button-style="solid" size="large">
              <a-radio-button v-for="prov in providers" :key="prov.name" :value="prov.name">
                <template #default> <robot-outlined /> {{ prov.name }} </template>
              </a-radio-button>
            </a-radio-group>
          </div>

          <div class="action-buttons">
            <a-button type="primary" size="large" :loading="saving" @click="handleSave">
              <template #icon><save-outlined /></template>
              保存配置
            </a-button>
            <a-button size="large" @click="handleReset">
              <template #icon><undo-outlined /></template>
              重置
            </a-button>
          </div>
        </div>
      </div>
    </a-spin>
  </div>
</template>

<script lang="ts" setup>
  import { ref, reactive, computed, onMounted } from 'vue';
  import { message } from 'ant-design-vue';
  import {
    SettingOutlined,
    RobotOutlined,
    PlusOutlined,
    CloseOutlined,
    DeleteOutlined,
    CheckCircleOutlined,
    CloseCircleOutlined,
    ThunderboltOutlined,
    SaveOutlined,
    UndoOutlined,
    ApiOutlined,
    KeyOutlined,
    TagOutlined,
    InfoCircleOutlined,
    CloudServerOutlined,
    EyeOutlined,
    FileTextOutlined,
    DatabaseOutlined,
  } from '@ant-design/icons-vue';
  import {
    getAiProvidersApi,
    updateAiProvidersApi,
    deleteAiProviderApi,
    testAiProviderApi,
    getAliyunConfigApi,
    updateAliyunConfigApi,
    testAliyunApi,
    ProviderItem,
    ProviderTestResult,
    AliyunConfig,
    AliyunUpdatePayload,
  } from '@/api/floorball/settings';

  interface ProviderForm extends ProviderItem {
    api_key: string;
  }

  const formFields = [
    {
      key: 'name',
      label: '服务商名称',
      desc: '唯一标识，内置服务商不可修改',
      icon: InfoCircleOutlined,
      bg: '#e6f7ff',
    },
    {
      key: 'base_url',
      label: 'API 地址',
      desc: 'AI 服务商的接口地址，所有服务商均使用 OpenAI 兼容格式',
      placeholder: 'https://api.deepseek.com/beta',
      icon: ApiOutlined,
      bg: '#f6ffed',
    },
    {
      key: 'model',
      label: '模型名称',
      desc: '用于生成报告内容的 AI 模型，如 deepseek-chat、gpt-4o、qwen-plus 等',
      placeholder: 'deepseek-chat',
      icon: TagOutlined,
      bg: '#fff7e6',
    },
    {
      key: 'api_key',
      label: 'API Key',
      desc: 'API 密钥，保存后不会明文返回。留空则保留已有密钥',
      icon: KeyOutlined,
      bg: '#fff0f6',
    },
    {
      key: 'status',
      label: '连接状态',
      desc: '测试当前配置能否正常连接 AI 服务',
      icon: ThunderboltOutlined,
      bg: '#f0f5ff',
    },
  ];

  const aliyunFields = [
    {
      key: 'api_key',
      label: 'API Key',
      desc: '阿里云 DashScope / MaaS API 密钥，留空则保留已配置的 Key',
      icon: KeyOutlined,
      bg: '#fff0f6',
    },
    {
      key: 'base_url',
      label: 'API 地址',
      desc: 'OpenAI 兼容端点，私有 MaaS 实例请填自己的地址',
      placeholder: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
      icon: ApiOutlined,
      bg: '#f6ffed',
    },
    {
      key: 'vl_model',
      label: '视觉模型（VL_MODEL）',
      desc: '看热力图 / 轨迹图等图片的视觉语言模型',
      placeholder: 'qwen-vl-plus',
      icon: EyeOutlined,
      bg: '#e6fffb',
    },
    {
      key: 'llm_model',
      label: '检索词模型（LLM_MODEL）',
      desc: '生成知识库检索词，要求快',
      placeholder: 'qwen-plus',
      icon: TagOutlined,
      bg: '#fff7e6',
    },
    {
      key: 'report_model',
      label: '报告生成模型（REPORT_MODEL）',
      desc: '最终报告分析，质量优先，支持思考模式',
      placeholder: 'glm-5.2',
      icon: FileTextOutlined,
      bg: '#f9f0ff',
    },
    {
      key: 'embed_model',
      label: '向量模型（EMBED_MODEL）',
      desc: 'RAG 向量检索用的 embedding 模型',
      placeholder: 'text-embedding-v3',
      icon: DatabaseOutlined,
      bg: '#f0f5ff',
    },
  ];

  const loading = ref(false);
  const saving = ref(false);
  const providers = ref<ProviderForm[]>([]);
  const originalSnapshot = ref('');
  const activeProvider = ref('');
  const activeTabIdx = ref(0);
  const testResult = reactive<Record<number, ProviderTestResult | null>>({});
  const testLoading = reactive<Record<number, boolean>>({});

  const aliyunConfig = ref<AliyunConfig & { api_key: string }>({
    has_api_key: false,
    base_url: '',
    vl_model: '',
    llm_model: '',
    report_model: '',
    embed_model: '',
    api_key: '',
  });
  const aliyunSaving = ref(false);
  const aliyunTestLoading = ref(false);
  const aliyunTestResult = ref<ProviderTestResult | null>(null);

  const currentProvider = computed(() => providers.value[activeTabIdx.value]);

  async function loadProviders() {
    loading.value = true;
    try {
      const res = await getAiProvidersApi();
      providers.value = res.providers.map((p) => ({ ...p, api_key: '' }));
      activeProvider.value = res.active;
      activeTabIdx.value = 0;
      takeSnapshot();
    } catch {
      message.error('获取 AI Provider 配置失败，请检查后端是否运行');
    } finally {
      loading.value = false;
    }
  }

  function takeSnapshot() {
    originalSnapshot.value = JSON.stringify(providers.value) + '|' + activeProvider.value;
  }

  async function handleSave() {
    saving.value = true;
    try {
      const payload = {
        providers: providers.value.map((p) => ({
          name: p.name,
          ...(p.api_key ? { api_key: p.api_key } : {}),
          base_url: p.base_url,
          model: p.model,
        })),
        active: activeProvider.value,
      };
      await updateAiProvidersApi(payload);
      message.success({ content: '配置已保存', key: 'save' });
      await loadProviders();
    } catch {
      message.error('保存失败，请重试');
    } finally {
      saving.value = false;
    }
  }

  function handleAdd() {
    const name = `custom-${Date.now()}`;
    providers.value.push({
      name,
      builtin: false,
      has_api_key: false,
      base_url: '',
      model: '',
      api_key: '',
    });
    activeTabIdx.value = providers.value.length - 1;
  }

  async function handleDelete(name: string, idx: number) {
    try {
      await deleteAiProviderApi(name);
    } catch {
      // 后端可能已重启丢失状态，但前端仍需删除
    }
    providers.value.splice(idx, 1);
    if (activeProvider.value === name) {
      activeProvider.value = providers.value[0]?.name || '';
    }
    if (activeTabIdx.value >= providers.value.length) {
      activeTabIdx.value = Math.max(0, providers.value.length - 1);
    }
    message.success(`已删除 ${name}`);
  }

  async function handleTest() {
    const prov = currentProvider.value;
    if (!prov) return;
    const idx = activeTabIdx.value;
    testLoading[idx] = true;
    testResult[idx] = null;
    try {
      const result = await testAiProviderApi({
        name: prov.name,
        ...(prov.api_key ? { api_key: prov.api_key } : {}),
        base_url: prov.base_url,
        model: prov.model,
      });
      testResult[idx] = result;
    } catch {
      testResult[idx] = { success: false, message: '连接测试失败' };
    } finally {
      testLoading[idx] = false;
    }
  }

  function handleReset() {
    const [snapProviders, snapActive] = originalSnapshot.value.split('|');
    providers.value = JSON.parse(snapProviders);
    activeProvider.value = snapActive;
    activeTabIdx.value = 0;
  }

  async function loadAliyun() {
    try {
      const res = await getAliyunConfigApi();
      aliyunConfig.value = { ...res, api_key: '' };
    } catch {
      message.error('获取阿里云配置失败，请检查后端是否运行');
    }
  }

  async function handleAliyunSave() {
    aliyunSaving.value = true;
    try {
      const payload: AliyunUpdatePayload = {
        ...(aliyunConfig.value.api_key ? { api_key: aliyunConfig.value.api_key } : {}),
        base_url: aliyunConfig.value.base_url,
        vl_model: aliyunConfig.value.vl_model,
        llm_model: aliyunConfig.value.llm_model,
        report_model: aliyunConfig.value.report_model,
        embed_model: aliyunConfig.value.embed_model,
      };
      const res = await updateAliyunConfigApi(payload);
      aliyunConfig.value = { ...res, api_key: '' };
      message.success({ content: '阿里云配置已保存', key: 'aliyun-save' });
    } catch {
      message.error('保存阿里云配置失败，请重试');
    } finally {
      aliyunSaving.value = false;
    }
  }

  function handleAliyunReset() {
    loadAliyun();
  }

  async function handleAliyunTest() {
    aliyunTestLoading.value = true;
    aliyunTestResult.value = null;
    try {
      const payload: AliyunUpdatePayload = {
        ...(aliyunConfig.value.api_key ? { api_key: aliyunConfig.value.api_key } : {}),
        base_url: aliyunConfig.value.base_url,
        llm_model: aliyunConfig.value.llm_model,
      };
      const result = await testAliyunApi(payload);
      aliyunTestResult.value = result;
      if (result?.success) {
        message.success({ content: '阿里云连接测试成功', key: 'aliyun-test' });
      } else {
        message.error({ content: result?.message || '阿里云连接测试失败', key: 'aliyun-test' });
      }
    } catch (e: any) {
      // 优先展示后端返回的具体错误（如"未配置 API Key"），否则给通用提示
      const detail = e?.response?.data?.detail ?? '';
      aliyunTestResult.value = { success: false, message: detail || '连接测试失败' };
      message.error({ content: detail || '连接测试失败', key: 'aliyun-test' });
    } finally {
      aliyunTestLoading.value = false;
    }
  }

  onMounted(() => {
    loadProviders();
    loadAliyun();
  });
</script>

<style lang="less" scoped>
  .settings-page {
    max-width: 860px;
    margin: 0 auto;
    padding: 24px;
  }

  .page-header {
    margin-bottom: 28px;

    h2 {
      font-size: 22px;
      font-weight: 700;
      margin: 0 0 6px;
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .page-desc {
      color: @text-color-secondary;
      font-size: 14px;
      margin: 0;
      padding-left: 32px;
    }
  }

  .provider-tabs {
    display: flex;
    gap: 12px;
    margin-bottom: 24px;
    flex-wrap: wrap;
  }

  .provider-tab {
    flex: 1;
    min-width: 160px;
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 14px 16px;
    border: 2px solid @border-color-base;
    border-radius: 12px;
    cursor: pointer;
    transition: all 0.25s ease;
    background: @component-background;

    &:hover {
      border-color: @primary-color;
      transform: translateY(-1px);
    }

    &.active {
      border-color: @primary-color;
      background: fade(@primary-color, 4%);
      box-shadow: 0 2px 12px fade(@primary-color, 12%);
    }

    &.add-tab {
      flex: none;
      min-width: auto;
      justify-content: center;
      border-style: dashed;
      color: @text-color-secondary;
      gap: 6px;

      &:hover {
        color: @primary-color;
        border-color: @primary-color;
      }
    }

    .provider-tab-body {
      display: flex;
      align-items: center;
      gap: 12px;
      flex: 1;
      min-width: 0;
    }

    .provider-tab-close {
      width: 22px;
      height: 22px;
      border-radius: 6px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 12px;
      color: @text-color-secondary;
      flex-shrink: 0;
      transition: all 0.15s;

      &:hover {
        background: @error-color;
        color: #fff;
      }
    }

    .provider-tab-icon {
      width: 36px;
      height: 36px;
      border-radius: 10px;
      background: fade(@primary-color, 10%);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 18px;
      color: @primary-color;
      flex-shrink: 0;
    }

    .provider-tab-info {
      display: flex;
      flex-direction: column;
      gap: 2px;
      min-width: 0;
    }

    .provider-tab-name {
      font-weight: 600;
      font-size: 14px;
      word-break: break-all;
    }

    .provider-tab-meta {
      font-size: 12px;
      color: @text-color-secondary;
      display: flex;
      align-items: center;
      flex-wrap: wrap;
    }
  }

  .form-area {
    display: flex;
    flex-direction: column;
    gap: 16px;
    margin-bottom: 24px;
  }

  .form-section {
    display: flex;
    align-items: flex-start;
    gap: 16px;
    padding: 20px;
    background: @component-background;
    border: 1px solid @border-color-base;
    border-radius: 12px;
    transition: box-shadow 0.2s;

    &:hover {
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
    }

    .field-icon-wrap {
      width: 40px;
      height: 40px;
      border-radius: 10px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 18px;
      flex-shrink: 0;
      margin-top: 2px;
    }

    .field-content {
      flex: 1;
      min-width: 0;
    }

    .field-label {
      font-weight: 600;
      font-size: 14px;
      margin-bottom: 2px;
    }

    .field-desc {
      font-size: 12px;
      color: @text-color-secondary;
      margin-bottom: 10px;
    }

    .field-input {
      max-width: 520px;
      border-radius: 6px;
    }

    .status-row {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }

    .test-btn,
    .delete-btn {
      border-radius: 6px;
    }
  }

  .bottom-bar {
    background: @component-background;
    border: 1px solid @border-color-base;
    border-radius: 12px;
    padding: 20px 24px;
  }

  .active-selector {
    display: flex;
    align-items: center;
    gap: 16px;
    margin-bottom: 20px;
    flex-wrap: wrap;

    .active-label {
      font-weight: 500;
      font-size: 14px;
      white-space: nowrap;
      display: flex;
      align-items: center;
      gap: 6px;
    }
  }

  .action-buttons {
    display: flex;
    gap: 12px;
  }

  .aliyun-section {
    padding-bottom: 24px;
  }

  .aliyun-title {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 6px;

    h3 {
      font-size: 18px;
      font-weight: 700;
      margin: 0;
    }

    & > span {
      font-size: 20px;
      color: @primary-color;
    }
  }

  .aliyun-desc {
    color: @text-color-secondary;
    font-size: 13px;
    line-height: 1.6;
    margin: 0 0 20px;
  }

  .provider-header {
    margin-bottom: 20px;
  }

  .provider-title {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 6px;

    h3 {
      font-size: 18px;
      font-weight: 700;
      margin: 0;
    }

    & > span {
      font-size: 20px;
      color: @primary-color;
    }
  }

  .provider-desc {
    color: @text-color-secondary;
    font-size: 13px;
    line-height: 1.6;
    margin: 0;
  }

  .aliyun-actions {
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
  }

  .fade-enter-active,
  .fade-leave-active {
    transition: opacity 0.25s ease;
  }
  .fade-enter-from,
  .fade-leave-to {
    opacity: 0;
  }
</style>
