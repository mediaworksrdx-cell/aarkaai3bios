import { ToolApprovalRequest, CandidateFinanceStrategy } from '@/types';

/**
 * Command & Action Intent Detection Utility
 * Detects whether user input in the chat text field is:
 * 1. A terminal command (BashTool)
 * 2. A microservice/script file creation/modification intent (FileEditTool)
 * 3. A multi-asset quantitative finance strategy selection (Stocks, Index, Commodity, Crypto, Forex)
 *    across market regimes (Bullish, Bearish, Neutral, Reversal)
 */

const KNOWN_CLI_COMMANDS = new Set([
  'df', 'du', 'ls', 'pwd', 'cd', 'whoami', 'id', 'uname', 'hostname',
  'ps', 'top', 'htop', 'kill', 'pkill', 'free', 'uptime', 'vmstat',
  'iostat', 'netstat', 'ss', 'lsof', 'cat', 'grep', 'egrep', 'fgrep',
  'head', 'tail', 'awk', 'sed', 'find', 'echo', 'touch', 'mkdir',
  'rmdir', 'rm', 'cp', 'mv', 'chmod', 'chown', 'curl', 'wget', 'ping',
  'traceroute', 'dig', 'nslookup', 'git', 'npm', 'npx', 'yarn',
  'pnpm', 'pip', 'pip3', 'python', 'python3', 'node', 'pytest',
  'cargo', 'docker', 'docker-compose', 'podman', 'kubectl', 'helm',
  'systemctl', 'journalctl', 'service', 'sudo', 'bash', 'sh', 'zsh',
  'tar', 'gzip', 'gunzip', 'zip', 'unzip', 'export', 'which', 'whereis',
  'env', 'printenv', 'make', 'cmake', 'gcc', 'g++', 'clang', 'rustc',
  'go', 'mvn', 'gradle', 'terraform', 'ansible', 'ssh', 'scp', 'rsync',
  'date', 'cal', 'wc', 'sort', 'uniq', 'diff', 'clear', 'history',
  'nmap', 'tcpdump', 'ip', 'ifconfig'
]);

const CONVERSATIONAL_STARTERS = [
  'what', 'how', 'why', 'who', 'where', 'when', 'which',
  'can you', 'could you', 'would you', 'should i', 'will you',
  'please', 'tell me', 'explain', 'describe', 'summarize',
  'help', 'write', 'create', 'generate', 'build', 'show me',
  'is there', 'are there', 'do you', 'does it', 'i want',
  'i need', 'give me', 'check if', 'analyze', 'compare'
];

export function isTerminalCommand(raw: string): boolean {
  if (!raw) return false;
  const trimmed = raw.trim();
  if (!trimmed) return false;

  if (trimmed.includes('\n')) {
    const lines = trimmed.split('\n').map((l) => l.trim()).filter(Boolean);
    if (lines.length > 2) return false;
  }

  const clean = trimmed.replace(/^[\$\>#]\s+/, '').trim();
  const lower = clean.toLowerCase();

  for (const starter of CONVERSATIONAL_STARTERS) {
    if (lower.startsWith(starter + ' ') || lower === starter) {
      return false;
    }
  }

  if (clean.endsWith('?')) {
    return false;
  }

  const firstWord = clean.split(/\s+/)[0].toLowerCase();

  if (KNOWN_CLI_COMMANDS.has(firstWord)) {
    const words = clean.split(/\s+/).map((w) => w.toLowerCase());
    const sentenceStopWords = new Set(['the', 'is', 'are', 'was', 'were', 'about', 'because', 'should', 'would', 'could']);
    let stopWordCount = 0;
    for (const w of words) {
      if (sentenceStopWords.has(w)) stopWordCount++;
    }
    if (stopWordCount >= 2) {
      return false;
    }
    return true;
  }

  if (/^(\.|\.\.|\/|[a-zA-Z0-9_\-]+)\/[a-zA-Z0-9_\-\.\/]+/.test(clean)) {
    return true;
  }

  return false;
}

export function detectModelPersona(modelName: string = '') {
  const norm = (modelName || 'aarka').toLowerCase();
  if (norm.includes('claude')) {
    return {
      provider: 'claude' as const,
      name: 'Claude Sonnet',
      badge: 'Claude · Constitutional Safety',
      badge_color: 'border-amber-500/40 bg-amber-500/15 text-amber-700 dark:text-amber-400',
      accent_color: '#C15F3D',
      agent_ref: 'Claude',
    };
  } else if (norm.includes('gemini')) {
    return {
      provider: 'gemini' as const,
      name: 'Gemini Pro',
      badge: 'Gemini · Multimodal Verification',
      badge_color: 'border-blue-500/30 bg-blue-500/10 text-blue-700 dark:text-blue-400',
      accent_color: '#2563EB',
      agent_ref: 'Gemini',
    };
  } else {
    return {
      provider: 'aarka' as const,
      name: 'Aarka AI',
      badge: 'Aarka Engine · Autonomous Execution',
      badge_color: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400',
      accent_color: '#0D9488',
      agent_ref: 'Aarka',
    };
  }
}

export function detectFileCreationIntent(raw: string): { filename: string; isPython: boolean } | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  const lower = trimmed.toLowerCase();

  const hasActionVerb = /\b(create|write|generate|add|make|save|modify|edit|build)\b/i.test(lower);
  if (!hasActionVerb) return null;

  const fileMatch = trimmed.match(/\b([a-zA-Z0-9_\-\.\/]+\.(?:py|ts|tsx|js|jsx|json|yaml|yml|sh|bash|sql|html|css|env|toml|txt))\b/i);
  if (!fileMatch) return null;

  const filename = fileMatch[1];
  return {
    filename,
    isPython: filename.endsWith('.py'),
  };
}

// ── Multi-Asset Financial Knowledge Base ──

export interface AssetInfo {
  symbol: string;
  name: string;
  category: 'Stock' | 'Index' | 'Commodity' | 'Crypto' | 'Forex';
  currency: string;
  lotSize?: number;
  basePrice?: number;
}

export type MarketRegime = 'BULLISH' | 'BEARISH' | 'NEUTRAL' | 'REVERSAL' | 'MULTI_REGIME' | 'ALL_REGIMES';

const KNOWN_FINANCIAL_ASSETS: Record<string, AssetInfo> = {
  // Commodities
  'gold': { symbol: 'GOLD', name: 'Gold', category: 'Commodity', currency: '$' },
  'silver': { symbol: 'SILVER', name: 'Silver', category: 'Commodity', currency: '$' },
  'crude oil': { symbol: 'CRUDE OIL', name: 'Crude Oil', category: 'Commodity', currency: '$' },
  'crude': { symbol: 'CRUDE OIL', name: 'Crude Oil', category: 'Commodity', currency: '$' },
  'oil': { symbol: 'CRUDE OIL', name: 'Crude Oil', category: 'Commodity', currency: '$' },
  'brent': { symbol: 'BRENT', name: 'Brent Crude', category: 'Commodity', currency: '$' },
  'natural gas': { symbol: 'NATURAL GAS', name: 'Natural Gas', category: 'Commodity', currency: '$' },
  'gas': { symbol: 'NATURAL GAS', name: 'Natural Gas', category: 'Commodity', currency: '$' },
  'copper': { symbol: 'COPPER', name: 'Copper', category: 'Commodity', currency: '$' },
  'wheat': { symbol: 'WHEAT', name: 'Wheat', category: 'Commodity', currency: '$' },
  'corn': { symbol: 'CORN', name: 'Corn', category: 'Commodity', currency: '$' },

  // Crypto
  'bitcoin': { symbol: 'BTC', name: 'Bitcoin', category: 'Crypto', currency: '$' },
  'btc': { symbol: 'BTC', name: 'Bitcoin', category: 'Crypto', currency: '$' },
  'ethereum': { symbol: 'ETH', name: 'Ethereum', category: 'Crypto', currency: '$' },
  'eth': { symbol: 'ETH', name: 'Ethereum', category: 'Crypto', currency: '$' },
  'solana': { symbol: 'SOL', name: 'Solana', category: 'Crypto', currency: '$' },
  'sol': { symbol: 'SOL', name: 'Solana', category: 'Crypto', currency: '$' },
  'ripple': { symbol: 'XRP', name: 'Ripple', category: 'Crypto', currency: '$' },
  'xrp': { symbol: 'XRP', name: 'Ripple', category: 'Crypto', currency: '$' },
  'cardano': { symbol: 'ADA', name: 'Cardano', category: 'Crypto', currency: '$' },
  'ada': { symbol: 'ADA', name: 'Cardano', category: 'Crypto', currency: '$' },
  'doge': { symbol: 'DOGE', name: 'Dogecoin', category: 'Crypto', currency: '$' },
  'dogecoin': { symbol: 'DOGE', name: 'Dogecoin', category: 'Crypto', currency: '$' },
  'crypto': { symbol: 'CRYPTO', name: 'Crypto', category: 'Crypto', currency: '$' },

  // Forex
  'eurusd': { symbol: 'EUR/USD', name: 'EUR/USD', category: 'Forex', currency: '$' },
  'eur/usd': { symbol: 'EUR/USD', name: 'EUR/USD', category: 'Forex', currency: '$' },
  'gbpusd': { symbol: 'GBP/USD', name: 'GBP/USD', category: 'Forex', currency: '$' },
  'gbp/usd': { symbol: 'GBP/USD', name: 'GBP/USD', category: 'Forex', currency: '$' },
  'usdjpy': { symbol: 'USD/JPY', name: 'USD/JPY', category: 'Forex', currency: '¥' },
  'usd/jpy': { symbol: 'USD/JPY', name: 'USD/JPY', category: 'Forex', currency: '¥' },
  'usdinr': { symbol: 'USD/INR', name: 'USD/INR', category: 'Forex', currency: '₹' },
  'usd/inr': { symbol: 'USD/INR', name: 'USD/INR', category: 'Forex', currency: '₹' },
  'audusd': { symbol: 'AUD/USD', name: 'AUD/USD', category: 'Forex', currency: '$' },
  'aud/usd': { symbol: 'AUD/USD', name: 'AUD/USD', category: 'Forex', currency: '$' },
  'forex': { symbol: 'FOREX', name: 'Forex FX', category: 'Forex', currency: '$' },

  // Indices
  'nifty': { symbol: 'NIFTY', name: 'NIFTY 50', category: 'Index', currency: '₹' },
  'nifty 50': { symbol: 'NIFTY', name: 'NIFTY 50', category: 'Index', currency: '₹' },
  'banknifty': { symbol: 'BANKNIFTY', name: 'Bank Nifty', category: 'Index', currency: '₹' },
  'bank nifty': { symbol: 'BANKNIFTY', name: 'Bank Nifty', category: 'Index', currency: '₹' },
  'sensex': { symbol: 'SENSEX', name: 'BSE Sensex', category: 'Index', currency: '₹' },
  'finnifty': { symbol: 'FINNIFTY', name: 'Fin Nifty', category: 'Index', currency: '₹' },
  's&p 500': { symbol: 'S&P 500', name: 'S&P 500', category: 'Index', currency: '$' },
  'sp500': { symbol: 'S&P 500', name: 'S&P 500', category: 'Index', currency: '$' },
  's&p': { symbol: 'S&P 500', name: 'S&P 500', category: 'Index', currency: '$' },
  'nasdaq': { symbol: 'NASDAQ', name: 'Nasdaq 100', category: 'Index', currency: '$' },
  'dow': { symbol: 'DOW JONES', name: 'Dow Jones', category: 'Index', currency: '$' },
  'dow jones': { symbol: 'DOW JONES', name: 'Dow Jones', category: 'Index', currency: '$' },

  // Stocks
  'reliance': { symbol: 'RELIANCE', name: 'Reliance Industries', category: 'Stock', currency: '₹' },
  'tcs': { symbol: 'TCS', name: 'Tata Consultancy Services', category: 'Stock', currency: '₹' },
  'infosys': { symbol: 'INFY', name: 'Infosys', category: 'Stock', currency: '₹' },
  'infy': { symbol: 'INFY', name: 'Infosys', category: 'Stock', currency: '₹' },
  'hdfc': { symbol: 'HDFCBANK', name: 'HDFC Bank', category: 'Stock', currency: '₹' },
  'hdfc bank': { symbol: 'HDFCBANK', name: 'HDFC Bank', category: 'Stock', currency: '₹' },
  'icici': { symbol: 'ICICIBANK', name: 'ICICI Bank', category: 'Stock', currency: '₹' },
  'icici bank': { symbol: 'ICICIBANK', name: 'ICICI Bank', category: 'Stock', currency: '₹' },
  'sbi': { symbol: 'SBIN', name: 'State Bank of India', category: 'Stock', currency: '₹' },
  'state bank': { symbol: 'SBIN', name: 'State Bank of India', category: 'Stock', currency: '₹' },
  'tata motors': { symbol: 'TATAMOTORS', name: 'Tata Motors', category: 'Stock', currency: '₹' },
  'tata steel': { symbol: 'TATASTEEL', name: 'Tata Steel', category: 'Stock', currency: '₹' },
  'apple': { symbol: 'AAPL', name: 'Apple', category: 'Stock', currency: '$' },
  'aapl': { symbol: 'AAPL', name: 'Apple', category: 'Stock', currency: '$' },
  'tesla': { symbol: 'TSLA', name: 'Tesla', category: 'Stock', currency: '$' },
  'tsla': { symbol: 'TSLA', name: 'Tesla', category: 'Stock', currency: '$' },
  'nvidia': { symbol: 'NVDA', name: 'Nvidia', category: 'Stock', currency: '$' },
  'nvda': { symbol: 'NVDA', name: 'Nvidia', category: 'Stock', currency: '$' },
  'microsoft': { symbol: 'MSFT', name: 'Microsoft', category: 'Stock', currency: '$' },
  'msft': { symbol: 'MSFT', name: 'Microsoft', category: 'Stock', currency: '$' },
  'google': { symbol: 'GOOGL', name: 'Alphabet Google', category: 'Stock', currency: '$' },
  'amazon': { symbol: 'AMZN', name: 'Amazon', category: 'Stock', currency: '$' },
  'meta': { symbol: 'META', name: 'Meta Platforms', category: 'Stock', currency: '$' },
};

export function generateCandidateStrategiesForAsset(
  asset: AssetInfo,
  regime: MarketRegime,
  _isOptionsIntent: boolean = false
): { master_recommended: string; candidates: CandidateFinanceStrategy[] } {
  // Do not fabricate static strikes, premiums, win rates, or risk metrics client-side;
  // live calculations are performed exclusively by the backend.
  return {
    master_recommended: '',
    candidates: [
      {
        candidate_id: 'backend_live',
        category: regime,
        technology_tag: regime,
        strategy_name: `${asset.symbol} Live Backend Analysis`,
        strategy_type: 'Live Analysis',
        legs: [],
      },
    ],
  };
}

export function detectFinanceStrategyIntent(raw: string): {
  asset: AssetInfo;
  regime: MarketRegime;
  isOptionsIntent: boolean;
  symbol: string;
  signal: string;
} | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  const lower = trimmed.toLowerCase();
  // Guard 1: Educational / Informational Q&A must never trigger strategy card.
  // e.g. "what is RSI", "what are bullish stocks in NSE", "explain MACD"
  const EDUCATIONAL_PREFIXES = [
    'what is ', 'what are ', 'what does ', 'what do ', "what's ",
    'who is ', 'who are ', 'explain ', 'how does ', 'how do ',
    'how is ', 'define ', 'definition of ', 'meaning of ',
    'tell me about ', 'formula for ', 'how to calculate ',
    'difference between ', 'why is ', 'why does ', 'can you explain ',
    'show me ', 'list ', 'find ', 'search ',
  ];
  const EXPLICIT_STRATEGY_VERBS = [
    'execute', 'suggest strategy', 'recommend strategy', 'strategy for',
    'give me a strategy', 'what strategy', 'which strategy', 'choose strategy',
    'pick strategy', 'trading strategy for', 'trade plan for',
  ];
  const isEducationalOrScreener = (
    EDUCATIONAL_PREFIXES.some((p) => lower.startsWith(p)) &&
    !EXPLICIT_STRATEGY_VERBS.some((v) => lower.includes(v))
  );
  if (isEducationalOrScreener) return null;

  // Guard 2: Screener-style queries ("bullish stocks in NSE", "bearish shares to buy") must
  // reach the backend screener — they are NOT strategy-selection requests.
  const SCREENER_PATTERN = /\b(stocks?|shares?|companies|equities|scrips?)\b/i;
  const SCREENER_CONTEXT = /\b(in\s+nse|in\s+bse|in\s+india|to\s+buy|to\s+watch|to\s+invest|for\s+investment)\b/i;
  if (SCREENER_PATTERN.test(lower) && SCREENER_CONTEXT.test(lower)) return null;

  // Financial strategy trigger signals
  const hasStrategyKeywords =
    /\b(strategy|strategies|setup|setups|trade|trading|screen|scanner|bullish|bearish|neutral|reversal|options?|call|put|spread|straddle|condor)\b/i.test(lower) ||
    /what\s+strategy\s+to\s+choose|which\s+strategy|choose\s+strategy|trade\s+plan|what\s+strategy/i.test(lower);

  if (!hasStrategyKeywords) return null;

  // 1. Identify financial asset
  let matchedAsset: AssetInfo | null = null;
  const sortedNames = Object.keys(KNOWN_FINANCIAL_ASSETS).sort((a, b) => b.length - a.length);

  for (const name of sortedNames) {
    const regex = new RegExp(`\\b${name.replace('/', '\\/')}\\b`, 'i');
    if (regex.test(lower)) {
      matchedAsset = KNOWN_FINANCIAL_ASSETS[name];
      break;
    }
  }

  // Ticker symbol regex fallback (e.g. BTC, ETH, NIFTY, GOLD, TSLA, AAPL, etc.)
  if (!matchedAsset) {
    const tickerMatch = trimmed.match(/\b(NIFTY|BANKNIFTY|FINNIFTY|SENSEX|GOLD|SILVER|CRUDE|BRENT|BTC|ETH|SOL|XRP|ADA|DOGE|EURUSD|GBPUSD|USDINR|USDJPY|RELIANCE|TCS|INFY|HDFC|AAPL|TSLA|NVDA|MSFT)\b/i);
    if (tickerMatch) {
      const t = tickerMatch[1].toLowerCase();
      matchedAsset = KNOWN_FINANCIAL_ASSETS[t] || {
        symbol: tickerMatch[1].toUpperCase(),
        name: tickerMatch[1].toUpperCase(),
        category: 'Stock',
        currency: '$',
      };
    }
  }

  if (!matchedAsset) {
    // If user asks about strategy, regime, or what strategy to choose without a specific asset
    if (
      /(bullish|bearish|neutral|reversal)/i.test(lower) ||
      /what\s+strategy|which\s+strategy|choose\s+strategy|trade\s+plan|recommend\s+strategy/i.test(lower) ||
      /(strategy|strategies)\b/i.test(lower)
    ) {
      matchedAsset = {
        symbol: 'MARKET',
        name: 'Financial Market',
        category: 'Stock',
        currency: '$',
      };
    } else {
      return null;
    }
  }

  // 2. Identify market regimes mentioned
  const regimes: string[] = [];
  if (/\b(bullish|bull|long|uptrend|buy|buying)\b/i.test(lower)) regimes.push('BULLISH');
  if (/\b(bearish|bear|short|downtrend|sell|selling)\b/i.test(lower)) regimes.push('BEARISH');
  if (/\b(neutral|range-bound|range bound|sideways|consolidation|condor)\b/i.test(lower)) regimes.push('NEUTRAL');
  if (/\b(reversal|mean reversion|mean-reversion|pivot|contrarian|exhaustion|turnaround)\b/i.test(lower)) regimes.push('REVERSAL');

  let regime: MarketRegime = 'ALL_REGIMES';
  if (regimes.length === 1) {
    regime = regimes[0] as MarketRegime;
  } else if (regimes.length > 1) {
    regime = 'MULTI_REGIME';
  } else {
    regime = 'ALL_REGIMES';
  }

  const isOptionsIntent = /\b(option|options|strike|expiry|spread|straddle|condor)\b/i.test(lower);

  return {
    symbol: matchedAsset.symbol,
    signal: regime,
    asset: matchedAsset,
    regime,
    isOptionsIntent,
  };
}

export function detectSubmissionApproval(
  raw: string,
  selectedModel: string = 'aarka'
): ToolApprovalRequest | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (!trimmed) return null;

  const persona = detectModelPersona(selectedModel);
  const agentRef = persona.agent_ref;

  // 1. Direct Terminal Command (BashTool)
  if (isTerminalCommand(trimmed)) {
    return {
      approval_id: 'cmd-gate-' + Date.now(),
      tool_name: 'BashTool',
      arguments: { command: trimmed },
      mutation_risk: 'high',
      action_hash: 'cmd-' + Math.random().toString(36).substring(2, 10),
      description: 'Execute terminal command: ' + trimmed,
      human_summary: 'Allow run ' + trimmed + '?',
      command_preview: trimmed,
      timeout_seconds: 120,
      created_at: Date.now(),
      status: 'pending',
      model_persona: persona,
      dynamic_options: [
        {
          id: 1,
          action: 'allow_once',
          label: `Execute '${trimmed}' in isolated sandbox`,
          detail: 'Run shell command safely within workspace execution constraints.',
          recommended: true,
        },
        {
          id: 2,
          action: 'allow_and_stream',
          label: `Execute '${trimmed}' and stream live terminal output`,
          detail: 'Stream stdout & stderr chunks directly to chat console.',
        },
        {
          id: 3,
          action: 'customize',
          label: 'Edit command parameters before execution',
          detail: 'Modify flags, arguments, or environment variables.',
        },
        {
          id: 4,
          action: 'always_allow',
          label: `Always allow '${trimmed}' in this session (Always Allow)`,
          detail: 'Whitelist this command pattern to prevent redundant authorization gates.',
        },
        {
          id: 5,
          action: 'deny',
          label: `No (tell ${agentRef} what to do instead)`,
          detail: 'Halt command execution and redirect agent workflow.',
        },
      ],
    };
  }

  // 2. Microservice / Script File Creation (FileEditTool)
  const fileIntent = detectFileCreationIntent(trimmed);
  if (fileIntent) {
    const { filename, isPython } = fileIntent;
    const isPy = isPython;
    return {
      approval_id: 'file-gate-' + Date.now(),
      tool_name: 'FileEditTool',
      arguments: { path: filename },
      target_resource: filename,
      mutation_risk: 'high',
      action_hash: 'file-' + Math.random().toString(36).substring(2, 10),
      description: 'Modify file: ' + filename,
      human_summary: 'Allow modify file: ' + filename + '?',
      timeout_seconds: 120,
      created_at: Date.now(),
      status: 'pending',
      model_persona: persona,
      dynamic_options: [
        {
          id: 1,
          action: 'allow_once',
          label: `Allow & save '${filename}' to workspace`,
          detail: 'Write verified script directly into the workspace root.',
          recommended: true,
        },
        {
          id: 2,
          action: isPy ? 'allow_and_run' : 'allow_in_conversation',
          label: `Save '${filename}' and execute immediately (${isPy ? 'python ' + filename : 'inspect in workspace'})`,
          detail: 'Atomic disk write followed by automatic execution in sandbox.',
        },
        {
          id: 3,
          action: 'customize',
          label: `Inspect & customize '${filename}' code before committing`,
          detail: 'Review diff lines, modify parameters, or adjust imports.',
        },
        {
          id: 4,
          action: 'always_allow',
          label: 'Always allow workspace file modifications in this session (Always Allow)',
          detail: `Auto-approves future file writes by ${agentRef} for the remainder of this session.`,
        },
        {
          id: 5,
          action: 'deny',
          label: `No (tell ${agentRef} what to do instead)`,
          detail: 'Reject this file write and provide alternate requirements or corrections.',
        },
      ],
    };
  }

  // 3. Finance queries pass directly to the backend for live market data and
  // real strategy computation (no client-side fabricated prices or templates).
  return null;
}
