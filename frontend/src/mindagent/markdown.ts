import type { ObjectDirective } from 'vue'

import DOMPurify from 'dompurify'
import renderMathInElement from 'katex/contrib/auto-render'
import MarkdownIt from 'markdown-it'

const markdown = new MarkdownIt({ html: false, breaks: true }).disable('image')

function render(element: HTMLElement, text: string) {
  const fragment = DOMPurify.sanitize(markdown.render(text), {
    RETURN_DOM_FRAGMENT: true,
    ALLOWED_TAGS: [
      'p',
      'br',
      'strong',
      'em',
      's',
      'hr',
      'a',
      'code',
      'pre',
      'blockquote',
      'ol',
      'ul',
      'li',
      'h1',
      'h2',
      'h3',
      'h4',
      'h5',
      'h6',
      'table',
      'thead',
      'tbody',
      'tr',
      'th',
      'td',
    ],
    ALLOWED_ATTR: ['href', 'title', 'start'],
    ALLOWED_URI_REGEXP: /^https?:\/\//i,
  })
  if (!fragment) {
    element.textContent = text
    return
  }
  for (const link of fragment.querySelectorAll<HTMLAnchorElement>('a[href]')) {
    link.target = '_blank'
    link.rel = 'noopener noreferrer'
  }
  element.replaceChildren(fragment)
  if (text.includes('$')) {
    renderMathInElement(element, {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '$', right: '$', display: false },
      ],
      trust: false,
      throwOnError: false,
      maxExpand: 500,
      maxSize: 10,
    })
  }
}

export const vMarkdown: ObjectDirective<HTMLElement, string> = {
  mounted(element, { value }) {
    render(element, value)
  },
  updated(element, { value, oldValue }) {
    if (value !== oldValue) render(element, value)
  },
}
