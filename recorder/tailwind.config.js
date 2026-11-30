/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        primary: {
          50: '#fef4f1',
          100: '#fef2ef',
          200: '#fee0d8',
          300: '#fec3b2',
          400: '#fe9b7f',
          500: '#fe744c',
          600: '#fe511f',
          700: '#e53705',
          800: '#cc2e00',
          900: '#b22800',
          950: '#992200',
          DEFAULT: '#fe511f',
        },
        graphite: {
          50: '#fafbfc',
          100: '#f5f8fa',
          200: '#e6ebf0',
          300: '#aeb6bd',
          400: '#8a959e',
          500: '#66747f',
          600: '#4e5b66',
          700: '#323e48',
          800: '#2a3742',
          900: '#1e2c38',
          950: '#14222e',
          DEFAULT: '#323e48',
        },
      },
    },
  },
  plugins: [],
};
