import typography from '@tailwindcss/typography';

// Colors are CSS variables defined in src/index.css, once for each theme.
const token = (name) => `var(--${name})`;

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      screens: { md: '801px' },
      colors: {
        page: token('page'),
        side: token('side'),
        card: token('card'),
        field: token('field'),
        quote: token('quote'),
        chip: token('chip'),
        hover: token('hover'),
        line: token('line'),
        edge: token('edge'),
        ink: token('ink'),
        prose: token('prose'),
        nav: token('nav'),
        muted: token('muted'),
        faint: token('faint'),
        brand: token('brand'),
        primary: { DEFAULT: token('primary'), hover: token('primary-hover') },
        accent: { DEFAULT: token('accent'), ink: token('accent-ink') },
        question: token('question'),
        docs: { DEFAULT: token('docs'), ink: token('docs-ink') },
        general: { DEFAULT: token('general'), ink: token('general-ink') },
        danger: { DEFAULT: token('danger'), ink: token('danger-ink') },
        html: { DEFAULT: token('html'), ink: token('html-ink') },
        drop: { DEFAULT: token('drop'), edge: token('drop-edge'), ink: token('drop-ink') },
      },
    },
  },
  plugins: [typography],
};
