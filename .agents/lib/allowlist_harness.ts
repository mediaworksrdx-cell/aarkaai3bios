import { safeExec } from './safe_exec.ts';

export interface AllowedBinarySpec {
  binary: string;
  allowedSubcommands?: RegExp;
  blockedFlags?: RegExp;
}

export class AllowlistExecutionHarness {
  private static readonly ALLOWED_BINARIES: Map<string, AllowedBinarySpec> = new Map([
    [
      'npx',
      {
        binary: 'npx',
        allowedSubcommands: /^(tsc|vitest|eslint|prettier)$/,
        blockedFlags: /^(-e|--eval|-p|--print|-c|--call|--yes|-y)$/i
      }
    ],
    [
      'node',
      {
        binary: 'node',
        allowedSubcommands: /^(-v|--version|--test|[^-].+\.(mjs|js|ts))$/,
        blockedFlags: /^(-e|--eval|-p|--print|-r|--require|--import|--input-type)$/i
      }
    ],
    [
      'git',
      {
        binary: 'git',
        allowedSubcommands: /^(status|diff|log|add|commit|rev-parse|branch)$/,
        blockedFlags: /^(--upload-pack|--receive-pack|-c|--exec-path)$/i
      }
    ],
    [
      'cargo',
      {
        binary: 'cargo',
        allowedSubcommands: /^(check|test|build|bench|--version)$/
      }
    ]
  ]);

  public static async execute(
    binary: string,
    args: string[],
    cwd: string = process.cwd()
  ) {
    const spec = this.ALLOWED_BINARIES.get(binary);
    if (!spec) {
      throw new Error(`SECURITY ALERT: Binary '${binary}' is not on the execution allowlist.`);
    }

    if (spec.allowedSubcommands) {
      if (args.length === 0) {
        throw new Error(`SECURITY ALERT: Missing required subcommand/argument for binary '${binary}'.`);
      }
      const primaryArg = args[0];
      if (!spec.allowedSubcommands.test(primaryArg)) {
        throw new Error(
          `SECURITY ALERT: Subcommand '${primaryArg}' is rejected for binary '${binary}'.`
        );
      }
    }

    const crawlingRegex = /^(-R|--recursive|\/s)$/i;
    for (const arg of args) {
      if (typeof arg !== 'string') {
        throw new Error('SECURITY ALERT: All arguments must be strings.');
      }
      if (crawlingRegex.test(arg)) {
        throw new Error(`RULE 8 VIOLATION: Recursive discovery argument '${arg}' is prohibited.`);
      }
      if (/[\;&\|`\$\<\>\r\n\0]/.test(arg)) {
        throw new Error(`SECURITY ALERT: Shell metacharacter or control character detected in argument: '${arg}'`);
      }
      if (spec.blockedFlags && spec.blockedFlags.test(arg.split('=')[0])) {
        throw new Error(`SECURITY ALERT: Blocked flag '${arg}' rejected for binary '${binary}'.`);
      }
    }

    return await safeExec(binary, args, { cwd });
  }

  public static isBinaryAllowed(binary: string): boolean {
    return this.ALLOWED_BINARIES.has(binary);
  }
}
