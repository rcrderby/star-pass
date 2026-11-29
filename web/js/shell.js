/* The bar across the top of every screen.
 *
 * Has the name, the current screen, the theme buttons, and the Settings
 * button. Redraws the theme buttons when the theme changes.
 */

import { el, icon, plainClick } from './dom.js';
import { AUTO, DAY, NIGHT } from './theme.js';

/* Each theme button's value, icon, text, and screen reader label. */
const THEME_BUTTONS = [
  { choice: AUTO, glyph: 'circle-half-tilt', word: 'Auto', label: 'Match the system theme' },
  { choice: DAY, glyph: 'sun', word: '', label: 'Day' },
  { choice: NIGHT, glyph: 'moon', word: '', label: 'Night' }
];

/** Return the theme control.
 *
 * `aria-pressed` shows the selected theme, for both the styles and
 * screen readers.
 *
 * @param {Appearance} appearance The page's theme setting.
 * @returns {HTMLElement} The segmented control.
 */
function themeControl(appearance) {
  return el(
    'div',
    { class: 'seg', role: 'group', 'aria-label': 'Theme' },
    THEME_BUTTONS.map(({ choice, glyph, word, label }) => el(
      'button',
      {
        type: 'button',
        class: 'seg-opt',
        'aria-pressed': String(appearance.choice === choice),
        'aria-label': word ? null : label,
        title: label,
        onclick: () => appearance.choose(choice)
      },
      icon(glyph),
      word || null
    ))
  );
}

/** Return the top bar, and update its theme buttons when the theme
 * changes.
 *
 * @param {Appearance} appearance The page's theme setting.
 * @param {Object} handlers Where the bar leads.
 * @param {Function} handlers.onSettings What opening Settings does.
 * @param {string} handlers.homePath The address of the runs list, so
 *     that the name is a link.
 * @param {Function} handlers.onHome What going home does in the page.
 * @returns {HTMLElement} The bar.
 */
export function shell(appearance, { onSettings, homePath, onHome }) {
  const bar = el(
    'header',
    { class: 'nav' },
    el(
      'a',
      {
        class: 'nav-brand',
        href: homePath,
        title: 'The runs list',
        onclick: (event) => {
          if (!plainClick(event)) {
            return;
          }

          event.preventDefault();
          onHome();
        }
      },
      icon('asterisk'),
      'Star Pass',
      el('span', { class: 'nav-brand-where muted', text: '/ Create Shifts' })
    ),
    themeControl(appearance),
    el(
      'button',
      {
        type: 'button',
        class: 'btn btn-secondary btn-icon',
        'aria-label': 'Settings',
        title: 'Settings',
        onclick: onSettings
      },
      icon('gear')
    )
  );

  /* Auto can change the theme without a click. */
  appearance.onChange(() => {
    bar.replaceChild(themeControl(appearance), bar.children[1]);
  });

  return bar;
}
