import { buildFileTree } from './file-tree.model';

describe('buildFileTree', () => {
  it('returns no nodes for an empty repository', () => {
    expect(buildFileTree([])).toEqual([]);
  });

  it('keeps the full path of a lone file', () => {
    expect(buildFileTree([{ file_id: 'f1', path: 'src/Main.java' }])).toEqual([
      {
        id: 'folder-0',
        name: 'src',
        type: 'folder',
        fullPath: 'src',
        children: [
          {
            id: 'file-1',
            name: 'Main.java',
            type: 'file',
            fileId: 'f1',
            fullPath: 'src/Main.java',
          },
        ],
      },
    ]);
  });

  it('strips the shared prefix, merges single-folder chains and lists folders first', () => {
    const tree = buildFileTree([
      { file_id: 'f1', path: 'repo/src/b.ts' },
      { file_id: 'f2', path: 'repo/src/a/deep/x.ts' },
      { file_id: 'f3', path: 'repo/README.md' },
    ]);

    // `repo/` is common to every path; `src/a/deep` holds a single folder at
    // each level until the file.
    expect(tree.map((n) => n.name)).toEqual(['src', 'README.md']);
    const src = tree[0].children!;
    expect(src.map((n) => [n.name, n.fullPath])).toEqual([
      ['a/deep', 'src/a/deep'],
      ['b.ts', 'repo/src/b.ts'],
    ]);
    expect(src[0].children!.map((n) => n.fileId)).toEqual(['f2']);
  });
});
