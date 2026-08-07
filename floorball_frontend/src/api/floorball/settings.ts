import { defHttp } from '@/utils/http/axios';

enum Api {
  AiProviders = '/api/settings/ai-providers',
  AiProvidersTest = '/api/settings/ai-providers/test',
  Aliyun = '/api/settings/aliyun',
  AliyunTest = '/api/settings/aliyun/test',
}

export interface ProviderItem {
  name: string;
  has_api_key: boolean;
  base_url: string;
  model: string;
  builtin: boolean;
}

export interface ProvidersResponse {
  providers: ProviderItem[];
  active: string;
}

export interface ProviderUpdatePayload {
  name: string;
  api_key?: string;
  base_url?: string;
  model?: string;
}

export interface ProviderListUpdatePayload {
  providers: ProviderUpdatePayload[];
  active: string;
}

export interface ProviderTestResult {
  success: boolean;
  message: string;
}

export interface ProviderTestPayload {
  name: string;
  api_key?: string;
  base_url?: string;
  model?: string;
}

export interface AliyunConfig {
  has_api_key: boolean;
  base_url: string;
  vl_model: string;
  llm_model: string;
  report_model: string;
  embed_model: string;
}

export interface AliyunUpdatePayload {
  api_key?: string;
  base_url?: string;
  vl_model?: string;
  llm_model?: string;
  report_model?: string;
  embed_model?: string;
}

/** 获取阿里云 RAG 配置 */
export const getAliyunConfigApi = () =>
  defHttp.get<AliyunConfig>(
    { url: Api.Aliyun },
    { isTransformResponse: false },
  );

/** 保存阿里云 RAG 配置（写入 .env 持久化） */
export const updateAliyunConfigApi = (data: AliyunUpdatePayload) =>
  defHttp.put<AliyunConfig>(
    { url: Api.Aliyun, data },
    { isTransformResponse: false },
  );

/** 测试阿里云连接 */
export const testAliyunApi = (data: AliyunUpdatePayload) =>
  defHttp.post<ProviderTestResult>(
    { url: Api.AliyunTest, data },
    { isTransformResponse: false },
  );

/** 获取所有 AI provider 配置 */
export const getAiProvidersApi = () =>
  defHttp.get<ProvidersResponse>(
    { url: Api.AiProviders },
    { isTransformResponse: false },
  );

/** 保存所有 AI provider 配置 */
export const updateAiProvidersApi = (data: ProviderListUpdatePayload) =>
  defHttp.put(
    { url: Api.AiProviders, data },
    { isTransformResponse: false },
  );

/** 删除自定义 AI provider */
export const deleteAiProviderApi = (name: string) =>
  defHttp.delete(
    { url: `${Api.AiProviders}/${name}` },
    { isTransformResponse: false },
  );

/** 测试 AI provider 连接 */
export const testAiProviderApi = (data: ProviderTestPayload) =>
  defHttp.post<ProviderTestResult>(
    { url: Api.AiProvidersTest, data },
    { isTransformResponse: false },
  );
