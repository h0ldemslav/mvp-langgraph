import { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { getAuthMe, logoutUser, AuthUser } from '../../api/auth';

interface AuthContextType {
  user: AuthUser | null;
  loading: boolean;
  prefill: any | null;
  login: (token: string, user: AuthUser) => void;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  setPrefill: (prefill: any) => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [prefill, setPrefill] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchUser = async () => {
    const token = localStorage.getItem('junak_token');
    if (!token) {
      setUser(null);
      setPrefill(null);
      setLoading(false);
      return;
    }
    try {
      const data = await getAuthMe();
      setUser(data.user);
    } catch (err) {
      localStorage.removeItem('junak_token');
      setUser(null);
      setPrefill(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUser();
  }, []);

  const login = (token: string, userData: AuthUser) => {
    localStorage.setItem('junak_token', token);
    setUser(userData);
  };

  const logout = async () => {
    try {
      await logoutUser();
    } catch (e) {
      // ignore
    }
    localStorage.removeItem('junak_token');
    setUser(null);
    setPrefill(null);
    window.location.href = '/';
  };

  return (
    <AuthContext.Provider value={{ user, loading, prefill, login, logout, refreshUser: fetchUser, setPrefill }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
