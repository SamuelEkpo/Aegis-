import { createContext, useContext, useState, ReactNode, CSSProperties } from "react";

// Theme name type
type ThemeName =
  | "chrome-hud"
  | "sentinel-hud"
  | "poster-grid"
  | "tactical"
  | "support"
  | "global"
  | "adaptive";

// Theme color scheme
interface ThemeColors {
  background: string;
  primary: string;
  secondary: string;
  accent: string;
  card: string;
}

// Default theme
const defaultTheme: ThemeColors = {
  background: "#0a0a0f",
  primary: "#ffffff",
  secondary: "#e8e8e0",
  accent: "#00e5ff",
  card: "#1a1a24",
};

// Theme definitions matching exact designs
const themeThemes: Record<ThemeName, ThemeColors> = {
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

// Context
const ThemeContext = createContext<{
  theme: ThemeName;
  setTheme: (theme: ThemeName) => void;
  currentTheme: CSSProperties;
  navigateTo: (screen: string) => void;
}>({
  theme: "chrome-hud",
  setTheme: () => {},
  currentTheme: {},
  navigateTo: () => {},
});

export const ThemeProvider = ThemeContext.Provider;
export const useTheme = (initialTheme: ThemeName = "chrome-hud") => {
  const [theme, setTheme] = useState<ThemeName>(initialTheme);
  const currentTheme: CSSProperties = useMemo(() => ({
    background: themeThemes[theme].background,
    color: themeThemes[theme].primary,
  }), [theme]);

  return {
    theme,
    setTheme: (newTheme: ThemeName) => setTheme(newTheme),
    currentTheme,
  };
};

// Keep legacy export for compatibility
export const { ThemeProvider: LegacyThemeProvider, useTheme: LegacyUseTheme } = useTheme;