import { TestBed } from '@angular/core/testing';
import { UiButton } from './button';

describe('UiButton', () => {
  function render(inputs: Record<string, unknown>): HTMLElement {
    const fixture = TestBed.createComponent(UiButton);
    for (const [name, value] of Object.entries(inputs)) {
      fixture.componentRef.setInput(name, value);
    }
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  it('renders a button of the requested type', () => {
    const button = render({ type: 'submit' }).querySelector('button')!;

    expect(button.type).toBe('submit');
    expect(button.disabled).toBe(false);
  });

  it('renders a link when given an address', () => {
    const el = render({ href: '/docs', variant: 'link', theme: 'dark' });

    expect(el.querySelector('a')?.getAttribute('href')).toBe('/docs');
    expect(el.querySelector('a')?.className).toContain('group');
  });

  it('falls back to a disabled button rather than a dead link', () => {
    const el = render({ href: '/docs', disabled: true });

    expect(el.querySelector('a')).toBeNull();
    expect(el.querySelector('button')?.disabled).toBe(true);
    expect(el.querySelector('button')?.className).toContain('opacity-50');
  });

  it('swallows clicks and shows a spinner while loading', () => {
    const el = render({ loading: true, iconOnly: true });
    const button = el.querySelector('button')!;
    const click = new MouseEvent('click', { cancelable: true, bubbles: true });

    button.dispatchEvent(click);

    expect(click.defaultPrevented).toBe(true);
    expect(button.getAttribute('aria-busy')).toBe('true');
    expect(el.querySelector('.ui-button-spinner')).not.toBeNull();
  });

  it('lets a click through when idle', () => {
    const button = render({ variant: 'icon' }).querySelector('button')!;
    const click = new MouseEvent('click', { cancelable: true });

    button.dispatchEvent(click);

    expect(click.defaultPrevented).toBe(false);
  });
});
