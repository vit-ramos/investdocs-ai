export const LLM_HEADERS = {
  provider: "X-LLM-Provider",
  apiKey: "X-LLM-Api-Key",
  model: "X-LLM-Model",
} as const;

export const PROVIDER_LABELS = {
  openai: "OpenAI",
  openrouter: "OpenRouter",
  gemini: "Gemini",
} as const;

export type LlmProvider = keyof typeof PROVIDER_LABELS;

export interface ByokCredentials {
  provider: LlmProvider;
  apiKey: string;
  model?: string;
}

export interface PublicConfig {
  demo_enabled: boolean;
  demo_remaining_today: number | null;
  byok_models: Partial<Record<LlmProvider, string[]>>;
}

export const MOCK_PUBLIC_CONFIG: PublicConfig = {
  demo_enabled: true,
  demo_remaining_today: null,
  byok_models: {},
};
