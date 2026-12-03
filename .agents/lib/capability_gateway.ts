import * as crypto from 'crypto';
import * as fs from 'fs/promises';
import * as path from 'path';

export type CapabilityAction = 'READ' | 'WRITE' | 'EXECUTE';

export interface CapabilityToken {
  tokenId: string;
  fileId: string;
  allowedActions: CapabilityAction[];
  expiresAt: number;
  signature: string;
}

export class HardenedCapabilityGateway {
  private canonicalWorkspaceRoot: string;
  private readonly secretKey: Buffer;

  constructor(workspaceRoot: string, secretKeyHex?: string) {
    this.canonicalWorkspaceRoot = path.resolve(workspaceRoot);
    if (secretKeyHex) {
      if (!/^[0-9a-fA-F]{64,}$/.test(secretKeyHex) || secretKeyHex.length % 2 !== 0) {
        throw new Error('CAPABILITY ERROR: secretKeyHex must be a valid even-length hex string of at least 64 chars (32 bytes)');
      }
      this.secretKey = Buffer.from(secretKeyHex, 'hex');
    } else {
      this.secretKey = crypto.randomBytes(32);
    }
  }

  private assertRelativeFileId(fileId: string): string {
    if (!fileId || typeof fileId !== 'string') {
      throw new Error('CAPABILITY ERROR: fileId must be a valid non-empty string');
    }
    if (fileId.includes('\0')) {
      throw new Error(`SECURITY ALERT: Null-byte attempted in fileId`);
    }
    // Reject absolute paths, Windows drive letters (C:...), UNC paths (\\...), and traversal segments
    if (
      path.isAbsolute(fileId) ||
      /^[a-zA-Z]:/.test(fileId) ||
      fileId.startsWith('\\\\') ||
      fileId.startsWith('//')
    ) {
      throw new Error(`SECURITY ALERT: Absolute or drive-qualified path rejected: ${fileId}`);
    }
    const cleanPath = path.normalize(fileId).replace(/^[\\\/]+/, '');
    if (
      !cleanPath ||
      cleanPath === '.' ||
      /^[a-zA-Z]:/.test(cleanPath) ||
      path.isAbsolute(cleanPath)
    ) {
      throw new Error(`SECURITY ALERT: Invalid normalized fileId: ${fileId}`);
    }
    const segments = cleanPath.split(/[\\\/]+/);
    if (segments.includes('..')) {
      throw new Error(`SECURITY ALERT: Path traversal attempted: ${fileId}`);
    }
    return cleanPath;
  }

  private isWithinRoot(candidatePath: string, rootPath: string): boolean {
    const normCandidate = process.platform === 'win32' ? candidatePath.toLowerCase() : candidatePath;
    const normRoot = process.platform === 'win32' ? rootPath.toLowerCase() : rootPath;
    const rel = path.relative(normRoot, normCandidate);
    return rel === '' || (!rel.startsWith('..' + path.sep) && rel !== '..' && !path.isAbsolute(rel));
  }

  public async initialize(): Promise<void> {
    try {
      this.canonicalWorkspaceRoot = await fs.realpath(this.canonicalWorkspaceRoot);
    } catch {
      await fs.mkdir(this.canonicalWorkspaceRoot, { recursive: true });
      this.canonicalWorkspaceRoot = await fs.realpath(this.canonicalWorkspaceRoot);
    }
  }

  public issueCapability(
    fileId: string,
    actions: CapabilityAction[],
    ttlMs: number = 300000
  ): CapabilityToken {
    const cleanPath = this.assertRelativeFileId(fileId);
    if (!Array.isArray(actions) || actions.length === 0) {
      throw new Error('CAPABILITY ERROR: actions must be a non-empty array');
    }
    if (typeof ttlMs !== 'number' || !Number.isFinite(ttlMs) || ttlMs <= 0) {
      throw new Error('CAPABILITY ERROR: ttlMs must be a positive finite number');
    }

    const expiresAt = Date.now() + ttlMs;
    const tokenId = `cap_${crypto.randomBytes(8).toString('hex')}`;
    const sortedActions = [...actions].sort();

    const payload = `${tokenId}:${cleanPath}:${sortedActions.join(',')}:${expiresAt}`;
    const signature = crypto
      .createHmac('sha256', this.secretKey)
      .update(payload)
      .digest('hex');

    return {
      tokenId,
      fileId: cleanPath,
      allowedActions: sortedActions,
      expiresAt,
      signature
    };
  }

  public async readFileWithCapability(token: CapabilityToken): Promise<string> {
    this.validateToken(token, 'READ');
    const physicalPath = await this.getValidatedPhysicalPath(token.fileId);
    return await fs.readFile(physicalPath, 'utf-8');
  }

  public async writeFileWithCapability(token: CapabilityToken, content: string): Promise<void> {
    this.validateToken(token, 'WRITE');
    const physicalPath = await this.getValidatedPhysicalPath(token.fileId);
    const parentDir = path.dirname(physicalPath);
    await fs.mkdir(parentDir, { recursive: true });
    await fs.writeFile(physicalPath, content, 'utf-8');
  }

  public validateToken(token: CapabilityToken, requestedAction: CapabilityAction): void {
    if (!token || !token.tokenId || !token.fileId || !token.signature || !Array.isArray(token.allowedActions)) {
      throw new Error('CAPABILITY ERROR: Malformed or missing capability token');
    }

    if (typeof token.expiresAt !== 'number' || !Number.isFinite(token.expiresAt) || Date.now() > token.expiresAt) {
      throw new Error(`CAPABILITY ERROR: Token ${token.tokenId} has expired.`);
    }

    if (!token.allowedActions.includes(requestedAction)) {
      throw new Error(
        `CAPABILITY ERROR: Action '${requestedAction}' not authorized for token ${token.tokenId}. Authorized: [${token.allowedActions.join(', ')}]`
      );
    }

    if (!/^[0-9a-fA-F]{64}$/.test(token.signature)) {
      throw new Error(`CAPABILITY ERROR: Cryptographic signature format invalid on token ${token.tokenId}.`);
    }

    const sortedActions = [...token.allowedActions].sort();
    const payload = `${token.tokenId}:${token.fileId}:${sortedActions.join(',')}:${token.expiresAt}`;
    const expectedSig = crypto
      .createHmac('sha256', this.secretKey)
      .update(payload)
      .digest('hex');

    const sigBuf = Buffer.from(token.signature, 'hex');
    const expectedBuf = Buffer.from(expectedSig, 'hex');
    if (sigBuf.length !== expectedBuf.length || !crypto.timingSafeEqual(sigBuf, expectedBuf)) {
      throw new Error(`CAPABILITY ERROR: Cryptographic signature mismatch on token ${token.tokenId}.`);
    }
  }

  public async getValidatedPhysicalPath(fileId: string): Promise<string> {
    const cleanFileId = this.assertRelativeFileId(fileId);
    const rawPath = path.resolve(this.canonicalWorkspaceRoot, cleanFileId);

    if (!this.isWithinRoot(rawPath, this.canonicalWorkspaceRoot)) {
      throw new Error(`SECURITY ALERT: Resolved path escapes workspace root: ${fileId}`);
    }

    let realTarget: string;
    try {
      realTarget = await fs.realpath(rawPath);
    } catch (err: any) {
      if (err.code === 'ENOENT') {
        let checkDir = path.dirname(rawPath);
        while (this.isWithinRoot(checkDir, this.canonicalWorkspaceRoot)) {
          try {
            const parentReal = await fs.realpath(checkDir);
            if (!this.isWithinRoot(parentReal, this.canonicalWorkspaceRoot)) {
              throw new Error(`SECURITY ALERT: Directory breakout attempted: ${fileId}`);
            }
            break;
          } catch (e: any) {
            if (e.code === 'ENOENT') {
              const parent = path.dirname(checkDir);
              if (parent === checkDir) {
                break;
              }
              checkDir = parent;
            } else {
              throw e;
            }
          }
        }
        return rawPath;
      }
      throw err;
    }

    if (!this.isWithinRoot(realTarget, this.canonicalWorkspaceRoot)) {
      throw new Error(`SECURITY ALERT: Symlink breakout attempted to external path: ${realTarget}`);
    }

    return realTarget;
  }
}
