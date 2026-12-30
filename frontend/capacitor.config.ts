import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'com.fintrack.app',
  appName: 'FinTrack',
  webDir: 'dist',
  server: {
    androidScheme: 'https',
    url: 'https://fin-track-expense-tracker-beta.vercel.app/',
  },
};

export default config;
