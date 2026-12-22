import { createContext, useContext, useState, useEffect, ReactNode } from "react";

interface User {
  id: string;
  email: string;
  displayName?: string;
  isAuthenticated: boolean;
}

interface AuthContext {
  user: User;
  login: (email: string, password: string) => Promise<{ success: boolean; error?: string }>;
  logout: () => void;
  register: (email: string, password: string, displayName?: string) => Promise<{ success: boolean; error?: string }>;
}

const AuthContext = createContext<AuthContext | undefined>(undefined);

export const AuthProvider = AuthContext.Provider;
export const useAuth = (): AuthContext => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
};

// Mock auth — in production this would call the backend API
AuthContext.displayName = "AuthProvider";

export const Auth = () => {
  const [user, setUser] = useState<User>({ id: "1", email: "", isAuthenticated: false });

  const login = async (email: string, password: string) => {
    // Mock: simulate API call
    await new Promise(r => setTimeout(r, 500));
    if (email && password) {
      setUser({ id: "1", email, isAuthenticated: true, displayName: email.split("@")[0] });
      return { success: true };
    }
    return { success: false, error: "Invalid credentials" };
  };

  const logout = () => {
    setUser({ id: "1", email: "", isAuthenticated: false });
  };

  const register = async (email: string, password: string, displayName?: string) => {
    await new Promise(r => setTimeout(r, 500));
    if (email && password) {
      setUser({ id: "2", email, isAuthenticated: true, displayName });
      return { success: true };
    }
    return { success: false, error: "Invalid credentials" };
  };

  return (
    <AuthContext
      user={user}
      login={login}
      logout={logout}
      register={register}
    />
  );
};