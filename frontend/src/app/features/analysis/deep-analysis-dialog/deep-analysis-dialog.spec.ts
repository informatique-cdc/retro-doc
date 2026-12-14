import { TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';
import { Subject, throwError } from 'rxjs';
import { DeepAnalysisDialog } from './deep-analysis-dialog';
import { DeepAnalysis, DeepAnalysisService } from '../../../core/api';

interface DeepAnalysisDialogInternals {
  loading(): boolean;
  serverError(): string | null;
  onQueryInput(event: Event): void;
  onSubmit(): void;
}

describe('DeepAnalysisDialog', () => {
  let component: DeepAnalysisDialogInternals;
  let response: Subject<DeepAnalysis>;
  let createAnalysis: ReturnType<typeof vi.fn>;
  let started: string[];

  const typed = (value: string) => ({ target: { value } }) as unknown as Event;

  beforeEach(() => {
    response = new Subject<DeepAnalysis>();
    createAnalysis = vi.fn(() => response);
    started = [];

    TestBed.configureTestingModule({
      providers: [
        provideTranslateService({}),
        { provide: DeepAnalysisService, useValue: { createAnalysis } },
      ],
    });
    const fixture = TestBed.createComponent(DeepAnalysisDialog);
    fixture.componentRef.setInput('repoId', 'repo-1');
    fixture.componentInstance.started.subscribe((id) => started.push(id));
    fixture.detectChanges();
    component = fixture.componentInstance as unknown as DeepAnalysisDialogInternals;
  });

  it('sends nothing without a question', () => {
    component.onQueryInput(typed('   '));
    component.onSubmit();

    expect(createAnalysis).not.toHaveBeenCalled();
  });

  it('starts an analysis of the trimmed question, once', () => {
    component.onQueryInput(typed(' Where is billing done? '));
    component.onSubmit();
    component.onSubmit();

    expect(createAnalysis).toHaveBeenCalledTimes(1);
    expect(createAnalysis).toHaveBeenCalledWith('repo-1', 'Where is billing done?');
    expect(component.loading()).toBe(true);

    response.next({ id: 'da-1' } as DeepAnalysis);
    response.complete();

    expect(started).toEqual(['da-1']);
    expect(component.loading()).toBe(false);
  });

  it('stays open with an error when the analysis cannot start', () => {
    createAnalysis.mockReturnValue(throwError(() => new Error('offline')));
    component.onQueryInput(typed('Why?'));

    component.onSubmit();

    expect(component.serverError()).toBe('analysis.deepAnalysisError');
    expect(started).toEqual([]);
  });
});
