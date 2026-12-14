import { TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';
import { FileTree } from './file-tree';
import { FileTreeNode, buildFileTree } from './file-tree.model';

interface FileTreeInternals {
  filteredTree(): FileTreeNode[];
  effectiveExpandedIds(): Set<string>;
  onSearchInput(value: string): void;
  toggleFolder(node: FileTreeNode): void;
  selectFile(node: FileTreeNode): void;
  onKeydown(event: KeyboardEvent, node: FileTreeNode): void;
}

describe('FileTree', () => {
  const tree = buildFileTree([
    { file_id: 'f1', path: 'src/Billing.java' },
    { file_id: 'f2', path: 'test/LedgerTest.java' },
  ]);
  const [src] = tree;
  const billing = src.children![0];

  let component: FileTreeInternals;
  let selected: string[];

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideTranslateService({})] });
    const fixture = TestBed.createComponent(FileTree);
    fixture.componentRef.setInput('tree', tree);
    selected = [];
    fixture.componentInstance.fileSelected.subscribe((id) => selected.push(id));
    fixture.detectChanges();
    component = fixture.componentInstance as unknown as FileTreeInternals;
  });

  it('shows the whole tree, folded, until something is searched', () => {
    expect(component.filteredTree()).toBe(tree);
    expect(component.effectiveExpandedIds().size).toBe(0);
  });

  it('keeps only matching files and opens the folders holding them', () => {
    component.onSearchInput(' BILL ');

    expect(component.filteredTree().map((n) => n.name)).toEqual(['src']);
    expect([...component.effectiveExpandedIds()]).toEqual([src.id]);
  });

  it('opens and closes a folder', () => {
    component.toggleFolder(src);
    expect(component.effectiveExpandedIds().has(src.id)).toBe(true);

    component.toggleFolder(src);
    expect(component.effectiveExpandedIds().has(src.id)).toBe(false);
  });

  it('selects a file but not a folder', () => {
    component.selectFile(src);
    component.selectFile(billing);

    expect(selected).toEqual(['f1']);
  });

  it('answers Enter and Space, and ignores other keys', () => {
    const key = (k: string) => new KeyboardEvent('keydown', { key: k, cancelable: true });

    component.onKeydown(key('Enter'), src);
    component.onKeydown(key(' '), billing);
    component.onKeydown(key('Tab'), billing);

    expect(component.effectiveExpandedIds().has(src.id)).toBe(true);
    expect(selected).toEqual(['f1']);
  });
});
