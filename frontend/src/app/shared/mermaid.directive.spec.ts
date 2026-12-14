import { Component, signal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import mermaid from 'mermaid';
import { MermaidDirective } from './mermaid.directive';

@Component({
  imports: [MermaidDirective],
  template: `<div [innerHTML]="html()" [appMermaid]="html()"></div>`,
})
class Host {
  readonly html = signal('');
}

describe('MermaidDirective', () => {
  let fixture: ComponentFixture<Host>;
  let render: ReturnType<typeof vi.spyOn>;

  /** Render `html` and let the directive's async rendering settle. */
  async function show(html: string): Promise<HTMLElement> {
    fixture.componentInstance.html.set(html);
    fixture.detectChanges();
    await new Promise((resolve) => setTimeout(resolve));
    return fixture.nativeElement as HTMLElement;
  }

  beforeEach(() => {
    // Real mermaid needs a layout engine jsdom does not have; the directive's
    // own job is what to do with the SVG it gets back.
    vi.spyOn(mermaid, 'initialize').mockImplementation(() => undefined);
    render = vi
      .spyOn(mermaid, 'render')
      .mockResolvedValue({ svg: '<svg id="chart"></svg>' } as Awaited<
        ReturnType<typeof mermaid.render>
      >);
    fixture = TestBed.createComponent(Host);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('replaces a diagram source with its chart and a download button', async () => {
    const el = await show('<div class="mermaid">graph TD; A--&gt;B</div>');

    expect(render).toHaveBeenCalledWith(expect.stringMatching(/^mermaid-\d+$/), 'graph TD; A-->B');
    const wrapper = el.querySelector('.mermaid-wrapper')!;
    expect(wrapper.querySelector('.mermaid #chart')).not.toBeNull();
    expect(wrapper.querySelector('button')?.getAttribute('aria-label')).toBe(
      'Download chart as PNG',
    );
  });

  it('leaves an empty diagram alone', async () => {
    const el = await show('<div class="mermaid">  </div>');

    expect(render).not.toHaveBeenCalled();
    expect(el.querySelector('.mermaid-wrapper')).toBeNull();
  });

  it('marks a diagram that fails to render', async () => {
    render.mockRejectedValue(new Error('Parse error'));

    const el = await show('<div class="mermaid">not a graph</div>');

    expect(el.querySelector('.mermaid')?.classList).toContain('mermaid--error');
  });

  it('renders each diagram once, however often the content is checked', async () => {
    await show('<div class="mermaid">graph TD; A--&gt;B</div>');
    fixture.detectChanges();

    expect(render).toHaveBeenCalledTimes(1);
  });
});
