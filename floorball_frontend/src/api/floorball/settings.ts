import { defHttp } from '@/utils/http/axios';

enum Api {
  AiProviders = '/api/settings/ai-providers',
  AiProvidersTest = '/api/settings/ai-providers/test',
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
