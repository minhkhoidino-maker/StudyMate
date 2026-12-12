export type Theme = 'light' | 'dark' | 'system'

/** Apply the user's theme (SET-03) by setting data-theme on <html>; tokens.css does the rest. */
export function applyTheme(theme: Theme): void {
  const dark =
    theme === 'dark' ||
    (theme === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  // The browser bar matches the page background (--sm-canvas in tokens.css).
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute(
      'content',
      getComputedStyle(document.documentElement).getPropertyValue('--sm-canvas').trim(),
    )
}
