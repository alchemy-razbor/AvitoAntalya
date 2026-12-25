/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#eef7ff',
          100: '#d9ecff',
          500: '#00aaff',
          600: '#0090e0',
          700: '#0073b8',
        },
      },
    },
  },
  plugins: [],
};
