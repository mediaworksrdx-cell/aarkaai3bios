'use client';

import React, { useState, useRef, useEffect, useCallback } from 'react';
import { ArrowUp, Square, Sparkles, ArrowRight, Mic, MicOff } from 'lucide-react';
import { ModelSwitcher } from './ModelSwitcher';
import { EffortLevel, ToolApprovalRequest, CandidateFinanceStrategy } from '@/types';
import { SKILL_CATEGORIES } from '@/components/skills/SkillsModal';
import { isTerminalCommand, detectSubmissionApproval } from '@/lib/commandDetection';
import { FloatingApprovalDrawer } from './FloatingApprovalDrawer';
import { useChatContext } from '@/context/ChatContext';

const ALL_SKILLS = SKILL_CATEGORIES.flatMap((cat) =>
  cat.skills.map((s) => ({
    name: s.name,
    category: cat.category,
    description: s.description,
  }))
);

interface ChatInputProps {
  onSend: (message: string) => void;
  onStop?: () => void;
  isStreaming: boolean;
  selectedModel: string;
  onModelChange: (modelId: string) => void;
  reasoningEffort?: EffortLevel;
  onEffortChange?: (effort: EffortLevel) => void;
}

export function ChatInput({
  onSend,
  onStop,
  isStreaming,
  selectedModel,
  onModelChange,
  reasoningEffort = 'medium',
  onEffortChange,
}: ChatInputProps) {
  const [input, setInput] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [dismissedMention, setDismissedMention] = useState(false);
  const [pendingCommand, setPendingCommand] = useState<string | null>(null);
  const [pendingApproval, setPendingApproval] = useState<ToolApprovalRequest | null>(null);
  const [isListening, setIsListening] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const recognitionRef = useRef<any>(null);
  const inputRef = useRef(input);
  const baseTextRef = useRef('');

  useEffect(() => {
    inputRef.current = input;
  }, [input]);

  // Consume backend SSE approval requests and user settings from context
  const { activeApprovalRequest, userSettings } = useChatContext();

  // Merge: local intercepted command approval takes priority over backend SSE approval
  const effectiveApproval = pendingApproval || activeApprovalRequest || null;

  // Auto-resize textarea as user types & toggle overflow
  const adjustHeight = () => {
    const el = textareaRef.current;
    if (el) {
      el.style.height = 'auto';
      const maxHeight = 220;
      const targetHeight = Math.min(el.scrollHeight, maxHeight);
      el.style.height = `${Math.max(targetHeight, 48)}px`;
      el.style.overflowY = el.scrollHeight > maxHeight ? 'auto' : 'hidden';
    }
  };

  useEffect(() => {
    adjustHeight();
  }, [input]);

  // Synchronize any browser-restored form values on mount
  useEffect(() => {
    const el = textareaRef.current;
    if (el && el.value && el.value !== input) {
      setInput(el.value);
    }
  }, []);

  // Check if user is typing an @ or / mention
  const lastToken = input.split(/\s+/).pop() || '';
  const isTrigger = !dismissedMention && (lastToken.startsWith('@') || lastToken.startsWith('/'));
  const triggerChar = isTrigger ? lastToken[0] : '';
  const mentionQuery = isTrigger ? lastToken.slice(1).toLowerCase() : '';

  const matchingSkills = isTrigger
    ? ALL_SKILLS.filter(
        (s) =>
          s.name.toLowerCase().includes(mentionQuery) ||
          s.category.toLowerCase().includes(mentionQuery) ||
          s.description.toLowerCase().includes(mentionQuery)
      )
    : [];

  useEffect(() => {
    setSelectedIndex(0);
  }, [mentionQuery]);

  const selectSkill = (skillName: string) => {
    const tokens = input.split(' ');
    if (tokens.length > 0) {
      tokens[tokens.length - 1] = `${triggerChar}${skillName} `;
    } else {
      tokens.push(`${triggerChar}${skillName} `);
    }
    const nextText = tokens.join(' ');
    setInput(nextText);
    setDismissedMention(false);
    textareaRef.current?.focus();
  };

  const effectiveInput = input || (textareaRef.current ? textareaRef.current.value : '');
  const hasContent = Boolean(effectiveInput.trim());

  // Cleanup object URLs and speech recognition on unmount
  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // ignore
        }
      }
    };
  }, []);

  const toggleListening = () => {
    if (typeof window === 'undefined') return;

    if (isListening) {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch (e) {
          console.warn('Error stopping speech recognition:', e);
        }
        recognitionRef.current = null;
      }
      setIsListening(false);
      baseTextRef.current = (inputRef.current || textareaRef.current?.value || '').trim();
      return;
    }

    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (!SpeechRecognition) {
      alert('Speech recognition is not supported in this browser. Please use Google Chrome, Edge, or a Chromium-based browser.');
      return;
    }

    try {
      const recognition = new SpeechRecognition();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = 'en-US';

      // Capture whatever text is already in the input when the user activates Voice
      const initialText = (inputRef.current || textareaRef.current?.value || '').trim();
      baseTextRef.current = initialText;

      recognition.onstart = () => {
        setIsListening(true);
      };

      recognition.onresult = (event: any) => {
        let finalTranscript = '';
        let interimTranscript = '';

        for (let i = 0; i < event.results.length; ++i) {
          const res = event.results[i];
          const transcript = res[0]?.transcript || '';
          if (res.isFinal) {
            if (finalTranscript && !finalTranscript.endsWith(' ') && !transcript.startsWith(' ')) {
              finalTranscript += ' ';
            }
            finalTranscript += transcript;
          } else {
            if (interimTranscript && !interimTranscript.endsWith(' ') && !transcript.startsWith(' ')) {
              interimTranscript += ' ';
            }
            interimTranscript += transcript;
          }
        }

        const parts: string[] = [];
        const base = baseTextRef.current.trim();
        if (base) parts.push(base);

        const finalPart = finalTranscript.trim();
        if (finalPart) parts.push(finalPart);

        const interimPart = interimTranscript.trim();
        if (interimPart) parts.push(interimPart);

        const fullText = parts.join(' ');
        setInput(fullText);
        if (textareaRef.current) {
          textareaRef.current.value = fullText;
        }
        adjustHeight();
      };

      recognition.onerror = (event: any) => {
        if (event.error === 'no-speech') {
          return;
        }
        console.warn('Speech recognition error:', event.error);
        setIsListening(false);
        recognitionRef.current = null;
        baseTextRef.current = (inputRef.current || textareaRef.current?.value || '').trim();
      };

      recognition.onend = () => {
        setIsListening(false);
        recognitionRef.current = null;
        baseTextRef.current = (inputRef.current || textareaRef.current?.value || '').trim();
      };

      recognitionRef.current = recognition;
      recognition.start();
    } catch (err) {
      console.error('Failed to initialize speech recognition:', err);
      setIsListening(false);
      recognitionRef.current = null;
    }
  };

  const handleCancelApproval = () => {
    setPendingApproval(null);
    setPendingCommand(null);
    // Return focus to the same text field and preserve the entered command
    setTimeout(() => {
      textareaRef.current?.focus();
    }, 50);
  };

  const handleResolveCommandApproval = async (
    approvalId: string,
    decision: 'approve' | 'deny',
    reason?: string,
    selectedMasterStrategy?: string
  ) => {
    if (decision === 'approve') {
      let cmdToExecute = pendingCommand || effectiveInput.trim();

      // If user approved a finance strategy and selected a candidate, format explicit execution prompt
      if (pendingApproval && (pendingApproval.tool_name === 'FinanceStrategyMasterSelection' || pendingApproval.arguments?.candidates)) {
        const candidates = pendingApproval.arguments?.candidates as CandidateFinanceStrategy[] | undefined;
        const symbol = pendingApproval.arguments?.symbol || '';
        const category = pendingApproval.arguments?.category || '';
        if (candidates && candidates.length > 0) {
          const chosen = (selectedMasterStrategy && candidates.find((c) => c.candidate_id === selectedMasterStrategy)) || candidates[0];
          if (chosen) {
            cmdToExecute = `Execute ${chosen.strategy_name} for ${symbol || 'asset'}${category ? ` (${category})` : ''}: ${chosen.rationale || `Follow disciplined risk parameters with ${chosen.win_rate_est || 'high'} win rate and ${chosen.risk_reward_actual || '1:2+'} R:R`}`;
          }
        }
      }

      setPendingApproval(null);
      setPendingCommand(null);
      setInput('');
      setDismissedMention(false);
      if (textareaRef.current) {
        textareaRef.current.value = '';
        textareaRef.current.style.height = 'auto';
        textareaRef.current.style.overflowY = 'hidden';
      }
      onSend(cmdToExecute);
    } else {
      handleCancelApproval();
    }
  };

  const handleSubmit = () => {
    const textToSend = effectiveInput.trim();
    if (!textToSend || isStreaming) return;

    // Intent detection step: intercept commands, file edits, and finance strategies before execution
    try {
      const interceptedApproval = detectSubmissionApproval(textToSend, selectedModel);
      if (interceptedApproval) {
        console.log('[Aarka Intent Intercepted]', interceptedApproval);
        setPendingCommand(textToSend);
        setPendingApproval(interceptedApproval);
        return;
      }
    } catch (err) {
      console.warn('[Aarka Intent Interception Warning]', err);
    }

    // Stop voice recognition if currently active upon submit
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {}
      recognitionRef.current = null;
    }
    setIsListening(false);
    baseTextRef.current = '';

    setInput('');
    if (textareaRef.current) {
      textareaRef.current.value = '';
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.overflowY = 'hidden';
    }
    onSend(textToSend);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (isTrigger && matchingSkills.length > 0) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setSelectedIndex((prev) => (prev + 1) % matchingSkills.length);
        return;
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        setSelectedIndex((prev) => (prev - 1 + matchingSkills.length) % matchingSkills.length);
        return;
      }
      if (e.key === 'Enter' || e.key === 'Tab') {
        e.preventDefault();
        selectSkill(matchingSkills[selectedIndex].name);
        return;
      }
      if (e.key === 'Escape') {
        e.preventDefault();
        setDismissedMention(true);
        return;
      }
    }

    const enterToSend = userSettings?.enterToSend !== false;
    if (enterToSend) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSubmit();
      }
    } else {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        handleSubmit();
      }
    }
  };

  return (
    <div className="sticky bottom-0 w-full p-3 sm:p-4 bg-gradient-to-t from-[var(--bg-primary)] via-[var(--bg-primary)] to-transparent pt-6">
      <div className="max-w-4xl mx-auto flex flex-col gap-2">
        {/* Floating Mention Autocomplete Popup */}
        {isTrigger && matchingSkills.length > 0 && (
          <div className="bg-[var(--bg-secondary)] border border-[var(--border-accent)] rounded-2xl shadow-xl overflow-hidden mb-1 max-h-60 overflow-y-auto z-30">
            <div className="px-3.5 py-2 border-b border-[var(--border)] bg-[var(--bg-tertiary)]/50 flex items-center justify-between">
              <span className="text-[11px] font-semibold text-[var(--text-secondary)] flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
                Autonomous Skills ({matchingSkills.length})
              </span>
              <span className="text-[10px] text-[var(--text-tertiary)]">
                ↑↓ to navigate, Enter or click to select
              </span>
            </div>
            <div className="p-1.5 flex flex-col gap-1">
              {matchingSkills.map((skill, index) => {
                const isSelected = index === selectedIndex;
                return (
                  <button
                    key={skill.name}
                    type="button"
                    onClick={() => selectSkill(skill.name)}
                    className={`w-full text-left px-3 py-2 rounded-xl transition-all flex items-center justify-between gap-3 ${
                      isSelected
                        ? 'bg-[var(--accent-muted)] border border-[var(--border-accent)]'
                        : 'hover:bg-[var(--bg-tertiary)] text-[var(--text-primary)] border border-transparent'
                    }`}
                  >
                    <div className="flex flex-col min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-[var(--accent-primary)]">
                          {triggerChar}{skill.name}
                        </span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-[var(--bg-tertiary)] text-[var(--text-secondary)] font-medium">
                          {skill.category}
                        </span>
                      </div>
                      <span className="text-xs text-[var(--text-tertiary)] truncate mt-0.5">
                        {skill.description}
                      </span>
                    </div>
                    <ArrowRight className="w-3.5 h-3.5 text-[var(--text-tertiary)] flex-shrink-0" />
                  </button>
                );
              })}
            </div>
          </div>
        )}
        {/* Input-Anchored Approval Drawer (emerges above input, Claude/Gamma style) */}
        {effectiveApproval && (
          <FloatingApprovalDrawer
            request={effectiveApproval}
            onResolve={pendingApproval ? handleResolveCommandApproval : undefined}
            onDismiss={pendingApproval ? handleCancelApproval : undefined}
            anchorMode="inline"
          />
        )}

        {/* Input Area Card */}
        <div className="flex flex-col bg-[var(--bg-secondary)] border border-[var(--border)] rounded-2xl shadow-[var(--shadow-lg)] focus-within:border-[var(--border-accent)] focus-within:shadow-[var(--shadow-float)] transition-all duration-200 p-2 sm:p-3">
          {/* Textarea */}
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              adjustHeight();
            }}
            onInput={(e) => {
              const val = (e.target as HTMLTextAreaElement).value;
              if (val !== input) setInput(val);
              adjustHeight();
            }}
            onFocus={() => {
              const el = textareaRef.current;
              if (el && el.value && el.value !== input) {
                setInput(el.value);
                adjustHeight();
              }
            }}
            onKeyDown={handleKeyDown}
            placeholder={
              isListening
                ? "Listening... speak now..."
                : isStreaming
                ? "Type your next message or instructions..."
                : userSettings?.enterToSend === false
                ? "Ask Aarka anything... (Ctrl+Enter to send, Enter for new line)"
                : "Ask Aarka anything... (Enter to send, Shift+Enter for new line)"
            }
            disabled={false}
            rows={1}
            style={{ overflowY: 'hidden' }}
            className="w-full max-h-[220px] min-h-[48px] bg-transparent text-[var(--text-primary)] placeholder-[var(--text-tertiary)] resize-none outline-none py-2 px-2 text-sm sm:text-base leading-relaxed overflow-y-hidden scrollbar-none"
          />

          {/* Bottom Toolbar */}
          <div className="flex items-center justify-between gap-2 pt-2 border-t border-[var(--border)]/50 mt-1">
            <div className="flex items-center gap-1.5">
              {/* Dual Model & Reasoning Effort Switcher */}
              <ModelSwitcher
                selectedModel={selectedModel}
                onModelChange={onModelChange}
                reasoningEffort={reasoningEffort}
                onEffortChange={onEffortChange}
                direction="up"
              />

              {/* Microphone Voice-to-Text Button */}
              <button
                type="button"
                onClick={toggleListening}
                className={`
                  h-8 px-2.5 flex items-center gap-1.5 text-xs font-medium border rounded-lg transition-all cursor-pointer shadow-xs
                  ${
                    isListening
                      ? 'bg-red-500/15 border-red-500/50 text-red-400 animate-pulse shadow-sm shadow-red-500/20'
                      : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-tertiary)] bg-[var(--bg-primary)]/50 border-[var(--border)]'
                  }
                `}
                title={isListening ? 'Stop voice recording' : 'Voice input (Microphone)'}
                data-testid="microphone-button"
              >
                {isListening ? (
                  <>
                    <MicOff className="w-4 h-4 text-red-400" />
                    <span className="hidden sm:inline text-[11px] text-red-400 font-medium">Listening...</span>
                    <span className="w-2 h-2 rounded-full bg-red-500 animate-ping ml-0.5 hidden sm:inline-block" />
                  </>
                ) : (
                  <>
                    <Mic className="w-4 h-4" />
                    <span className="hidden sm:inline text-[11px] font-medium">Voice</span>
                  </>
                )}
              </button>
            </div>

            <div className="flex items-center gap-2">
              <span className="hidden sm:inline-block text-[11px] font-mono text-[var(--text-tertiary)] mr-1 select-none">
                {effectiveInput.length > 0 ? `${effectiveInput.length} chars` : 'Markdown supported'}
              </span>

              {isStreaming ? (
                <button
                  onClick={onStop}
                  type="button"
                  className="w-9 h-9 flex items-center justify-center rounded-full bg-red-500 hover:bg-red-600 text-white shadow-md transition-all duration-200 cursor-pointer"
                  title="Stop generation"
                >
                  <Square className="w-3.5 h-3.5 fill-current" />
                </button>
              ) : (
                <button
                  onClick={handleSubmit}
                  disabled={!hasContent}
                  type="button"
                  className={`
                    w-9 h-9 flex items-center justify-center rounded-full transition-all duration-200
                    ${
                      hasContent
                        ? 'bg-gradient-to-r from-[#E56A47] to-[#B84F2E] hover:from-[#EB7654] hover:to-[#C65734] text-white shadow-md shadow-[#C15F3D]/25 hover:shadow-lg hover:shadow-[#C15F3D]/35 hover:scale-105 active:scale-95 cursor-pointer'
                        : 'bg-[var(--bg-tertiary)] text-[var(--text-tertiary)] opacity-40 cursor-not-allowed'
                    }
                  `}
                  title="Send message (Enter)"
                >
                  <ArrowUp className="w-4 h-4 stroke-[2.5]" />
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Legal / Accuracy Disclaimer */}
        <div className="text-center text-[11px] text-[var(--text-tertiary)] font-sans">
          Aarka AI can make mistakes. Verify critical facts and financial models.
        </div>
      </div>
    </div>
  );
}
