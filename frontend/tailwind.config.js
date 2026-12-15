/** @type {import('tailwindcss').Config} */
// InsightIQ "annual report" world: cool paper, green-black ink, a deep green rail for wayfinding,
// vermilion note keys and amber for data-quality caveats. Hairlines over shadows; radius ≤ 4px.
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // The interactive accent (links, focus, selection, active tabs): the world's green.
        accent: { 50: '#EDF5F0', 100: '#D3E7DB', 200: '#A8CFB9', 300: '#7BB597', 400: '#4C9776', 500: '#2D7A5D', 600: '#1F6149', 700: '#174E3B', 800: '#113E2F', 900: '#0E3226', 950: '#071C15' },
        // The rail.
        navy: { 50: '#EAF2EE', 100: '#CFE0D7', 200: '#9DBFAF', 300: '#6C9E88', 400: '#3F7A63', 500: '#235C48', 600: '#164A39', 700: '#114033', 800: '#0E3B2E', 900: '#0E3B2E', 950: '#082319' },
        // Green-tinted neutrals.
        ink: { 50: '#F7F8F5', 100: '#EEF0EA', 200: '#DFE3DB', 300: '#C7CDC4', 400: '#9AA39C', 500: '#6E786F', 600: '#535C56', 700: '#3B443E', 800: '#26302B', 850: '#1C2621', 900: '#151E1A', 950: '#0C1411' },
        emerald: { 50: '#ECF6F0', 100: '#D0EADA', 300: '#7CC39C', 400: '#4FB07E', 500: '#2BA676', 600: '#1F8A63', 700: '#176D4E', 800: '#11533C' },
        amber: { 50: '#FBF4E3', 100: '#F5E5BD', 200: '#ECCF86', 300: '#E0B451', 400: '#D69E2A', 500: '#C98A12', 600: '#A8720C', 700: '#86590A', 800: '#6B470B', 900: '#4F350A' },
        red: { 50: '#FBEDEA', 100: '#F5D3CC', 300: '#E59584', 400: '#DB6E5A', 500: '#C9483A', 600: '#B23A2E', 700: '#952F25', 800: '#76261F' },
        note: 'rgb(var(--note) / <alpha-value>)',
        warn: 'rgb(var(--warn) / <alpha-value>)',
        rail: 'rgb(var(--rail) / <alpha-value>)',
        surface: 'rgb(var(--surface) / <alpha-value>)',
        surface2: 'rgb(var(--surface-2) / <alpha-value>)',
        page: 'rgb(var(--page) / <alpha-value>)',
        line: 'rgb(var(--line) / <alpha-value>)',
        fg: 'rgb(var(--fg) / <alpha-value>)',
        muted: 'rgb(var(--muted) / <alpha-value>)',
      },
      fontFamily: {
        sans: ['"Libre Franklin"', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
      },
      borderRadius: { md: '3px', lg: '4px', xl: '4px', '2xl': '4px' },
      boxShadow: {
        card: 'none',
        pop: '0 12px 32px -12px rgba(12, 28, 22, 0.32), 0 2px 6px rgba(12, 28, 22, 0.08)',
      },
      keyframes: {
        fadein: { from: { opacity: 0, transform: 'translateY(3px)' }, to: { opacity: 1, transform: 'none' } },
      },
      animation: { fadein: 'fadein .28s cubic-bezier(0.16, 1, 0.3, 1)' },
    },
  },
  plugins: [],
}
