import React from 'react';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { ChatInput } from '../ChatInput';

// Mock useChatContext
vi.mock('@/context/ChatContext', () => ({
  useChatContext: () => ({
    resolveApproval: vi.fn(),
    alwaysAllowTool: vi.fn(),
    dismissActiveApproval: vi.fn(),
  }),
}));

describe('ChatInput Command & Intent Permission Flow - Multi-Asset & Regimes', () => {
  it('submits normal conversational text directly without showing permission popup', () => {
    const onSend = vi.fn();
    render(
      <ChatInput
        onSend={onSend}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const textarea = screen.getByPlaceholderText(/Ask Aarka anything/i);
    fireEvent.change(textarea, { target: { value: 'Explain quantum computing in simple terms' } });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false });

    expect(onSend).toHaveBeenCalledWith('Explain quantum computing in simple terms');
    expect(screen.queryByTestId('floating-approval-drawer')).not.toBeInTheDocument();
  });

  it('Case 1: Intercepts terminal command df -h on Enter, displays popup with BashTool, and executes upon approval', async () => {
    const onSend = vi.fn();
    render(
      <ChatInput
        onSend={onSend}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const textarea = screen.getByPlaceholderText(/Ask Aarka anything/i);
    fireEvent.change(textarea, { target: { value: 'df -h' } });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false });

    // onSend should NOT have been called yet!
    expect(onSend).not.toHaveBeenCalled();

    // Popup should be visible with exact command and options matching reference
    const drawer = screen.getByTestId('floating-approval-drawer');
    expect(drawer).toBeInTheDocument();
    expect(within(drawer).getByText('Allow run df -h?')).toBeInTheDocument();
    expect(within(drawer).getByText('df -h')).toBeInTheDocument();
    expect(within(drawer).getByText("Execute 'df -h' in isolated sandbox")).toBeInTheDocument();
    expect(within(drawer).getByText("Execute 'df -h' and stream live terminal output")).toBeInTheDocument();
    expect(within(drawer).getByText('Edit command parameters before execution')).toBeInTheDocument();
    expect(within(drawer).getByText("Always allow 'df -h' in this session (Always Allow)")).toBeInTheDocument();
    expect(within(drawer).getByText('No (tell Aarka what to do instead)')).toBeInTheDocument();

    // Approve
    const approveBtn = within(drawer).getByRole('button', { name: /Approve/i });
    fireEvent.click(approveBtn);

    await waitFor(() => {
      expect(onSend).toHaveBeenCalledWith('df -h');
    });
  });

  it('Case 2: Intercepts microservice file creation (FileEditTool) for api_service.py and displays dynamic options', async () => {
    const onSend = vi.fn();
    render(
      <ChatInput
        onSend={onSend}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const textarea = screen.getByPlaceholderText(/Ask Aarka anything/i);
    const prompt = 'Create a Python script api_service.py with a FastAPI health check and status endpoint';
    fireEvent.change(textarea, { target: { value: prompt } });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false });

    expect(onSend).not.toHaveBeenCalled();

    const drawer = screen.getByTestId('floating-approval-drawer');
    expect(drawer).toBeInTheDocument();
    expect(within(drawer).getByText('Allow modify file: api_service.py?')).toBeInTheDocument();
    expect(within(drawer).getByText('api_service.py')).toBeInTheDocument();
    expect(within(drawer).getByText('FileEditTool')).toBeInTheDocument();
    expect(within(drawer).getByText("Allow & save 'api_service.py' to workspace")).toBeInTheDocument();
    expect(within(drawer).getByText("Save 'api_service.py' and execute immediately (python api_service.py)")).toBeInTheDocument();
    expect(within(drawer).getByText("Inspect & customize 'api_service.py' code before committing")).toBeInTheDocument();
    expect(within(drawer).getByText('No (tell Aarka what to do instead)')).toBeInTheDocument();

    const approveBtn = within(drawer).getByRole('button', { name: /Approve/i });
    fireEvent.click(approveBtn);

    await waitFor(() => {
      expect(onSend).toHaveBeenCalledWith(prompt);
    });
  });

  it('Case 3: Sends NIFTY options strategy query directly to backend without fabricated client-side popup', () => {
    const onSend = vi.fn();
    render(
      <ChatInput
        onSend={onSend}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const textarea = screen.getByPlaceholderText(/Ask Aarka anything/i);
    const prompt = 'Screen top bullish options strategies for NIFTY';
    fireEvent.change(textarea, { target: { value: prompt } });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false });

    expect(screen.queryByTestId('floating-approval-drawer')).not.toBeInTheDocument();
    expect(onSend).toHaveBeenCalledWith(prompt);
  });

  it('Case 4: Sends Commodity strategy query directly to backend without client-side popup', () => {
    const onSend = vi.fn();
    render(
      <ChatInput
        onSend={onSend}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const textarea = screen.getByPlaceholderText(/Ask Aarka anything/i);
    const prompt = 'Suggest a reversal trading strategy for Gold';
    fireEvent.change(textarea, { target: { value: prompt } });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false });

    expect(screen.queryByTestId('floating-approval-drawer')).not.toBeInTheDocument();
    expect(onSend).toHaveBeenCalledWith(prompt);
  });

  it('Case 5: Sends Crypto strategy query directly to backend without client-side popup', () => {
    const onSend = vi.fn();
    render(
      <ChatInput
        onSend={onSend}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const textarea = screen.getByPlaceholderText(/Ask Aarka anything/i);
    const prompt = 'What neutral strategy should I use for Bitcoin?';
    fireEvent.change(textarea, { target: { value: prompt } });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false });

    expect(screen.queryByTestId('floating-approval-drawer')).not.toBeInTheDocument();
    expect(onSend).toHaveBeenCalledWith(prompt);
  });

  it('Case 7: Claude engine persona test for db_backup.py with amber badge and Claude tailored options', async () => {
    const onSend = vi.fn();
    render(
      <ChatInput
        onSend={onSend}
        isStreaming={false}
        selectedModel="claude-3-7-sonnet"
        onModelChange={vi.fn()}
      />
    );

    const textarea = screen.getByPlaceholderText(/Ask Aarka anything/i);
    const prompt = 'Write a backup script db_backup.py to compress and archive the database';
    fireEvent.change(textarea, { target: { value: prompt } });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false });

    expect(onSend).not.toHaveBeenCalled();

    const drawer = screen.getByTestId('floating-approval-drawer');
    expect(drawer).toBeInTheDocument();
    expect(within(drawer).getByText('Allow modify file: db_backup.py?')).toBeInTheDocument();
    expect(within(drawer).getByText('Claude · Constitutional Safety')).toBeInTheDocument();
    expect(within(drawer).getByText("Allow & save 'db_backup.py' to workspace")).toBeInTheDocument();
    expect(within(drawer).getByText('No (tell Claude what to do instead)')).toBeInTheDocument();

    const approveBtn = within(drawer).getByRole('button', { name: /Approve/i });
    fireEvent.click(approveBtn);

    await waitFor(() => {
      expect(onSend).toHaveBeenCalledWith(prompt);
    });
  });

  it('preserves entered text in field when popup is skipped/cancelled', async () => {
    const onSend = vi.fn();
    render(
      <ChatInput
        onSend={onSend}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const textarea = screen.getByPlaceholderText(/Ask Aarka anything/i) as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'df -h' } });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false });

    const drawer = screen.getByTestId('floating-approval-drawer');
    expect(drawer).toBeInTheDocument();

    const skipBtn = within(drawer).getByRole('button', { name: /Deny/i });
    fireEvent.click(skipBtn);

    expect(onSend).not.toHaveBeenCalled();
    expect(textarea.value).toBe('df -h');
  });
});

describe('ChatInput Toolbar & Microphone Features', () => {
  it('renders the microphone button with correct accessibility title', () => {
    render(
      <ChatInput
        onSend={vi.fn()}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const micBtn = screen.getByTestId('microphone-button');
    expect(micBtn).toBeInTheDocument();
    expect(micBtn).toHaveAttribute('title', 'Voice input (Microphone)');
  });

  it('submits typed message when send button is clicked and clears textarea', () => {
    const onSend = vi.fn();
    render(
      <ChatInput
        onSend={onSend}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const textarea = screen.getByPlaceholderText(/Ask Aarka anything/i) as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'Review this code' } });

    const sendBtn = screen.getByTitle(/Send message/i);
    fireEvent.click(sendBtn);

    expect(onSend).toHaveBeenCalledTimes(1);
    expect(onSend).toHaveBeenCalledWith('Review this code');
    expect(textarea.value).toBe('');
  });

  it('toggles microphone recording state when Web Speech API is present', () => {
    const mockStart = vi.fn();
    const mockStop = vi.fn();

    class MockSpeechRecognition {
      continuous = false;
      interimResults = false;
      lang = '';
      start = mockStart;
      stop = mockStop;
      abort = vi.fn();
      onstart: (() => void) | null = null;
      onresult: ((event: any) => void) | null = null;
      onerror: ((event: any) => void) | null = null;
      onend: (() => void) | null = null;
    }

    (window as any).SpeechRecognition = MockSpeechRecognition;

    render(
      <ChatInput
        onSend={vi.fn()}
        isStreaming={false}
        selectedModel="aarka-2.0"
        onModelChange={vi.fn()}
      />
    );

    const micBtn = screen.getByTestId('microphone-button');
    fireEvent.click(micBtn);

    expect(mockStart).toHaveBeenCalledTimes(1);

    delete (window as any).SpeechRecognition;
  });
});

