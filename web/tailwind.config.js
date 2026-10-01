/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        dark: {
          950: '#06090e',
          900: '#0a0f18',
          850: '#0e1522',
          800: '#141e30',
          750: '#1b273d',
          700: '#23324d',
          600: '#334768',
        },
        starship: {
          gold: '#f59e0b',
          glow: 'rgba(245, 158, 11, 0.45)',
          purple: '#a855f7',
          bg: '#251a38',
        },
        bio: {
          core: '#6366f1',
          tailoring: '#06b6d4',
          transport: '#f59e0b',
          regulator: '#10b981',
          resistance: '#ec4899',
          other: '#64748b',
        },
        // The keyboard focus colour (T143), the one place the ring, the global outline and the SVG ring read.
        // Light surfaces take cyan-700 (5.36:1 on white), dark ones cyan-400 (10.62:1 on dark-900). The class
        // strings spell the same pair (`focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400`, the AGENTS.md
        // example) and frontendGuidelines.test.mjs pins them to this token: change both together.
        focus: {
          DEFAULT: '#0e7490', // cyan-700
          dark: '#22d3ee', // cyan-400
        },
      },
      boxShadow: {
        'starship-glow': '0 0 25px -3px rgba(245, 158, 11, 0.35), 0 0 15px -2px rgba(168, 85, 247, 0.35)',
        'cyan-glow': '0 0 20px -3px rgba(6, 182, 212, 0.3)',
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'Menlo', 'Monaco', 'Courier New', 'monospace'],
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      fontSize: {
        'nav': ['var(--fs-nav, 12px)', { lineHeight: '1.125rem' }],
        'caption': ['var(--fs-caption, 12.33px)', { lineHeight: '1.1rem' }],
        '2xs': ['var(--fs-caption, 12.33px)', { lineHeight: '1.1rem' }],
        '3xs': ['var(--fs-caption, 12.33px)', { lineHeight: '1.1rem' }],
        'xs': ['var(--fs-xs, 13.33px)', { lineHeight: '1.25rem' }],
        'sm': ['var(--fs-sm, 15.33px)', { lineHeight: '1.35rem' }],
        'base': ['var(--fs-base, 17.33px)', { lineHeight: '1.6rem' }],
        'lg': ['var(--fs-lg, 19.33px)', { lineHeight: '1.85rem' }],
        'xl': ['var(--fs-xl, 21.33px)', { lineHeight: '1.85rem' }],
        '2xl': ['var(--fs-2xl, 25.33px)', { lineHeight: '2.1rem' }],
        '3xl': ['var(--fs-3xl, 31.33px)', { lineHeight: '2.35rem' }],
      },
    },
  },
  plugins: [],
}
