/**
 * Minimal OpenAI-style client for the ClitoAPI gateway (Node 18+).
 */

export interface ClitoAPIOptions {
  /** Base URL without trailing slash, e.g. http://127.0.0.1:8765 */
  baseURL?: string;
  /** If the server was started with --api-key */
  apiKey?: string;
  /** Request timeout in milliseconds */
  timeoutMs?: number;
}

export type ChatRole = "system" | "user" | "assistant" | "tool";

export interface ChatMessage {
  role: ChatRole;
  content: string | null;
}

export interface ChatContentPart {
  type: "text";
  text: string;
}

export interface ChatCompletionCreateParams {
  model: string;
  messages: Array<{ role: string; content?: string | Array<ChatContentPart> | null }>;
  temperature?: number;
  stream?: boolean;
}

export interface ChatCompletion {
  id: string;
  object: string;
  created: number;
  model: string;
  choices: Array<{
    index: number;
    message: ChatMessage;
    finish_reason: string | null;
  }>;
}

class ChatCompletions {
  constructor(private readonly client: ClitoAPI) {}

  async create(params: ChatCompletionCreateParams): Promise<ChatCompletion> {
    const url = `${this.client.baseURL}/v1/chat/completions`;
    const body: Record<string, unknown> = {
      model: params.model,
      messages: params.messages,
      stream: params.stream ?? false,
    };
    if (params.temperature !== undefined) body.temperature = params.temperature;

    const controller = new AbortController();
    const t = setTimeout(() => controller.abort(), this.client.timeoutMs);
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: this.client.headers(),
        body: JSON.stringify(body),
        signal: controller.signal,
      });
      const text = await res.text();
      if (!res.ok) {
        let detail: unknown = text;
        try {
          detail = JSON.parse(text);
        } catch {
          /* keep text */
        }
        throw new Error(`ClitoAPI ${res.status}: ${JSON.stringify(detail)}`);
      }
      return JSON.parse(text) as ChatCompletion;
    } finally {
      clearTimeout(t);
    }
  }
}

class ChatNamespace {
  completions: ChatCompletions;

  constructor(client: ClitoAPI) {
    this.completions = new ChatCompletions(client);
  }
}

/** Client mirroring common OpenAI SDK usage (`client.chat.completions.create`). */
export class ClitoAPI {
  readonly baseURL: string;
  readonly timeoutMs: number;
  private readonly apiKey?: string;
  readonly chat: ChatNamespace;

  constructor(options?: ClitoAPIOptions) {
    this.baseURL = (options?.baseURL ?? "http://127.0.0.1:8765").replace(/\/$/, "");
    this.apiKey = options?.apiKey;
    this.timeoutMs = options?.timeoutMs ?? 120_000;
    this.chat = new ChatNamespace(this);
  }

  headers(): Record<string, string> {
    const h: Record<string, string> = { "Content-Type": "application/json" };
    if (this.apiKey) h.Authorization = `Bearer ${this.apiKey}`;
    return h;
  }
}

/** Convenience factory; equivalent to `new ClitoAPI(options)`. */
export function createClitoAPI(options?: ClitoAPIOptions): ClitoAPI {
  return new ClitoAPI(options);
}
