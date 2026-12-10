import { getApp, getApps, initializeApp, type FirebaseApp } from "firebase/app";
import { getAnalytics, isSupported, type Analytics } from "firebase/analytics";

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY ?? "AIzaSyA37tiq70AS5yZ3TIQBgN55mETz6IRlpe4",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN ?? "myproject-cb61a.firebaseapp.com",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID ?? "myproject-cb61a",
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET ?? "myproject-cb61a.firebasestorage.app",
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID ?? "693803017901",
  appId: import.meta.env.VITE_FIREBASE_APP_ID ?? "1:693803017901:web:9197ee3e642b790a9d8824",
  measurementId: import.meta.env.VITE_FIREBASE_MEASUREMENT_ID ?? "G-RV22P235PF",
};

let cachedApp: FirebaseApp | null = null;
let cachedAnalytics: Analytics | null = null;

export function getFirebaseApp(): FirebaseApp | null {
  if (typeof window === "undefined" || import.meta.env.MODE === "test") {
    return null;
  }
  if (!cachedApp) {
    cachedApp = getApps().length > 0 ? getApp() : initializeApp(firebaseConfig);
  }
  return cachedApp;
}

export async function initFirebaseAnalytics(): Promise<Analytics | null> {
  if (typeof window === "undefined" || import.meta.env.MODE === "test") {
    return null;
  }
  if (cachedAnalytics) {
    return cachedAnalytics;
  }
  try {
    const supported = await isSupported();
    if (!supported) {
      return null;
    }
    const app = getFirebaseApp();
    if (!app) {
      return null;
    }
    cachedAnalytics = getAnalytics(app);
    return cachedAnalytics;
  } catch {
    return null;
  }
}
