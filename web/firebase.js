// Import the functions you need from the SDKs you need
import { initializeApp } from "firebase/app";
import { getAnalytics } from "firebase/analytics";
// TODO: Add SDKs for Firebase products that you want to use
// https://firebase.google.com/docs/web/setup#available-libraries

const firebaseConfig = {
  apiKey: "AIzaSyDUDjUz2BiyuDjwIqfY2z0ataAkUtUMfWc",
  authDomain: "banco-de-dados-ce.firebaseapp.com",
  databaseURL: "https://banco-de-dados-ce-default-rtdb.firebaseio.com",
  projectId: "banco-de-dados-ce",
  storageBucket: "banco-de-dados-ce.firebasestorage.app",
  messagingSenderId: "932884328211",
  appId: "1:932884328211:web:9b05f302ceff95b4a0b4e6",
  measurementId: "G-H544QLRXL3"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);
const analytics = getAnalytics(app);

export { app, analytics };
