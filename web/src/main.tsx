import "./tokens.css";
import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./styles.css";
import "./conversation.css";
document.documentElement.style.removeProperty("background-color");
document.documentElement.style.removeProperty("color-scheme");
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
