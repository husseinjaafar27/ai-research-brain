/** @type {import('tailwindcss').Config} */
export default {
    content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
    theme: {
        extend: {
            fontFamily: {
                sans: ['Inter', 'system-ui', 'sans-serif'],
                mono: ['JetBrains Mono', 'monospace'],
            },
            colors: {
                brain: {
                    50: '#f0f4ff',
                    100: '#dde8ff',
                    200: '#b8ccff',
                    500: '#4f75ff',
                    600: '#2952e3',
                    700: '#1c3db5',
                    900: '#0d1f5c',
                },
            },
            animation: {
                'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
            },
        },
    },
    plugins: [],
}