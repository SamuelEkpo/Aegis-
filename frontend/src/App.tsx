import { useState, useEffect, useCallback } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import { DeviceProvider, useDevice } from "./providers/DeviceProvider";
import { MemoryProvider, useMemory } from "./providers/MemoryProvider";
import { ThemeProvider, useTheme } from "./providers/ThemeProvider";
import { AuthProvider, useAuth } from "./providers/AuthProvider";
import { ChatProvider, useChat } from "./providers/ChatProvider";
import { AgentProvider, useAgent } from "./providers/AgentProvider";

// Theme types matching the 7 exact designs
type ThemeName =
  | "chrome-hud"
  | "sentinel-hud"
  | "poster-grid"
  | "tactical"
  | "support"
  | "global"
  | "adaptive";

const themes: Record<ThemeName, {
  background: string;
  primary: string;
  secondary: string;
  accent: string;
  card: string;
}> = {
  "chrome-hud": {
    background: "#0a0a0f",
    primary: "#ffffff",
    secondary: "#e8e8e0",
    accent: "#00e5ff",
    card: "#1a1a24",
  },
  "sentinel-hud": {
    background: "#050510",
    primary: "#00ff88",
    secondary: "#0a0a15",
    accent: "#ff0040",
    card: "#0d0d1a",
  },
  "poster-grid": {
    background: "#0d0221",
    primary: "#ff6b6b",
    secondary: "#fec89a",
    accent: "#4ecdc4",
    card: "#1e1e36",
  },
  "tactical": {
    background: "#001219",
    primary: "#00ffab",
    secondary: "#003049",
    accent: "#ff6b35",
    card: "#030f15",
  },
  "support": {
    background: "#1a0f33",
    primary: "#00d4ff",
    secondary: "#7c3aed",
    accent: "#f87171",
    card: "#2a1f44",
  },
  "global": {
    background: "#050512",
    primary: "#ffd700",
    secondary: "#00bfff",
    accent: "#00ff88",
    card: "#0d1117",
  },
  "adaptive": {
    background: "#0b0b12",
    primary: "#ff0000",
    secondary: "#1a1a2e",
    accent: "#ff6b6b",
    card: "#161622",
  },
};

function App() {
  const [theme, setTheme] = useState<ThemeName>("chrome-hud");
  const [apiBase, setApiBase] = useState<string>(import.meta.env.VITE_API_BASE_URL || "http://localhost:8000");
  const { user, login, logout } = useAuth();
  const { deviceList, registerDevice } = useDevice();
  const { memories, addMemory } = useMemory();
  const { currentTheme, setCurrentTheme } = useTheme(theme);
  const { messages, sendMessage, chatStatus } = useChat();
  const { tasks, createTask, cancelTask, taskStatus } = useAgent();

  // Theme switcher
  const handleThemeChange = (newTheme: ThemeName) => {
    setTheme(newTheme);
    setCurrentTheme(newTheme);
  };

  // API test helper
  const testApiEndpoint = useCallback(async (endpoint: string, method: "GET" | "POST" = "GET", body?: any) => {
    const url = `${apiBase}/api/v1${endpoint}`;
    const options: RequestInit = {
      method,
      headers: { "Content-Type": "application/json" },
    };
    if (body && method === "POST") {
      options.body = JSON.stringify(body);
    }
    const response = await fetch(url, options);
    return {
      status: response.status,
      ok: response.ok,
      data: method === "POST" ? await response.json() : await response.text(),
    };
  }, [apiBase]);

  return (
    <div className="app-root" style={currentTheme}>
      {/* Theme selector header */}
      <header className="theme-header" style={{
        background: currentTheme.background,
        color: currentTheme.primary,
        borderBottom: `1px solid ${currentTheme.secondary}`,
      }}>
        <div className="header-left">
          <h1>AEGIS</h1>
          <p>Autonomous Executive &amp; General Intelligence System</p>
        </div>
        <div className="header-right">
          <button onClick={() => handleThemeChange("chrome-hud")} title="Chrome HUD">🔵</button>
          <button onClick={() => handleThemeChange("sentinel-hud")} title="Sentinel HUD">🔺</button>
          <button onClick={() => handleThemeChange("poster-grid")} title="Poster Grid">📊</button>
          <button onClick={() => handleThemeChange("tactical")} title="Tactical">⚔️</button>
          <button onClick={() => handleThemeChange("support")} title="Support">🤝</button>
          <button onClick={() => handleThemeChange("global")} title="Global">🌐</button>
          <button onClick={() => handleThemeChange("adaptive")} title="Adaptive">🔴</button>
        </div>
      </header>

      {/* Main content area */}
      <main className="main-content" style={{ background: currentTheme.background, minHeight: "80vh" }}>
        {!user.isAuthenticated && (
          <AuthScreen login={login} apiBase={apiBase} setApiBase={setApiBase} />
        )}

        {user.isAuthenticated && (
          <div className="tabs">
            <button className="tab active" onClick={() => navigateTo("home")}>Home</button>
            <button className="tab" onClick={() => navigateTo("chat")}>Chat</button>
            <button className="tab" onClick={() => navigateTo("tasks")}>Agent Tasks</button>
            <button className="tab" onClick={() => navigateTo("devices")}>Devices</button>
            <button className="tab" onClick={() => navigateTo("memory")}>Memory</button>
            <button className="tab" onClick={() => navigateTo("settings")}>Settings</button>
            <button className="tab" style={{ marginLeft: "auto" }} onClick={logout}>Logout</button>
          </div>

          {/* Screen content */}
          <section className="screen" id="home">
            <HomeScreen apiBase={apiBase} setApiBase={setApiBase} />
          </section>

          <section className="screen" id="chat">
            <ChatScreen messages={messages} sendMessage={sendMessage} chatStatus={chatStatus} apiBase={apiBase} />
          </section>

          <section className="screen" id="tasks">
            <AgentTasksScreen tasks={tasks} createTask={createTask} cancelTask={cancelTask} taskStatus={taskStatus} apiBase={apiBase} />
          </section>

          <section className="screen" id="devices">
            <DevicesScreen registerDevice={registerDevice} deviceList={deviceList} apiBase={apiBase} />
          </section>

          <section className="screen" id="memory">
            <MemoryScreen memories={memories} addMemory={addMemory} apiBase={apiBase} />
          </section>

          <section className="screen" id="settings">
            <SettingsScreen apiBase={apiBase} setApiBase={setApiBase} />
          </section>
        )}
      </main>
    </div>
  );
}

// Simple navigation state
const [currentScreen, setCurrentScreen] = useState<string>("home");
function navigateTo(screen: string) {
  setCurrentScreen(screen);
}

export default App;