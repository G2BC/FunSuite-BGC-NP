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
        // The dashboards' parts (T800, `docs/redesign/proposal.md` section 6.8 and 6.14). The tokens are read through the CSS variables of the `dashboard parts` block of
        // `index.css` (`theme('colors.section.gene-prediction.DEFAULT')`), the way `--focus-ring` reads `focus`, and by `frontendGuidelines.test.mjs`, which computes every pair.
        // Each entry is a light tone (DEFAULT) and its pair on a dark surface (`dark`).
        //   section: the seven sections' colours. DEFAULT is the fill of the number badge, white text on it holds 4.5:1; `dark` is the same hue as a bar, a figure and a chip border on a
        //   dark card (7:1 or more on dark-900). A bar of the light theme is DEFAULT too: 4.8:1 or more on white.
        //   level: the evidence-level scale E1 to E5, the strongest the most contrasting with its card in each theme (darkest on a light page, lightest on a dark one). The two palest tones
        //   do not hold 3:1 on their own: every filled part draws the `chart.edge` outline.
        //   chart: the outline of a filled part (3:1 or more on a card in both themes), the default bar, the ink and the paper of a text on a heat cell, the neutral ramp and the five heat steps.
        //   mark: the six colours of the compounds and the two colours of the kinds of compound (curated, predicted).
        section: {
          'gene-prediction': { DEFAULT: '#7c3aed', dark: '#a78bfa' }, // violet-600 / violet-400
          'gene-annotation': { DEFAULT: '#0e7490', dark: '#22d3ee' }, // cyan-700 / cyan-400
          'bgc-prediction': { DEFAULT: '#4338ca', dark: '#818cf8' }, // indigo-700 / indigo-400
          'bgc-annotation': { DEFAULT: '#047857', dark: '#34d399' }, // emerald-700 / emerald-400
          'chemical-structures': { DEFAULT: '#b45309', dark: '#fbbf24' }, // amber-700 / amber-400
          'chemical-classification': { DEFAULT: '#be185d', dark: '#f472b6' }, // pink-700 / pink-400
          bioactivities: { DEFAULT: '#1d4ed8', dark: '#60a5fa' }, // blue-700 / blue-400
        },
        level: {
          e1: { DEFAULT: '#134e4a', dark: '#ccfbf1' }, // teal-900 / teal-100
          e2: { DEFAULT: '#0f766e', dark: '#5eead4' }, // teal-700 / teal-300
          e3: { DEFAULT: '#2dd4bf', dark: '#14b8a6' }, // teal-400 / teal-500
          e4: { DEFAULT: '#99f6e4', dark: '#0f766e' }, // teal-200 / teal-700
          e5: { DEFAULT: '#e2e8f0', dark: '#64748b' }, // slate-200 / slate-500
        },
        chart: {
          edge: { DEFAULT: '#64748b', dark: '#94a3b8' }, // slate-500 4.76:1 on white / slate-400 7.48:1 on dark-900
          bar: { DEFAULT: '#475569', dark: '#94a3b8' }, // slate-600 / slate-400: a bar that is not about a category
          ink: { DEFAULT: '#0f172a', dark: '#f1f5f9' }, // text on a pale heat cell
          paper: { DEFAULT: '#ffffff', dark: '#0a0f18' }, // text on a dark heat cell
          line: { DEFAULT: '#e2e8f0', dark: '#23324d' }, // slate-200 / dark-700: a divider, a track outline
          surface: { DEFAULT: '#ffffff', dark: '#0a0f18' }, // the card: white / dark-900
          pirsr: { DEFAULT: '#34d399', dark: '#6ee7b7' }, // emerald-400 / emerald-300: a competent verdict that rests on InterProScan's PIRSR rule alone (positive only), a slice of the integrity donut
          'tone-1': { DEFAULT: '#0f172a', dark: '#f1f5f9' },
          'tone-2': { DEFAULT: '#64748b', dark: '#94a3b8' },
          'tone-3': { DEFAULT: '#cbd5e1', dark: '#475569' },
          'tone-4': { DEFAULT: '#e2e8f0', dark: '#334155' },
          'tone-5': { DEFAULT: '#f1f5f9', dark: '#1e293b' },
          'heat-0': { DEFAULT: '#f1f5f9', dark: '#1e293b' },
          'heat-1': { DEFAULT: '#cbd5e1', dark: '#334155' },
          'heat-2': { DEFAULT: '#94a3b8', dark: '#475569' },
          'heat-3': { DEFAULT: '#475569', dark: '#94a3b8' },
          'heat-4': { DEFAULT: '#1e293b', dark: '#e2e8f0' },
        },
        // T831: the compartments of the HOST PLANT cell a secreted protein would reach (LOCALIZER). Not the fungal cell's: fungi have no chloroplast, and every label names the plant's compartment.
        // Each tone is a colour a section already uses, so each holds 3:1 on a card in both themes, and every filled part also draws the `chart.edge` outline.
        host: {
          chloroplast: { DEFAULT: '#047857', dark: '#34d399' }, // emerald-700 / emerald-400
          mitochondrion: { DEFAULT: '#b45309', dark: '#fbbf24' }, // amber-700 / amber-400
          nucleus: { DEFAULT: '#4338ca', dark: '#818cf8' }, // indigo-700 / indigo-400
        },
        mark: {
          'compound-1': { DEFAULT: '#0e7490', dark: '#22d3ee' }, // cyan-700 / cyan-400
          'compound-2': { DEFAULT: '#c2410c', dark: '#fb923c' }, // orange-700 / orange-400
          'compound-3': { DEFAULT: '#7c3aed', dark: '#a78bfa' }, // violet-600 / violet-400
          'compound-4': { DEFAULT: '#047857', dark: '#34d399' }, // emerald-700 / emerald-400
          'compound-5': { DEFAULT: '#be185d', dark: '#f472b6' }, // pink-700 / pink-400
          'compound-6': { DEFAULT: '#1d4ed8', dark: '#60a5fa' }, // blue-700 / blue-400
          curated: { DEFAULT: '#0e7490', dark: '#22d3ee' }, // a curated compound
          predicted: { DEFAULT: '#b45309', dark: '#fbbf24' }, // a predicted core scaffold
        },
        // The shade of an intact protein alignment count of a kept gene (T801, the support figure of the Starship dashboard): 1 to 9, 10 to 99, 100 or more. The light page runs from the palest to the
        // darkest, the dark page the other way, so the strongest is always the most contrasting with its card; every cell draws the `chart.edge` outline, which holds 3:1 where the palest tone does not.
        alignment: {
          'step-1': { DEFAULT: '#99f6e4', dark: '#115e59' }, // teal-200 / teal-800
          'step-2': { DEFAULT: '#2dd4bf', dark: '#14b8a6' }, // teal-400 / teal-500
          'step-3': { DEFAULT: '#0f766e', dark: '#99f6e4' }, // teal-700 / teal-200
        },
        // The shade of the adjusted p-value of a GO term in the genome dashboard (T804): below 0.05, 0.01, 0.001 and 0.00001. The light page runs from the palest to the darkest, the dark page the other
        // way, so the strongest is always the most contrasting with its card; every circle draws the `chart.edge` outline, which holds 3:1 where the palest tone does not.
        pvalue: {
          'step-1': { DEFAULT: '#a7f3d0', dark: '#064e3b' }, // emerald-200 / emerald-900
          'step-2': { DEFAULT: '#34d399', dark: '#059669' }, // emerald-400 / emerald-600
          'step-3': { DEFAULT: '#059669', dark: '#34d399' }, // emerald-600 / emerald-400
          'step-4': { DEFAULT: '#064e3b', dark: '#a7f3d0' }, // emerald-900 / emerald-200
        },
        // The chip that carries a family's id, by the database of the id: white text on it (4.5:1 or more), 3:1 or more against a card in both themes (one tone for both).
        family: { ipr: '#0e7490', pfam: '#7c3aed', other: '#64748b' }, // cyan-700 (InterPro), violet-600 (Pfam), slate-500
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
