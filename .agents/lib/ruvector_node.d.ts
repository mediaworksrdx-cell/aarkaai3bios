declare module '@ruvector/node' {
  export class VectorDB {
    constructor(options: {
      dimensions: number;
      storagePath?: string;
      hnsw?: { m: number; efConstruction: number };
    });
    insert(id: string, vector: number[], metadata?: Record<string, any>): Promise<boolean>;
    search(queryVector: number[], k: number): Promise<Array<{ id: string; score: number; metadata?: Record<string, any> }>>;
    size?: () => number;
  }
}
