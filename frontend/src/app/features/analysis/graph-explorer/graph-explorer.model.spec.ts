import {
  GraphElements,
  convertAstToElements,
  convertScopedGraphToElements,
  formatScopeLabel,
  isLegacyGraphData,
  resolveTargetNodeId,
} from './graph-explorer.model';

const ELEMENTS: GraphElements = {
  nodes: [
    { data: { id: '1', label: 'entry' } },
    { data: { id: '7', label: 'run(): void' } },
    { data: { id: 'ast-3', label: 'run(): void' } },
    { data: { id: 'ast-4', label: 'compute(int, int): long' } },
  ],
  edges: [],
};

describe('resolveTargetNodeId', () => {
  it('prefers the backend id a CFG or DFG reference carries', () => {
    // '7' is also a plausible label; the id is the stronger claim.
    expect(resolveTargetNodeId(ELEMENTS, '7')).toBe('7');
  });

  it('falls back to an exact label, as an AST reference has no id to give', () => {
    expect(resolveTargetNodeId(ELEMENTS, 'compute(int, int): long')).toBe('ast-4');
  });

  it('falls back to a label prefix when the return type was left out', () => {
    expect(resolveTargetNodeId(ELEMENTS, 'compute(int, int)')).toBe('ast-4');
  });

  it('returns null when nothing matches, so the graph still opens unfocused', () => {
    expect(resolveTargetNodeId(ELEMENTS, 'missing()')).toBeNull();
    expect(resolveTargetNodeId(ELEMENTS, '  ')).toBeNull();
    expect(resolveTargetNodeId(ELEMENTS, null)).toBeNull();
  });
});

describe('isLegacyGraphData', () => {
  const graphs = (ast: Record<string, unknown> | null, cfgNodes: unknown[] = []) => ({
    repo_id: 'r',
    file_id: 'f',
    ast,
    cfg: [{ scope: null, content: { nodes: cfgNodes, edges: [] } }],
    dfg: [],
  });

  it('flags an AST method that only has the old `return_type`', () => {
    const ast = { classes: [{ methods: [{ name: 'run', return_type: 'void' }] }] };

    expect(isLegacyGraphData(graphs(ast))).toBe(true);
  });

  it('looks inside a wrapped AST document and its interfaces', () => {
    const ast = { content: { interfaces: [{ methods: [{ return_type: 'int' }] }] } };

    expect(isLegacyGraphData(graphs(ast))).toBe(true);
  });

  it('accepts current-format methods', () => {
    const ast = {
      file: 'A.java',
      classes: [
        { methods: [{ return_type: 'void', return_type_fqn: 'void' }] },
        { methods: 'not a list' },
      ],
    };

    expect(isLegacyGraphData(graphs(ast))).toBe(false);
  });

  it('flags a CFG that still uses `condition` nodes', () => {
    expect(isLegacyGraphData(graphs(null, [{ id: 1, type: 'condition' }]))).toBe(true);
    expect(isLegacyGraphData(graphs(null, [{ id: 1, type: 'branch' }]))).toBe(false);
  });
});

describe('formatScopeLabel', () => {
  it('keeps the simple class name and the full signature', () => {
    expect(formatScopeLabel('method:com.x.Foo#run(int):void')).toBe('Foo#run(int):void');
  });

  it('drops only the kind when there is no method part', () => {
    expect(formatScopeLabel('class:com.x.Foo')).toBe('com.x.Foo');
  });

  it('names a missing scope global', () => {
    expect(formatScopeLabel(null)).toBe('(global)');
  });
});

describe('convertAstToElements', () => {
  const labels = (elements: GraphElements) => elements.nodes.map((n) => n.data['label']);

  it('lays out the file, package, imports and every member', () => {
    const elements = convertAstToElements({
      file: 'src/com/x/Foo.java',
      package: 'com.x',
      imports: [{ path: 'java.util.List' }],
      classes: [
        {
          name: 'Foo',
          fields: [{ name: 'items', type_fqn: 'java.util.List' }, { name: 'raw' }],
          methods: [
            {
              signature_simple: 'run(int)',
              return_type_fqn: 'java.lang.String',
              statements: ['return x', { type: 'if', text: 'x > 0', body: [{}] }, 42],
            },
            { name: 'stop' },
          ],
        },
      ],
      interfaces: [{ name: 'Api', methods: [{ name: 'call' }] }],
      enums: [{ name: 'Mode' }, {}],
    });

    expect(labels(elements)).toEqual([
      'Foo.java',
      'com.x',
      'imports (1)',
      'List',
      'Foo',
      'items: List',
      'raw',
      'run(int): String',
      'return x',
      'if: x > 0',
      'statement',
      '42',
      'stop()',
      'Api',
      'call()',
      'Mode',
      'enum',
    ]);
    // Every node but the file hangs off a parent.
    expect(elements.edges).toHaveLength(elements.nodes.length - 1);
  });

  it('unwraps a full AST document', () => {
    expect(labels(convertAstToElements({ content: { classes: [{}] } }))).toEqual(['file', 'class']);
  });

  it('stops descending into statements past the depth cap', () => {
    // Eight levels of nesting; only the first seven are drawn.
    let stmt: Record<string, unknown> = { kind: 'leaf' };
    for (let i = 0; i < 7; i++) stmt = { kind: `level${i}`, statements: [stmt] };

    const elements = convertAstToElements({
      file: 'A.java',
      classes: [{ methods: [{ statements: [stmt] }] }],
    });

    // file + class + method + 7 statements
    expect(elements.nodes).toHaveLength(10);
  });
});

describe('convertScopedGraphToElements', () => {
  it('labels CFG and DFG nodes and drops edges to unknown nodes', () => {
    const elements = convertScopedGraphToElements({
      nodes: [
        { id: 1, label: 'entry', type: 'entry' },
        { id: 2, variable: 'x', operation: 'def' },
        { id: 3, name: 'exit' },
        { id: 4 },
      ],
      edges: [
        { from: 1, to: 2, label: 'true' },
        { source: 2, target: 3, type: 'flow' },
        { from: 3, to: 99 },
      ],
    });

    expect(elements.nodes.map((n) => n.data)).toEqual([
      { id: '1', label: 'entry', nodeType: 'entry' },
      { id: '2', label: 'def x', nodeType: '' },
      { id: '3', label: 'exit', nodeType: '' },
      { id: '4', label: '4', nodeType: '' },
    ]);
    expect(elements.edges.map((e) => e.data)).toEqual([
      { id: 'e-1-2-0', source: '1', target: '2', label: 'true' },
      { id: 'e-2-3-1', source: '2', target: '3', label: 'flow' },
    ]);
  });

  it('returns an empty graph for empty content', () => {
    expect(convertScopedGraphToElements({})).toEqual({ nodes: [], edges: [] });
  });
});
