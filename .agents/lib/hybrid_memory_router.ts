import type { IRuVectorClient, SearchHit } from './ruvector_client.ts';
import { performance } from 'perf_hooks';

export interface MemoryEntity {
  name: string;
  entityType: string;
  observations: string[];
}

export interface IMcpMemoryAdapter {
  searchNodes(query: string): Promise<MemoryEntity[]>;
  openNodes(names: string[]): Promise<MemoryEntity[]>;
}

export interface HybridContextResult {
  query: string;
  hardConstraints: string[];
  semanticAssociates: SearchHit[];
  fusedScoreMap: Record<string, number>;
  synthesizedContextPrompt: string;
  latencyMs: number;
}

export class HybridMemoryRouter {
  private mcpAdapter: IMcpMemoryAdapter;
  private ruVectorClient: IRuVectorClient;
  private rrfConstant: number;

  constructor(
    mcpAdapter: IMcpMemoryAdapter,
    ruVectorClient: IRuVectorClient,
    rrfConstant: number = 60
  ) {
    this.mcpAdapter = mcpAdapter;
    this.ruVectorClient = ruVectorClient;
    this.rrfConstant = rrfConstant;
  }

  public async retrieveHybridContext(
    query: string,
    queryVector: number[],
    topK: number = 5
  ): Promise<HybridContextResult> {
    const t0 = performance.now();

    const [entities, vectorHits] = await Promise.all([
      this.mcpAdapter.searchNodes(query),
      this.ruVectorClient.search(queryVector, topK)
    ]);

    const hardConstraints: string[] = [];
    const scoreAccumulator = new Map<string, number>();

    const entityCount = entities.length;
    for (let i = 0; i < entityCount; i++) {
      const entity = entities[i];
      const rank = i + 1;
      const rrf = 1 / (this.rrfConstant + rank);
      scoreAccumulator.set(entity.name, (scoreAccumulator.get(entity.name) ?? 0) + rrf * 1.5);

      const obsCount = entity.observations.length;
      for (let j = 0; j < obsCount; j++) {
        hardConstraints.push(`[RULE:${entity.entityType.toUpperCase()}] ${entity.name}: ${entity.observations[j]}`);
      }
    }

    const vectorCount = vectorHits.length;
    for (let i = 0; i < vectorCount; i++) {
      const hit = vectorHits[i];
      const rank = i + 1;
      const rrf = 1 / (this.rrfConstant + rank);
      scoreAccumulator.set(hit.id, (scoreAccumulator.get(hit.id) ?? 0) + rrf);
    }

    // Sort associative hits by descending fused RRF score (tie-break on cosine score)
    const rankedAssociates = [...vectorHits].sort((a, b) => {
      const scoreDiff = (scoreAccumulator.get(b.id) ?? 0) - (scoreAccumulator.get(a.id) ?? 0);
      return scoreDiff !== 0 ? scoreDiff : b.score - a.score;
    });

    const fusedEntriesSorted = Array.from(scoreAccumulator.entries()).sort((a, b) => b[1] - a[1]);
    const fusedScoreMap: Record<string, number> = Object.create(null);
    for (const [k, v] of fusedEntriesSorted) {
      if (k !== '__proto__' && k !== 'constructor' && k !== 'prototype') {
        fusedScoreMap[k] = v;
      }
    }

    const promptSections: string[] = [];

    if (hardConstraints.length > 0) {
      promptSections.push('### DETERMINISTIC ARCHITECTURAL CONSTRAINTS (MCP GRAPH):');
      promptSections.push(...hardConstraints);
    }

    if (rankedAssociates.length > 0) {
      promptSections.push('\n### ASSOCIATIVE CODE PATTERNS (RUVECTOR):');
      rankedAssociates.forEach((hit, idx) => {
        const score = hit.score.toFixed(4);
        const rrfScore = (scoreAccumulator.get(hit.id) ?? 0).toFixed(4);
        const metaStr = hit.metadata ? JSON.stringify(hit.metadata) : '';
        promptSections.push(`- Match #${idx + 1} [RRF: ${rrfScore} | Cosine: ${score}] ID: ${hit.id} ${metaStr}`);
      });
    }

    const latencyMs = Number((performance.now() - t0).toFixed(3));

    return {
      query,
      hardConstraints,
      semanticAssociates: rankedAssociates,
      fusedScoreMap,
      synthesizedContextPrompt: promptSections.join('\n'),
      latencyMs
    };
  }
}
