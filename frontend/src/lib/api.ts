import { StreamChunk, EffortLevel, ToolApprovalRequest, McpServerInfo } from '@/types';

const API_BASE = '/api';

export function isTokenExpired(token: string | null): boolean {
  if (!token) return true;
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return false;
    const base64Url = parts[1];
    const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
    const jsonPayload = decodeURIComponent(
      (typeof atob === 'function' ? atob(base64) : Buffer.from(base64, 'base64').toString('binary'))
        .split('')
        .map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
        .join('')
    );
    const payload = JSON.parse(jsonPayload);
    if (!payload.exp) return false;
    return payload.exp * 1000 <= Date.now() + 5000;
  } catch {
    return false;
  }
}

export function getStoredToken(): string | null {
  if (typeof window === 'undefined') return null;
  const token = localStorage.getItem('aarka-token') || localStorage.getItem('aarkaa-token');
  if (token && isTokenExpired(token)) {
    clearToken();
    return null;
  }
  return token;
}

export function storeToken(token: string): void {
  if (typeof window !== 'undefined') {
    localStorage.setItem('aarka-token', token);
  }
}

export const setStoredToken = storeToken;

export function clearToken(): void {
  if (typeof window !== 'undefined') {
    localStorage.removeItem('aarka-token');
    localStorage.removeItem('aarkaa-token');
  }
}

export function isOAuthCookieSession(): boolean {
  if (typeof window === 'undefined') return false;
  try {
    return localStorage.getItem('aarka-oauth-cookie') === 'true';
  } catch {
    return false;
  }
}

export function setOAuthCookieSession(active: boolean): void {
  if (typeof window === 'undefined') return;
  try {
    if (active) {
      localStorage.setItem('aarka-oauth-cookie', 'true');
    } else {
      localStorage.removeItem('aarka-oauth-cookie');
    }
  } catch {}
}

export async function fetchVisitorToken(): Promise<{ access_token: string; token_type: string; user_id: string; name?: string }> {
  const res = await fetch('/auth/visitor-token', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
    },
  });
  if (!res.ok) {
    throw new Error(`Visitor token request failed: HTTP ${res.status}`);
  }
  return res.json();
}

export async function* streamChat(
  query: string,
  sessionId: string,
  modelOverride?: string,
  effort?: EffortLevel,
  authToken?: string | null,
  signal?: AbortSignal,
  settings?: {
    webSearchEnabled?: boolean;
    deepResearchEnabled?: boolean;
    marketDataEnabled?: boolean;
  }
): AsyncGenerator<StreamChunk> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'Accept': 'text/event-stream',
  };
  
  const oauthCookieActive = isOAuthCookieSession();
  let token = authToken || getStoredToken();
  if (!token && !oauthCookieActive) {
    try {
      const visitor = await fetchVisitorToken();
      if (visitor?.access_token) {
        token = visitor.access_token;
        storeToken(token);
      }
    } catch (e) {
      console.warn('Fallback visitor token fetch failed:', e);
    }
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const payload: Record<string, any> = {
    query,
    session_id: sessionId,
    model_override: modelOverride,
    effort: effort || 'medium',
    mode: effort === 'high' ? 'deep_reasoning' : 'production',
  };
  if (settings) {
    if (settings.webSearchEnabled !== undefined) payload.web_search_enabled = settings.webSearchEnabled;
    if (settings.deepResearchEnabled !== undefined) payload.deep_research_enabled = settings.deepResearchEnabled;
    if (settings.marketDataEnabled !== undefined) payload.market_data_enabled = settings.marketDataEnabled;
  }

  let response: Response;
  try {
    response = await fetch('/prompt/stream', {
      method: 'POST',
      credentials: 'include',
      headers,
      body: JSON.stringify(payload),
      signal,
    });
  } catch (err: any) {
    // Network error on /prompt/stream — rethrow so callers can surface a proper error message.
    throw err;
  }

  // If token is expired or unauthorized, clear stale session and fall back to visitor token once
  if (response.status === 401) {
    clearToken();
    setOAuthCookieSession(false);
    try {
      const visitor = await fetchVisitorToken();
      if (visitor?.access_token) {
        token = visitor.access_token;
        storeToken(token);
        headers['Authorization'] = `Bearer ${token}`;
        response = await fetch('/prompt/stream', {
          method: 'POST',
          credentials: 'include',
          headers,
          body: JSON.stringify(payload),
          signal,
        });
      }
    } catch (refreshErr) {
      console.warn('Auto token refresh on 401 failed:', refreshErr);
    }
  }

  if (!response.ok) {
    const errorText = await response.text().catch(() => `HTTP ${response.status}`);
    throw new Error(`Server returned status ${response.status}: ${errorText}`);
  }

  if (!response.body) {
    throw new Error('ReadableStream not supported.');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        const trimmed = line.trim();
        if (trimmed.startsWith('data: ')) {
          const dataStr = trimmed.substring(6).trim();
          if (dataStr === '[DONE]') continue;
          try {
            const parsed: StreamChunk = JSON.parse(dataStr);
            if (!parsed.type && (parsed as any).event_type) {
              parsed.type = (parsed as any).event_type;
            }
            yield parsed;
          } catch (err) {
            console.warn('Non-JSON SSE chunk received:', dataStr);
          }
        }
      }
    }
  } catch (err) {
    try {
      await reader.cancel();
    } catch (_) {}
    throw err;
  } finally {
    reader.releaseLock();
  }
}

export function getAuthHeaders(): Record<string, string> {
  const token = getStoredToken();
  if (token) {
    return { Authorization: `Bearer ${token}` };
  }
  return {};
}

/**
 * Submit RLHF Feedback (Thumbs Up / Down)
 */
export async function submitFeedbackApi(
  rating: number,
  conversationId?: string | null,
  correction?: string,
  query?: string,
  response?: string,
  modelName: string = 'aarkaa-2.0'
): Promise<{ status: string; rlhf_id?: string }> {
  try {
    const oauthCookieActive = isOAuthCookieSession();
    let token = getStoredToken();
    if (!token && !oauthCookieActive) {
      try {
        const visitor = await fetchVisitorToken();
        if (visitor?.access_token) {
          token = visitor.access_token;
          storeToken(token);
        }
      } catch (e) {
        console.warn('Fallback visitor token fetch failed for feedback:', e);
      }
    }

    const payload = {
      rating,
      conversation_id: conversationId || null,
      correction: correction && correction.trim() ? correction.trim() : null,
      query: query || '',
      response: response || '',
      model_name: modelName,
      timestamp: Date.now(),
    };

    let res = await fetch('/api/rlhf', {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : getAuthHeaders()),
      },
      body: JSON.stringify(payload),
    });

    if (res.status === 401) {
      clearToken();
      setOAuthCookieSession(false);
      try {
        const visitor = await fetchVisitorToken();
        if (visitor?.access_token) {
          token = visitor.access_token;
          storeToken(token);
          res = await fetch('/api/rlhf', {
            method: 'POST',
            credentials: 'include',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify(payload),
          });
        }
      } catch (retryErr) {
        console.warn('Visitor token refresh retry failed:', retryErr);
      }
    }

    if (!res.ok) {
      throw new Error(`Feedback failed with HTTP ${res.status}`);
    }

    return await res.json();
  } catch (err) {
    console.error('Error submitting RLHF feedback:', err);
    return { status: 'error' };
  }
}

function escapeHtml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

export type PdfTemplateId = 'gold' | 'indigo' | 'emerald' | 'crimson' | 'dark';

export interface PdfTemplateConfig {
  name: string;
  badge: string;
  bg: string;
  cardBg: string;
  cardBorder: string;
  textPrimary: string;
  textSecondary: string;
  accent: string;
  accentMuted: string;
  codeBg: string;
  codeBorder: string;
  tableHeaderBg: string;
  blockquoteBg: string;
  blockquoteBorder: string;
  blockquoteText: string;
  gradient: string;
}

export const PDF_TEMPLATES: Record<PdfTemplateId, PdfTemplateConfig> = {
  gold: {
    name: 'Standard Document',
    badge: 'AARKA AI REPORT',
    bg: '#ffffff',
    cardBg: '#ffffff',
    cardBorder: '#e2e8f0',
    textPrimary: '#000000',
    textSecondary: '#1e293b',
    accent: '#0f172a',
    accentMuted: '#f1f5f9',
    codeBg: '#f8fafc',
    codeBorder: '#cbd5e1',
    tableHeaderBg: '#f1f5f9',
    blockquoteBg: '#f8fafc',
    blockquoteBorder: '#0f172a',
    blockquoteText: '#1e293b',
    gradient: 'none',
  },
  indigo: {
    name: 'Enterprise Report',
    badge: 'OFFICIAL ENTERPRISE REPORT',
    bg: '#ffffff',
    cardBg: '#ffffff',
    cardBorder: '#e2e8f0',
    textPrimary: '#000000',
    textSecondary: '#1e293b',
    accent: '#1e3a8a',
    accentMuted: '#f1f5f9',
    codeBg: '#f8fafc',
    codeBorder: '#cbd5e1',
    tableHeaderBg: '#f1f5f9',
    blockquoteBg: '#f8fafc',
    blockquoteBorder: '#1e3a8a',
    blockquoteText: '#1e293b',
    gradient: 'none',
  },
  emerald: {
    name: 'Venture Memo',
    badge: 'VENTURE & GROWTH MEMO',
    bg: '#ffffff',
    cardBg: '#ffffff',
    cardBorder: '#e2e8f0',
    textPrimary: '#000000',
    textSecondary: '#1e293b',
    accent: '#065f46',
    accentMuted: '#f1f5f9',
    codeBg: '#f8fafc',
    codeBorder: '#cbd5e1',
    tableHeaderBg: '#f1f5f9',
    blockquoteBg: '#f8fafc',
    blockquoteBorder: '#065f46',
    blockquoteText: '#1e293b',
    gradient: 'none',
  },
  crimson: {
    name: 'Risk Assessment',
    badge: 'RISK & COMPLIANCE ASSESSMENT',
    bg: '#ffffff',
    cardBg: '#ffffff',
    cardBorder: '#e2e8f0',
    textPrimary: '#000000',
    textSecondary: '#1e293b',
    accent: '#991b1b',
    accentMuted: '#f1f5f9',
    codeBg: '#f8fafc',
    codeBorder: '#cbd5e1',
    tableHeaderBg: '#f1f5f9',
    blockquoteBg: '#f8fafc',
    blockquoteBorder: '#991b1b',
    blockquoteText: '#1e293b',
    gradient: 'none',
  },
  dark: {
    name: 'Technical Report',
    badge: 'TECHNICAL DEEP DIVE',
    bg: '#ffffff',
    cardBg: '#ffffff',
    cardBorder: '#e2e8f0',
    textPrimary: '#000000',
    textSecondary: '#1e293b',
    accent: '#0f172a',
    accentMuted: '#f1f5f9',
    codeBg: '#f8fafc',
    codeBorder: '#cbd5e1',
    tableHeaderBg: '#f1f5f9',
    blockquoteBg: '#f8fafc',
    blockquoteBorder: '#0f172a',
    blockquoteText: '#1e293b',
    gradient: 'none',
  },
};

/**
 * Automatically derive a sharp, executive document title from message content
 */
/**
 * Automatically derive a sharp, executive document title from message content
 */
export function deriveDocumentTitle(content: string, fallback: string = 'Aarka AI Executive Intelligence Briefing'): string {
  if (!content) return fallback;
  // Match leading markdown headings: #, ##, ###
  const headingMatch = content.match(/^#{1,3}\s+([^\r\n]+)/m);
  if (headingMatch && headingMatch[1].trim()) {
    const raw = headingMatch[1].trim().replace(/[*_`]/g, '').trim();
    if (raw.length >= 3 && raw.length <= 100) return raw;
  }
  // Match bold title on first line or paragraph
  const boldMatch = content.match(/^\*\*([^*]+)\*\*/m);
  if (boldMatch && boldMatch[1].trim().length >= 3 && boldMatch[1].trim().length <= 100) {
    return boldMatch[1].trim();
  }
  // First non-empty text line
  const lines = content.split(/\r?\n/).map(l => l.trim()).filter(l => l && !l.startsWith('```') && !l.startsWith('!'));
  if (lines.length > 0) {
    let first = lines[0].replace(/^[-*#>]+\s*/, '').replace(/[*_`]/g, '').trim();
    if (first.length > 80) {
      first = first.slice(0, 77) + '...';
    }
    if (first.length >= 5) return first;
  }
  return fallback;
}

function markdownToSimpleHtml(markdown: string, _theme: PdfTemplateConfig = PDF_TEMPLATES.gold): string {
  if (!markdown) return '';

  // 1. Extract and preserve Code Blocks (```lang ... ```)
  const codeBlocks: string[] = [];
  let html = markdown.replace(/```(\w+)?\r?\n([\s\S]*?)```/g, (_m, lang, code) => {
    const placeholder = `___CODE_BLOCK_${codeBlocks.length}___`;
    const languageLabel = (lang || 'code').toUpperCase();
    const safeCode = escapeHtml(code.trim());
    codeBlocks.push(
      `<div class="code-wrapper" style="margin: 16px 0; border: 1.5px solid #1e293b; border-radius: 8px; overflow: hidden; background: #0f172a; page-break-inside: avoid;">` +
        `<div style="display: flex; justify-content: space-between; align-items: center; background: #1e293b; padding: 7px 14px; border-bottom: 1px solid #334155;">` +
          `<div style="display: flex; align-items: center; gap: 6px;">` +
            `<span style="display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #38bdf8;"></span>` +
            `<span style="font-family: Consolas, Monaco, monospace; font-size: 10px; font-weight: 700; color: #f1f5f9; letter-spacing: 1px;">${languageLabel}</span>` +
          `</div>` +
          `<span style="font-size: 9px; color: #94a3b8; font-weight: 600; letter-spacing: 0.5px;">SOURCE CODE</span>` +
        `</div>` +
        `<pre style="margin: 0; padding: 14px 16px; background: #0f172a !important; color: #f8fafc !important; font-family: Consolas, Monaco, 'JetBrains Mono', 'Courier New', monospace; font-size: 11.5px; line-height: 1.65; white-space: pre-wrap !important; word-break: break-word !important; overflow-wrap: break-word !important;"><code style="font-family: inherit; font-size: inherit; color: inherit; background: transparent !important; border: none !important; padding: 0 !important;">${safeCode}</code></pre>` +
      `</div>`
    );
    return placeholder;
  });

  // 2. Extract and preserve Display Math ($$...$$)
  const displayMathBlocks: string[] = [];
  html = html.replace(/\$\$([\s\S]*?)\$\$/g, (_m, math) => {
    const placeholder = `___DISPLAY_MATH_${displayMathBlocks.length}___`;
    displayMathBlocks.push(
      `<div class="math-display" style="margin: 14px 0; padding: 12px 18px; background: #f8fafc; border: 1px solid #cbd5e1; border-left: 4px solid #2563eb; border-radius: 6px; text-align: center; font-family: 'Cambria Math', 'STIX Two Math', 'Latin Modern Math', 'Times New Roman', serif; font-size: 14.5px; font-style: italic; color: #0f172a; page-break-inside: avoid;">` +
        escapeHtml(math.trim()) +
      `</div>`
    );
    return placeholder;
  });

  // 3. Extract and preserve Inline Code (`code`)
  const inlineCodes: string[] = [];
  html = html.replace(/`([^`\n]+)`/g, (_m, code) => {
    const placeholder = `___INLINE_CODE_${inlineCodes.length}___`;
    inlineCodes.push(
      `<code style="background: #f1f5f9 !important; color: #0f172a !important; padding: 2px 6px; border-radius: 4px; font-family: Consolas, Monaco, monospace; font-size: 0.88em; border: 1px solid #e2e8f0; font-weight: 600;">${escapeHtml(code)}</code>`
    );
    return placeholder;
  });

  // 4. Extract and preserve Inline Math ($...$)
  const inlineMathBlocks: string[] = [];
  html = html.replace(/(?<!\\)\$([^\$\n]+?)\$/g, (_m, math) => {
    const placeholder = `___INLINE_MATH_${inlineMathBlocks.length}___`;
    inlineMathBlocks.push(
      `<span style="font-family: 'Cambria Math', 'STIX Two Math', 'Times New Roman', serif; font-style: italic; padding: 0 3px; color: #0f172a; font-size: 1.02em;">${escapeHtml(math)}</span>`
    );
    return placeholder;
  });

  // 5. Universal Heading Detection for ANY response (auto-promotes standalone title lines lacking markdown #)
  const rawParagraphs = html.split(/\r?\n\s*\r?\n/);
  const normalizedParagraphs: string[] = [];
  for (let i = 0; i < rawParagraphs.length; i++) {
    const para = rawParagraphs[i].trim();
    if (!para) continue;
    if (para.startsWith('___CODE_BLOCK_') || para.startsWith('___DISPLAY_MATH_')) {
      normalizedParagraphs.push(para);
      continue;
    }
    const lines = para.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
    // If paragraph is a single standalone title-like line without markdown #
    if (lines.length === 1 && !lines[0].startsWith('#') && !lines[0].startsWith('|') && !lines[0].startsWith('>') && !lines[0].startsWith('-') && !lines[0].startsWith('*') && !/^\d+\./.test(lines[0])) {
      const line = lines[0];
      const clean = line.replace(/[:*`_]/g, '').trim();
      const words = clean.split(/\s+/).filter(Boolean);
      const capWords = words.filter(w => /^[A-Z0-9]/.test(w) || ['&', 'and', 'for', 'of', 'in', 'to', 'a', 'the', 'with', 'on', 'at', 'by', 'vs'].includes(w.toLowerCase()));
      const isTitleLine = (
        clean.length >= 3 && clean.length <= 85 &&
        !line.endsWith('.') && !line.endsWith(';') && !line.endsWith(',') &&
        (line.endsWith(':') || (words.length > 0 && capWords.length / words.length >= 0.65))
      );
      if (isTitleLine) {
        normalizedParagraphs.push(`## ${clean}`);
        continue;
      }
    }
    normalizedParagraphs.push(para);
  }
  html = normalizedParagraphs.join('\n\n');

  // 6. Escape HTML in the remaining text
  html = escapeHtml(html);

  // 7. Parse GitHub / Obsidian Callout Alert Cards (> [!NOTE], > [!TIP], etc.)
  html = html.replace(
    /^&gt;\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\](?:\r?\n|&nbsp;|\s*)([\s\S]*?)(?=(?:\\r?\\n\\r?\\n|$))/gim,
    (_m, type, content) => {
      const calloutType = type.toUpperCase();
      let borderColor = '#2563eb';
      let bgColor = '#eff6ff';
      let titleColor = '#1d4ed8';
      let badge = 'NOTE';

      if (calloutType === 'TIP') {
        borderColor = '#059669';
        bgColor = '#ecfdf5';
        titleColor = '#047857';
        badge = 'PRO TIP';
      } else if (calloutType === 'IMPORTANT') {
        borderColor = '#7c3aed';
        bgColor = '#f5f3ff';
        titleColor = '#6d28d9';
        badge = 'IMPORTANT';
      } else if (calloutType === 'WARNING') {
        borderColor = '#d97706';
        bgColor = '#fffbeb';
        titleColor = '#b45309';
        badge = 'WARNING';
      } else if (calloutType === 'CAUTION') {
        borderColor = '#dc2626';
        bgColor = '#fef2f2';
        titleColor = '#b91c1c';
        badge = 'CAUTION';
      }

      const cleanLines = content
        .split(/\r?\n/)
        .map((l: string) => l.replace(/^&gt;\s*/, '').trim())
        .join(' ');

      return (
        `<div style="margin: 14px 0; border: 1px solid ${borderColor}40; border-left: 4.5px solid ${borderColor}; background: ${bgColor}; padding: 12px 16px; border-radius: 0 6px 6px 0; page-break-inside: avoid;">` +
          `<div style="font-size: 11px; font-weight: 800; color: ${titleColor}; letter-spacing: 0.5px; text-transform: uppercase; margin-bottom: 4px;">${badge}</div>` +
          `<div style="font-size: 12.5px; line-height: 1.6; color: #1e293b;">${cleanLines}</div>` +
        `</div>`
      );
    }
  );

  // 8. Parse Standard Markdown Blockquotes (> quote)
  html = html.replace(
    /^&gt;\s*(.*$)/gim,
    `<blockquote style="border-left: 4px solid #2563eb; background: #f8fafc; color: #334155; padding: 10px 14px; margin: 12px 0; border-radius: 0 6px 6px 0; font-size: 12.5px; font-style: italic; page-break-inside: avoid;">$1</blockquote>`
  );

  // 9. Parse Markdown Tables (Financial & Archival Grade with full border grid)
  html = html.replace(
    /((?:\|[^\n]+\|\r?\n)+)/g,
    (tableText) => {
      const rows = tableText.trim().split(/\r?\n/);
      if (rows.length < 2) return tableText;
      const isDelimiter = (r: string) => /^\|(\s*:?-+:?\s*\|)+$/.test(r.trim());
      if (!isDelimiter(rows[1])) return tableText;

      const parseCells = (r: string) => r.split('|').slice(1, -1).map(c => c.trim());
      const headers = parseCells(rows[0]);
      const headerHtml = `<thead><tr>${headers
        .map(h => `<th style="background: #0f172a !important; color: #ffffff !important; padding: 9px 12px; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.6px; border-bottom: 2px solid #0f172a; text-align: left;">${h}</th>`)
        .join('')}</tr></thead>`;

      const bodyRows = rows.slice(2).filter(r => r.trim().startsWith('|'));
      const bodyHtml = `<tbody>${bodyRows
        .map((r, rowIndex) => {
          const cells = parseCells(r);
          const rowBg = rowIndex % 2 === 0 ? '#ffffff' : '#f8fafc';
          return `<tr style="background: ${rowBg};">${cells
            .map(c => `<td style="padding: 8px 12px; font-size: 12px; color: #1e293b; border-bottom: 1px solid #e2e8f0; font-variant-numeric: tabular-nums;">${c}</td>`)
            .join('')}</tr>`;
        })
        .join('')}</tbody>`;

      return `<div style="overflow-x: auto; margin: 16px 0; border: 1.5px solid #cbd5e1; border-radius: 6px; page-break-inside: avoid;"><table style="width: 100%; border-collapse: collapse;">${headerHtml}${bodyHtml}</table></div>`;
    }
  );

  // 10. Executive Headings with Accent Borders (H1, H2, H3)
  html = html.replace(
    /^### (.*$)/gim,
    `<h3 style="color: #1e293b; font-size: 13px; font-weight: 700; margin: 18px 0 8px; border-left: 3px solid #d97706; padding: 4px 10px; background: #fafafa; border-radius: 0 4px 4px 0; text-transform: uppercase; letter-spacing: 0.5px; page-break-after: avoid;">$1</h3>`
  );
  html = html.replace(
    /^## (.*$)/gim,
    `<h2 style="color: #0f172a; font-size: 15px; font-weight: 800; margin: 24px 0 10px; border-left: 4.5px solid #2563eb; background: #f8fafc; border-bottom: 1px solid #e2e8f0; padding: 7px 12px; border-radius: 0 6px 6px 0; letter-spacing: 0.2px; page-break-after: avoid;">$1</h2>`
  );
  html = html.replace(
    /^# (.*$)/gim,
    `<h1 style="color: #0f172a; font-size: 19px; font-weight: 800; margin: 26px 0 14px; border-bottom: 2.5px solid #0f172a; padding-bottom: 6px; letter-spacing: -0.3px; page-break-after: avoid;">$1</h1>`
  );

  // 11. Format Key-Value Parameters (e.g. Signal: ..., RSI: ..., Entry: ...)
  html = html.replace(
    /^([A-Z][A-Za-z0-9\(\)\s\-_/]{1,24}):\s+([^\r\n]+)$/gim,
    `<div style="margin-bottom: 6px; font-size: 13px; line-height: 1.6;"><strong style="color: #0f172a; font-weight: 700;">$1:</strong> <span style="color: #334155;">$2</span></div>`
  );

  // 12. Horizontal Rules (---)
  html = html.replace(/^---$/gim, `<hr style="border: none; border-top: 1.5px solid #cbd5e1; margin: 22px 0;" />`);

  // 13. Bold & Italic
  html = html.replace(/\*\*([^*]+)\*\*/g, `<strong style="color: #0f172a; font-weight: 700;">$1</strong>`);
  html = html.replace(/\*([^*]+)\*/g, '<em style="color: #334155;">$1</em>');

  // 14. List Items: distinguish ordered and unordered
  html = html.replace(/^\s*[-*]\s+(.*$)/gim, `<li data-type="ul" style="margin-bottom: 5px; color: #1e293b; line-height: 1.6;">$1</li>`);
  html = html.replace(/^\s*(\d+)\.\s+(.*$)/gim, `<li data-type="ol" style="margin-bottom: 5px; color: #1e293b; line-height: 1.6;">$2</li>`);

  // 15. Wrap lists safely by grouping contiguous <li> elements without swallow bug
  html = html.replace(/(?:<li data-type="ul"[^>]*>.*?<\/li>\s*)+/g, (block) => {
    return `<ul style="padding-left: 22px; margin: 10px 0; list-style-type: disc; color: #1e293b;">${block}</ul>`;
  });
  html = html.replace(/(?:<li data-type="ol"[^>]*>.*?<\/li>\s*)+/g, (block) => {
    return `<ol style="padding-left: 22px; margin: 10px 0; color: #1e293b;">${block}</ol>`;
  });

  // 16. Paragraphs wrapping
  const paragraphs = html.split(/\r?\n\r?\n+/);
  html = paragraphs
    .map(p => {
      const trimmed = p.trim();
      if (!trimmed) return '';
      if (
        trimmed.startsWith('<h') ||
        trimmed.startsWith('<div') ||
        trimmed.startsWith('<ul') ||
        trimmed.startsWith('<ol') ||
        trimmed.startsWith('<blockquote') ||
        trimmed.startsWith('<hr') ||
        trimmed.startsWith('___CODE_BLOCK_') ||
        trimmed.startsWith('___DISPLAY_MATH_')
      ) {
        return trimmed;
      }
      return `<p style="margin: 0 0 12px; line-height: 1.7; color: #1e293b; font-size: 13.5px;">${trimmed.replace(/\r?\n/g, '<br/>')}</p>`;
    })
    .join('\n');

  // 17. Restore Math, Inline Code, Code Blocks
  codeBlocks.forEach((code, idx) => {
    html = html.replace(`___CODE_BLOCK_${idx}___`, code);
  });
  displayMathBlocks.forEach((math, idx) => {
    html = html.replace(`___DISPLAY_MATH_${idx}___`, math);
  });
  inlineCodes.forEach((code, idx) => {
    html = html.replace(`___INLINE_CODE_${idx}___`, code);
  });
  inlineMathBlocks.forEach((math, idx) => {
    html = html.replace(`___INLINE_MATH_${idx}___`, math);
  });

  return html;
}

/**
 * Export response to PDF with Executive Pro-Level Layout, Corporate Framing Borders & Archival Print Rules
 */
export function exportToPdf(options: {
  title: string;
  content: string;
  modelUsed?: string;
  timestamp?: number | string;
  template?: PdfTemplateId;
}) {
  const ts = options.timestamp ? new Date(options.timestamp) : new Date();
  const dateStr = ts.toLocaleString('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
  const reportRef = `ARK-${ts.getFullYear()}-${Math.abs(ts.getTime() % 1000000).toString(16).toUpperCase().padStart(5, '0')}`;

  const resolvedTitle = (!options.title || options.title === 'Aarka AI Response')
    ? deriveDocumentTitle(options.content, 'Aarka AI Executive Intelligence Briefing')
    : options.title;

  const bodyHtml = markdownToSimpleHtml(options.content);

  const printWindow = window.open('', '_blank');
  if (!printWindow) {
    alert('Please allow popups to export the PDF document.');
    return;
  }

  const documentHtml = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>${escapeHtml(resolvedTitle)} &mdash; Aarka AI</title>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=JetBrains+Mono:wght@400;500;600&display=swap');

    @page {
      size: A4 portrait;
      margin: 12mm 14mm 14mm 14mm;
    }

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      -webkit-print-color-adjust: exact !important;
      print-color-adjust: exact !important;
      color-adjust: exact !important;
    }

    html, body {
      font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      color: #0f172a !important;
      background-color: #f1f5f9;
      line-height: 1.7;
      margin: 0;
      padding: 0;
    }

    /* Floating Utility Bar for on-screen preview */
    .utility-bar {
      position: sticky;
      top: 0;
      left: 0;
      right: 0;
      z-index: 9999;
      background: #0f172a;
      color: #ffffff;
      padding: 10px 24px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      box-shadow: 0 4px 12px rgba(0,0,0,0.15);
      font-family: 'Inter', sans-serif;
    }

    .utility-title {
      font-size: 13px;
      font-weight: 700;
      letter-spacing: 0.8px;
      color: #94a3b8;
      text-transform: uppercase;
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .utility-actions {
      display: flex;
      gap: 10px;
      align-items: center;
    }

    .btn-print {
      background: #2563eb;
      color: #ffffff;
      border: none;
      padding: 8px 18px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 6px;
      box-shadow: 0 2px 4px rgba(37,99,235,0.3);
      transition: background 0.15s ease;
    }
    .btn-print:hover {
      background: #1d4ed8;
    }

    .btn-close {
      background: #334155;
      color: #e2e8f0;
      border: none;
      padding: 8px 14px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      transition: background 0.15s ease;
    }
    .btn-close:hover {
      background: #475569;
    }

    /* Executive Document Shell with Framing Border */
    .page-container {
      background-color: #ffffff !important;
      color: #0f172a !important;
      max-width: 860px;
      margin: 24px auto;
      padding: 36px 44px;
      border: 1.5px solid #0f172a;
      border-radius: 8px;
      box-shadow: 0 6px 24px rgba(15, 23, 42, 0.08);
      position: relative;
    }

    /* Executive Masthead */
    .masthead {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-bottom: 18px;
      border-bottom: 2.5px solid #0f172a;
      margin-bottom: 22px;
    }

    .brand-section {
      display: flex;
      align-items: center;
      gap: 12px;
    }

    .brand-text {
      display: flex;
      flex-direction: column;
    }

    .brand-title {
      font-size: 20px;
      font-weight: 900;
      letter-spacing: 1.5px;
      color: #0f172a !important;
      text-transform: uppercase;
      line-height: 1.1;
    }

    .brand-subtitle {
      font-size: 9px;
      font-weight: 700;
      letter-spacing: 1px;
      color: #64748b;
      text-transform: uppercase;
      margin-top: 3px;
    }

    .header-badges {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 4px;
    }

    .badge-primary {
      display: inline-block;
      padding: 4px 10px;
      border-radius: 4px;
      font-size: 9.5px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.8px;
      background: #0f172a !important;
      color: #ffffff !important;
    }

    .badge-secondary {
      font-size: 9px;
      font-weight: 700;
      color: #64748b;
      letter-spacing: 0.5px;
      text-transform: uppercase;
    }

    .doc-headline {
      font-size: 22px;
      font-weight: 800;
      color: #0f172a !important;
      line-height: 1.35;
      margin: 0 0 16px 0;
      letter-spacing: -0.4px;
    }

    /* 4-Pillar Executive Metadata Grid */
    .meta-grid {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      padding: 12px 16px;
      margin-bottom: 24px;
      gap: 12px;
      page-break-inside: avoid;
    }

    .meta-item {
      display: flex;
      flex-direction: column;
    }

    .meta-label {
      font-size: 9px;
      font-weight: 700;
      letter-spacing: 0.7px;
      color: #64748b;
      text-transform: uppercase;
      margin-bottom: 2px;
    }

    .meta-value {
      font-size: 11.5px;
      font-weight: 700;
      color: #0f172a;
      word-break: break-word;
    }

    /* Content Area */
    .content {
      font-size: 13.5px;
      color: #1e293b !important;
      line-height: 1.75;
    }

    /* Corporate Running Footer */
    .footer {
      margin-top: 36px;
      padding-top: 14px;
      border-top: 1.5px solid #0f172a;
      font-size: 9.5px;
      color: #64748b !important;
      display: flex;
      justify-content: space-between;
      align-items: center;
      page-break-inside: avoid;
    }

    @media print {
      body {
        background: #ffffff !important;
        background-color: #ffffff !important;
      }
      .utility-bar {
        display: none !important;
      }
      .page-container {
        margin: 0 !important;
        padding: 22px 28px !important;
        max-width: 100% !important;
        box-shadow: none !important;
        border: 1.5px solid #0f172a !important;
        border-radius: 6px !important;
      }
      table, pre, blockquote, .meta-grid, .code-wrapper, .math-display {
        page-break-inside: avoid !important;
      }
      h1, h2, h3 {
        page-break-after: avoid !important;
      }
    }
  </style>
</head>
<body>
  <!-- On-Screen Utility Bar -->
  <div class="utility-bar no-print">
    <div class="utility-title">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
        <polyline points="14 2 14 8 20 8"></polyline>
        <line x1="16" y1="13" x2="8" y2="13"></line>
        <line x1="16" y1="17" x2="8" y2="17"></line>
        <polyline points="10 9 9 9 8 9"></polyline>
      </svg>
      <span>Aarka AI Document Preview &bull; ${escapeHtml(reportRef)}</span>
    </div>
    <div class="utility-actions">
      <button class="btn-print" onclick="window.print()">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <polyline points="6 9 6 2 18 2 18 9"></polyline>
          <path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"></path>
          <rect x="6" y="14" width="12" height="8"></rect>
        </svg>
        Print / Save as PDF
      </button>
      <button class="btn-close" onclick="window.close()">Close</button>
    </div>
  </div>

  <div class="page-container">
    <!-- Executive Masthead -->
    <div class="masthead">
      <div class="brand-section">
        <svg width="38" height="38" viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg">
          <rect width="36" height="36" rx="8" fill="#0F172A" />
          <path d="M18 7L27 13.5V22.5L18 29L9 22.5V13.5L18 7Z" stroke="#F59E0B" stroke-width="1.8" stroke-linejoin="round" />
          <circle cx="18" cy="18" r="4" fill="#38BDF8" />
          <line x1="18" y1="7" x2="18" y2="14" stroke="#F59E0B" stroke-width="1.5" />
          <line x1="18" y1="22" x2="18" y2="29" stroke="#F59E0B" stroke-width="1.5" />
          <line x1="9" y1="18" x2="14" y2="18" stroke="#38BDF8" stroke-width="1.5" />
          <line x1="22" y1="18" x2="27" y2="18" stroke="#38BDF8" stroke-width="1.5" />
        </svg>
        <div class="brand-text">
          <div class="brand-title">AARKAA AI</div>
          <div class="brand-subtitle">Autonomous Intelligence &bull; Research Systems</div>
        </div>
      </div>
      <div class="header-badges">
        <div class="badge-primary">EXECUTIVE INTELLIGENCE REPORT</div>
        <div class="badge-secondary">ARCHIVAL GRADE &bull; CONFIDENTIAL</div>
      </div>
    </div>

    <!-- Document Headline -->
    <h1 class="doc-headline">${escapeHtml(resolvedTitle)}</h1>

    <!-- 4-Pillar Executive Metadata Grid -->
    <div class="meta-grid">
      <div class="meta-item">
        <span class="meta-label">Reference ID</span>
        <span class="meta-value">${escapeHtml(reportRef)}</span>
      </div>
      <div class="meta-item">
        <span class="meta-label">Generated</span>
        <span class="meta-value">${escapeHtml(dateStr)}</span>
      </div>
      <div class="meta-item">
        <span class="meta-label">Intelligence Model</span>
        <span class="meta-value">${escapeHtml(options.modelUsed || 'Aarka 3.0 Pro')}</span>
      </div>
      <div class="meta-item">
        <span class="meta-label">Engine &amp; Security</span>
        <span class="meta-value">Modal A10G &bull; Tier-1</span>
      </div>
    </div>

    <!-- Body Content with Universal Bordered Headings -->
    <div class="content">
      ${bodyHtml}
    </div>

    <!-- Archival Footer with Framing Border -->
    <div class="footer">
      <span>&copy; 2026 AARKAAI. All Rights Reserved. Precision Autonomous Intelligence Systems.</span>
      <span>STRICTLY CONFIDENTIAL &bull; ARCHIVAL REPORT</span>
    </div>
  </div>

  <script>
    window.addEventListener('load', function() {
      setTimeout(function() {
        window.print();
      }, 350);
    });
  </script>
</body>
</html>`;

  printWindow.document.open();
  printWindow.document.write(documentHtml);
  printWindow.document.close();
}

export function exportToWord(options: {
  title: string;
  content: string;
  modelUsed?: string;
  timestamp?: number | string;
}) {
  const dateStr = new Date(options.timestamp || Date.now()).toLocaleString('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });

  const bodyHtml = markdownToSimpleHtml(options.content);

  const wordContent = `
<html xmlns:o='urn:schemas-microsoft-com:office:office' xmlns:w='urn:schemas-microsoft-com:office:word' xmlns='http://www.w3.org/TR/REC-html40'>
<head>
  <meta charset="utf-8">
  <title>${escapeHtml(options.title)}</title>
  <!--[if gte mso 9]>
  <xml>
  <w:WordDocument>
    <w:View>Print</w:View>
    <w:Zoom>100</w:Zoom>
    <w:DoNotOptimizeForBrowser/>
  </w:WordDocument>
  </xml>
  <![endif]-->
  <style>
    body {
      font-family: Arial, "Helvetica Neue", sans-serif;
      font-size: 11pt;
      line-height: 1.5;
      color: #1a1a1a;
      margin: 1in;
    }
    h1 { font-size: 18pt; font-weight: bold; color: #0f172a; margin-top: 18pt; margin-bottom: 6pt; }
    h2 { font-size: 14pt; font-weight: bold; color: #1e293b; margin-top: 14pt; margin-bottom: 4pt; }
    h3 { font-size: 12pt; font-weight: bold; color: #334155; margin-top: 10pt; margin-bottom: 2pt; }
    p { margin-bottom: 8pt; text-align: justify; }
    pre { background: #f1f5f9; padding: 8pt; border: 1pt solid #cbd5e1; font-family: Consolas, monospace; font-size: 9pt; }
    code { font-family: Consolas, monospace; font-size: 9.5pt; color: #d97706; }
    blockquote { border-left: 3pt solid #d97706; padding-left: 8pt; margin-left: 0; color: #92400e; font-style: italic; }
    table { border-collapse: collapse; width: 100%; margin: 10pt 0; }
    th, td { border: 1pt solid #cbd5e1; padding: 6pt; text-align: left; }
    th { background-color: #f8fafc; font-weight: bold; }
    .header-bar { border-bottom: 2pt solid #d97706; padding-bottom: 8pt; margin-bottom: 16pt; }
  </style>
</head>
<body>
  <div class="header-bar">
    <h1 style="margin: 0; color: #0f172a;">Aarka AI — ${escapeHtml(options.title)}</h1>
    <p style="font-size: 9pt; color: #64748b; margin-top: 4pt;">Model: ${escapeHtml(options.modelUsed || 'Aarka AI')} | Generated: ${escapeHtml(dateStr)}</p>
  </div>
  ${bodyHtml}
</body>
</html>`;

  const blob = new Blob(['\ufeff', wordContent], {
    type: 'application/msword',
  });

  const cleanFilename = (options.title || 'Aarka_AI_Document')
    .replace(/[^a-zA-Z0-9_-]/g, '_')
    .substring(0, 40);

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${cleanFilename}_${Date.now()}.doc`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

/**
 * Export response to Markdown
 */
export function exportToMarkdown(title: string, content: string) {
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
  const cleanFilename = (title || 'Aarka_AI_Document')
    .replace(/[^a-zA-Z0-9_-]/g, '_')
    .substring(0, 40);

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${cleanFilename}_${Date.now()}.md`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

/**
 * Fetch User Settings from Backend with automatic 401 recovery
 */
export async function fetchSettingsApi(): Promise<any> {
  const oauthCookieActive = isOAuthCookieSession();
  let token = getStoredToken();
  if (!token && !oauthCookieActive) {
    try {
      const visitor = await fetchVisitorToken();
      if (visitor?.access_token) {
        token = visitor.access_token;
        storeToken(token);
      }
    } catch {
      return {};
    }
  }
  if (!token && !oauthCookieActive) {
    return {};
  }
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  try {
    let res = await fetch('/api/settings', {
      method: 'GET',
      credentials: 'include',
      headers,
    });

    if (res.status === 401) {
      clearToken();
      setOAuthCookieSession(false);
      try {
        const visitor = await fetchVisitorToken();
        if (visitor?.access_token) {
          token = visitor.access_token;
          storeToken(token);
          headers['Authorization'] = `Bearer ${token}`;
          res = await fetch('/api/settings', {
            method: 'GET',
            credentials: 'include',
            headers,
          });
        }
      } catch {}
    }

    if (!res.ok) {
      return {};
    }

    return res.json();
  } catch (e) {
    return {};
  }
}

/**
 * Update User Settings in Backend with automatic 401 retry and fallback
 */
export async function updateSettingsApi(settings: Record<string, any>): Promise<any> {
  const oauthCookieActive = isOAuthCookieSession();
  let token = getStoredToken();
  if (!token && !oauthCookieActive) {
    try {
      const visitor = await fetchVisitorToken();
      if (visitor?.access_token) {
        token = visitor.access_token;
        storeToken(token);
      }
    } catch (e) {
      console.warn('Fallback visitor token fetch failed for settings update:', e);
    }
  }

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  let res = await fetch('/api/settings', {
    method: 'PUT',
    credentials: 'include',
    headers,
    body: JSON.stringify(settings),
  });

  // If token is expired or unauthorized (401), automatically fetch fresh visitor token and retry once
  if (res.status === 401) {
    clearToken();
    setOAuthCookieSession(false);
    try {
      const visitor = await fetchVisitorToken();
      if (visitor?.access_token) {
        token = visitor.access_token;
        storeToken(token);
        headers['Authorization'] = `Bearer ${token}`;
        res = await fetch('/api/settings', {
          method: 'PUT',
          credentials: 'include',
          headers,
          body: JSON.stringify(settings),
        });
      }
    } catch (refreshErr) {
      console.warn('Auto token refresh on 401 failed for updateSettingsApi:', refreshErr);
    }
  }

  if (!res.ok) {
    const errorBody = await res.text().catch(() => 'Unknown error');
    throw new Error(`Failed to save settings (${res.status}): ${errorBody}`);
  }

  return res.json();
}

/**
 * Submit interactive approval or rejection decision for a pending tool mutation
 */
export async function submitToolApproval(
  approvalId: string,
  decision: 'approve' | 'deny',
  reason?: string,
  selectedMasterStrategy?: string
): Promise<{ status: string; approval_id: string; resolution: string; message?: string }> {
  // Client-intercepted gate IDs bypass backend POST to avoid unnecessary network latency or 404
  if (
    approvalId.startsWith('cmd-gate-') ||
    approvalId.startsWith('file-gate-') ||
    approvalId.startsWith('fin-gate-') ||
    approvalId.startsWith('local-gate-') ||
    approvalId.startsWith('client-gate-')
  ) {
    return {
      status: decision === 'approve' ? 'approved' : 'rejected',
      approval_id: approvalId,
      resolution: decision,
      message: 'Local gate resolved directly',
    };
  }
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...getAuthHeaders(),
  };

  const res = await fetch('/codemode/approve', {
    method: 'POST',
    credentials: 'include',
    headers,
    body: JSON.stringify({
      approval_id: approvalId,
      decision,
      reason,
      selected_master_strategy: selectedMasterStrategy,
    }),
  });

  if (!res.ok) {
    const errText = await res.text().catch(() => `HTTP ${res.status}`);
    throw new Error(`Approval submission failed (${res.status}): ${errText}`);
  }

  return res.json();
}

/**
 * Fetch connected MCP servers, tool manifests, permissions, and status
 */
export async function fetchMcpServers(): Promise<{ status: string; servers: McpServerInfo[] }> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...getAuthHeaders(),
  };

  const res = await fetch('/mcp/servers', {
    method: 'GET',
    credentials: 'include',
    headers,
  });

  if (!res.ok) {
    const errText = await res.text().catch(() => `HTTP ${res.status}`);
    throw new Error(`Failed to fetch MCP servers (${res.status}): ${errText}`);
  }

  return res.json();
}

/**
 * Toggle an MCP server (enable/disable) with active execution lock protection
 */
export async function toggleMcpServer(
  serverId: string,
  enabled: boolean
): Promise<{ status: string; server: McpServerInfo }> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...getAuthHeaders(),
  };

  const res = await fetch('/mcp/toggle', {
    method: 'POST',
    credentials: 'include',
    headers,
    body: JSON.stringify({
      server_id: serverId,
      enabled,
    }),
  });

  if (!res.ok) {
    const errText = await res.text().catch(() => `HTTP ${res.status}`);
    throw new Error(`Failed to toggle MCP server (${res.status}): ${errText}`);
  }

  return res.json();
}

