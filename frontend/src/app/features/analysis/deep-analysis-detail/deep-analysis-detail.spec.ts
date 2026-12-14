import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';
import { DeepAnalysisDetailComponent } from './deep-analysis-detail';
import { DeepAnalysisDetail } from '../../../core/api';

interface DeepAnalysisDetailInternals {
  statusLabel(): string;
  onDownloadPdf(): void;
  onRetry(): void;
}

describe('DeepAnalysisDetailComponent', () => {
  let fixture: ComponentFixture<DeepAnalysisDetailComponent>;
  let component: DeepAnalysisDetailInternals;
  let emitted: string[];

  const detail = (overrides: Partial<DeepAnalysisDetail> = {}): DeepAnalysisDetail => ({
    id: 'da-1',
    repo_id: 'repo-1',
    query: 'Why?',
    status: 'completed',
    created_at: '2026-01-01T00:00:00Z',
    finished_at: null,
    content: '# Report',
    error: null,
    ...overrides,
  });

  function show(analysis: DeepAnalysisDetail | null): HTMLElement {
    fixture.componentRef.setInput('analysis', analysis);
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideTranslateService({})] });
    fixture = TestBed.createComponent(DeepAnalysisDetailComponent);
    component = fixture.componentInstance as unknown as DeepAnalysisDetailInternals;
    emitted = [];
    fixture.componentInstance.downloadPdf.subscribe((id) => emitted.push(`pdf:${id}`));
    fixture.componentInstance.retry.subscribe((id) => emitted.push(`retry:${id}`));
  });

  it('has nothing to say or emit before an analysis is loaded', () => {
    show(null);

    component.onDownloadPdf();
    component.onRetry();

    expect(component.statusLabel()).toBe('');
    expect(emitted).toEqual([]);
  });

  it('renders the report of a completed analysis', () => {
    const el = show(detail());

    expect(component.statusLabel()).toBe('analysis.deepAnalysisStatusCompleted');
    expect(el.querySelector('h1')?.textContent).toBe('Report');
  });

  it('labels an unknown status by its raw value', () => {
    show(detail({ status: 'queued' as DeepAnalysisDetail['status'] }));

    expect(component.statusLabel()).toBe('queued');
  });

  it('asks for the PDF or a retry of the shown analysis', () => {
    show(detail({ status: 'failed', content: null, error: 'Timed out' }));

    component.onDownloadPdf();
    component.onRetry();

    expect(emitted).toEqual(['pdf:da-1', 'retry:da-1']);
  });
});
