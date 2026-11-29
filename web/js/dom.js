/* Creates elements and icons.
 *
 * These functions replace elements, and do not compare them with the
 * previous ones.
 *
 * Set text with `textContent`. Never use `innerHTML`, because text from
 * Google Calendar and Amplify can include HTML.
 */

/* The icon file, which has a symbol for each icon. */
const SPRITE = '/assets/icons.svg';

const SVG_NAMESPACE = 'http://www.w3.org/2000/svg';
const XLINK_NAMESPACE = 'http://www.w3.org/1999/xlink';

/* Options with special handling in 'el'. */
const CLASS = 'class';
const TEXT = 'text';
const DATASET = 'dataset';

/** Return an element, built.
 *
 * @param {string} tag Element to make.
 * @param {Object} [properties] The element's properties. `class` and
 *     `text` set the class and text. `dataset` sets data attributes.
 *     Names that start with `aria-` set attributes. Other names, such
 *     as `onclick`, set properties.
 * @param {...(Node|string|null|undefined|Array)} children The element's
 *     children. Strings become text. Null and undefined are ignored.
 * @returns {HTMLElement} The element.
 */
export function el(tag, properties = {}, ...children) {
  const element = document.createElement(tag);

  for (const [name, value] of Object.entries(properties)) {
    if (value === null || value === undefined) {
      continue;
    }

    if (name === CLASS) {
      element.className = value;
    } else if (name === TEXT) {
      element.textContent = value;
    } else if (name === DATASET) {
      Object.assign(element.dataset, value);
    } else if (name.startsWith('aria-') || name === 'role') {
      element.setAttribute(name, value);
    } else {
      element[name] = value;
    }
  }

  append(element, children);

  return element;
}

/** Put children into an element, flattening arrays and skipping gaps.
 *
 * @param {Node} parent What to fill.
 * @param {Array} children What to put in it.
 * @returns {Node} The parent.
 */
export function append(parent, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) {
      continue;
    }

    parent.append(child);
  }

  return parent;
}

/** Return whether the page handles a click on a link.
 *
 * The page handles only plain clicks. The browser handles others, such
 * as those that open a new tab.
 *
 * @param {MouseEvent} event The click.
 * @returns {boolean} Whether the page handles the click.
 */
export function plainClick(event) {
  return !(
    event.metaKey
    || event.ctrlKey
    || event.shiftKey
    || event.altKey
    || event.button !== 0
  );
}

/** Return one icon from the sprite.
 *
 * Screen readers ignore an icon with no label. Add a label if a control
 * has an icon and no text.
 *
 * @param {string} name The name of a regular Phosphor icon.
 * @param {string} [label] The text for screen readers, if the icon has
 *     no text beside it.
 * @returns {SVGElement} The icon.
 */
export function icon(name, label = null) {
  const svg = document.createElementNS(SVG_NAMESPACE, 'svg');
  const use = document.createElementNS(SVG_NAMESPACE, 'use');

  svg.setAttribute('class', 'icon');
  svg.setAttribute('viewBox', '0 0 256 256');

  /* Older versions of Safari need the namespaced attribute. */
  use.setAttribute('href', `${SPRITE}#${name}`);
  use.setAttributeNS(XLINK_NAMESPACE, 'xlink:href', `${SPRITE}#${name}`);
  svg.append(use);

  if (label === null) {
    svg.setAttribute('aria-hidden', 'true');
  } else {
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', label);
  }

  return svg;
}

/** Return a select element with an arrow icon.
 *
 * 'select.input' uses 'appearance: none', which removes the browser's
 * arrow.
 *
 * The arrow ignores clicks, so that they open the select element.
 *
 * @param {HTMLElement} select The select to dress.
 * @returns {HTMLElement} It, wrapped with its caret.
 */
export function chooser(select) {
  return el('span', { class: 'chooser' }, select, icon('caret-down'));
}

/** Replace an element's children.
 *
 * Create the new children before this removes the old ones, so that an
 * error does not leave an empty element.
 *
 * @param {Node} parent Region to redraw.
 * @param {...(Node|string|null|undefined|Array)} children The new
 *     children.
 * @returns {Node} The parent.
 */
export function fill(parent, ...children) {
  const built = document.createDocumentFragment();

  append(built, children);
  parent.replaceChildren(built);

  return parent;
}
