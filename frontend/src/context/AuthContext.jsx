import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import axios from 'axios';

const RAW_API =
  (import.meta.env &&
    (import.meta.env.VITE_API_URL ||
      import.meta.env.VITE_BACKEND_URL ||
      import.meta.env.REACT_APP_BACKEND_URL)) ||
  (typeof window !== 'undefined' && window.location.hostname === 'vecosapp-1.onrender.com'
    ? 'https://vecosapp.onrender.com/api'
    : '/api');
const API = RAW_API.endsWith('/api') ? RAW_API : `${RAW_API.replace(/\/+$/, '')}/api`;

const TOKEN_KEY = 'vecos_token';

const AuthContext = createContext(null);

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
};

function getStoredToken() {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem(TOKEN_KEY);
}

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(getStoredToken);
  const [loading, setLoading] = useState(true);
  const [trialLocked, setTrialLocked] = useState(null);

  const api = useCallback(() => {
    const instance = axios.create({
      baseURL: API,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });

    instance.interceptors.response.use(
      (response) => response,
      (error) => {
        if (error.response && error.response.status === 403) {
          const detail = error.response.data?.detail || '';
          if (detail.includes('prueba') || detail.includes('créditos')) {
            setTrialLocked(detail);
          }
        }
        return Promise.reject(error);
      }
    );

    return instance;
  }, [token]);

  useEffect(() => {
    let isMounted = true;

    const verifyToken = async () => {
      if (!token) {
        if (isMounted) {
          setUser(null);
          setTrialLocked(null);
          setLoading(false);
        }
        return;
      }

      try {
        const response = await api().get('/auth/me');
        if (isMounted) {
          setUser(response.data);
          setTrialLocked(null);
        }
      } catch (error) {
        if (isMounted) {
          const status = error.response?.status;
          const detail = error.response?.data?.detail || '';
          if (status === 403 && (detail.includes('prueba') || detail.includes('créditos'))) {
            setTrialLocked(detail);
          } else {
            localStorage.removeItem(TOKEN_KEY);
            setToken(null);
            setUser(null);
          }
        }
      } finally {
        if (isMounted) setLoading(false);
      }
    };

    verifyToken();
    return () => {
      isMounted = false;
    };
  }, [token, api]);

  const login = async (email, password) => {
    const normalizedEmail = (email || '').trim().toLowerCase();
    const response = await axios.post(`${API}/auth/login`, {
      email: normalizedEmail,
      password,
    });
    const { access_token, business } = response.data || {};
    if (!access_token) {
      throw new Error('Respuesta de autenticación inválida');
    }
    localStorage.setItem(TOKEN_KEY, access_token);
    setToken(access_token);
    setUser(business);
    setTrialLocked(null);
    return business;
  };

  const register = async (data) => {
    const response = await axios.post(`${API}/auth/register`, data);
    const { access_token, business } = response.data || {};
    if (!access_token) {
      throw new Error('Respuesta de registro inválida');
    }
    localStorage.setItem(TOKEN_KEY, access_token);
    setToken(access_token);
    setUser(business);
    setTrialLocked(null);
    return business;
  };

  const logout = () => {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setUser(null);
    setTrialLocked(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        setUser,
        token,
        loading,
        login,
        register,
        logout,
        api,
        trialLocked,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};
